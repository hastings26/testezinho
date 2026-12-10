"""Voice A/B testing on YouTube Shorts.

YouTube can A/B test thumbnails and titles, not audio. So each episode yields two Shorts
from two different moments of the story, one per voice, and the pairing flips every
episode (balanced design): episode 1 cold-open=A / second-clip=B, episode 2 the reverse.
The long-form episode stays in the current narrator voice so the channel's identity is
stable while the test runs.

  dbp.py voice-ab s01e01     # render the pair, register them in experiments/voice-ab.json
  dbp.py voice-report        # once metrics are filled in from YouTube Studio
"""
from __future__ import annotations

import math
from pathlib import Path

import render
import tts
from common import ROOT, config, load_json, log, out_dir, save_json
from script import parse

REGISTRY = ROOT / "experiments" / "voice-ab.json"
CLIP_WORDS = 145  # ~75 s at the slow narrator's pace


def _second_clip(ep: Path) -> tuple[int, int]:
    """Pick the most quotable chapter (most quote cards, then earliest) and how many paragraphs fit."""
    meta = load_json(ep / "episode.json")
    sc = parse(ep / "script.md")
    chapters = [s for s in sc.sections if s.kind == "chapter"]
    if meta.get("ab_clip_section") is not None:
        sec = sc.sections[meta["ab_clip_section"]]
    else:
        sec = sorted(chapters, key=lambda s: (-len(s.quotes), s.index))[0]
    n, words = 0, 0
    for p in sec.paragraphs:
        if n and words + len(p.split()) > CLIP_WORDS:
            break
        words += len(p.split())
        n += 1
    return sec.index, n


def render_pair(ep: Path) -> list[dict]:
    cfg = config()
    vt = cfg["voice_test"]
    arms = list(vt["arms"].items())
    if len(arms) != 2:
        raise SystemExit("voice_test.arms must list exactly two voices")
    meta = load_json(ep / "episode.json")
    flip = meta["number"] % 2 == 0
    (name_a, id_a), (name_b, id_b) = (arms[1], arms[0]) if flip else (arms[0], arms[1])
    od = out_dir(ep)
    abd = od / "ab"
    abd.mkdir(exist_ok=True)
    sc = parse(ep / "script.md")
    cold = sc.section("cold_open")
    sec2, n2 = _second_clip(ep)
    main_voice = cfg["voice"]["voice_id"]
    entries = []
    for clip, (sidx, npar), (vname, vid) in (("cold-open", (cold.index, None), (name_a, id_a)),
                                             (f"s{sec2:02d}", (sec2, n2), (name_b, id_b))):
        tl = load_json(od / "timeline.json")
        if vid == main_voice and clip == "cold-open" and not tl.get("dry_run"):
            s = next(x for x in tl["sections"] if x["index"] == sidx)
            audio, words, start, end = od / "narration.wav", tl["words"], s["start"], s["end"]
        else:
            audio, words, dur = tts.section_clip(ep, sidx, vid, vname, max_paragraphs=npar)
            start, end = 0.0, dur
        label = f"{meta.get('short_label', 'True case')}" + ("" if clip == "cold-open" else " · Part 2")
        out_name = f"ab/short_{clip}_{vname}.mp4"
        render.render_short(ep, audio, words, start, end, sidx, out_name, label_text=label)
        entries.append({"episode": meta["id"], "clip": clip, "section": sidx, "voice": vname,
                        "voice_id": vid, "file": f"episodes/{ep.name}/out/{out_name}",
                        "youtube_url": None, "published": None,
                        "metrics": {"views": None, "stayed_pct": None, "avg_pct_viewed": None, "subs_gained": None}})
    reg = load_json(REGISTRY, default={"_readme": __doc__.strip(), "shorts": []})
    reg["shorts"] = [s for s in reg["shorts"] if s["episode"] != meta["id"]] + entries
    save_json(REGISTRY, reg)
    log(f"voice A/B pair for {meta['id']}: " + ", ".join(f"{e['clip']}={e['voice']}" for e in entries))
    return entries


def report() -> str:
    cfg = config()
    rules = cfg["voice_test"]["decision"]
    reg = load_json(REGISTRY, default={"shorts": []})
    arms: dict[str, dict] = {}
    for s in reg["shorts"]:
        m = s["metrics"]
        a = arms.setdefault(s["voice"], {"shorts": 0, "measured": 0, "views": 0, "stayed": 0.0, "pct_w": 0.0, "subs": 0})
        a["shorts"] += 1
        if m.get("views") and m.get("stayed_pct") is not None:
            a["measured"] += 1
            a["views"] += m["views"]
            a["stayed"] += m["views"] * m["stayed_pct"] / 100
            a["pct_w"] += m["views"] * (m.get("avg_pct_viewed") or 0)
            a["subs"] += m.get("subs_gained") or 0
    lines = ["voice        shorts  measured   views   stayed%  avg%viewed  subs/1k"]
    for v, a in arms.items():
        st = 100 * a["stayed"] / a["views"] if a["views"] else float("nan")
        pv = a["pct_w"] / a["views"] if a["views"] else float("nan")
        sk = 1000 * a["subs"] / a["views"] if a["views"] else float("nan")
        lines.append(f"{v:<12} {a['shorts']:>6} {a['measured']:>9} {a['views']:>7} {st:>9.1f} {pv:>11.1f} {sk:>8.2f}")
    verdict = "Not enough data yet."
    if len(arms) == 2:
        (va, a), (vb, b) = arms.items()
        enough = all(x["measured"] >= rules["min_shorts_per_voice"] and x["views"] >= rules["min_views_per_voice"] for x in (a, b))
        if enough:
            p1, p2 = a["stayed"] / a["views"], b["stayed"] / b["views"]
            pool = (a["stayed"] + b["stayed"]) / (a["views"] + b["views"])
            se = math.sqrt(pool * (1 - pool) * (1 / a["views"] + 1 / b["views"]))
            z = (p1 - p2) / se if se else 0
            pval = math.erfc(abs(z) / math.sqrt(2))
            diff = 100 * (p1 - p2)
            lead = va if diff > 0 else vb
            if abs(diff) >= rules["min_difference_points"] and pval < 0.05:
                verdict = f"WINNER: {lead} (+{abs(diff):.1f} pts stayed-to-watch, p={pval:.3f}). Lock it for long-form."
            else:
                verdict = (f"No clear winner ({lead} ahead by {abs(diff):.1f} pts, p={pval:.2f}). "
                           "Voices perform alike: keep the current narrator and stop testing.")
        else:
            verdict = (f"Keep testing: need {rules['min_shorts_per_voice']} measured Shorts and "
                       f"{rules['min_views_per_voice']:,} views per voice.")
    return "\n".join(lines + ["", verdict])
