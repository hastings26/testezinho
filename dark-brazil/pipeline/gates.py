"""Quality and safety gates. A stage only runs when its gate has no errors.

script  -> before narration is generated (cheap checks, saves ElevenLabs credits)
render  -> before video is rendered (fact-check must be clean)
publish -> before anything is scheduled on YouTube (Alex must have approved)
"""
from __future__ import annotations

from pathlib import Path

from common import EPISODES, config, load_json
from script import parse

ALLOWED_CLAIM_STATUS = {"verified", "attributed", "disputed-flagged"}
REQUIRED_EPISODE_FIELDS = ["id", "case_id", "season", "number", "structure", "title_options",
                           "thumbnail_texts", "hook", "tags", "sensitivity"]


def _previous_structures(ep: Path, window: int) -> list[str]:
    me = load_json(ep / "episode.json")
    key = (me.get("season", 0), me.get("number", 0))
    others = []
    for d in EPISODES.iterdir():
        f = d / "episode.json"
        if d == ep or not f.exists():
            continue
        e = load_json(f)
        k = (e.get("season", 0), e.get("number", 0))
        if k < key:
            others.append((k, e.get("structure")))
    return [s for _, s in sorted(others)[-window:]]


def check(ep: Path, stage: str) -> tuple[list[str], list[str]]:
    cfg = config()
    rules = cfg["script_rules"]
    errors: list[str] = []
    warns: list[str] = []

    meta_path = ep / "episode.json"
    if not meta_path.exists():
        return [f"missing {meta_path.name}"], warns
    meta = load_json(meta_path)
    for f in REQUIRED_EPISODE_FIELDS:
        if not meta.get(f):
            errors.append(f"episode.json: '{f}' is empty")

    script_path = ep / "script.md"
    if not script_path.exists():
        return errors + ["missing script.md"], warns
    sc = parse(script_path)
    if not sc.sections:
        return errors + ["script.md has no '## ' sections"], warns

    # Structure
    if sc.sections[0].kind != "cold_open":
        errors.append("first section must be '## Cold open' (it becomes the Short)")
    if sc.sections[-1].kind != "next_time":
        warns.append("last section should be '## Next time' (cliffhanger for binge-watching)")
    chapters = [s for s in sc.sections if s.kind == "chapter"]
    if not 4 <= len(chapters) <= 9:
        warns.append(f"{len(chapters)} chapters: aim for 5-8")

    # Length
    wpm = rules["words_per_minute"]
    if not rules["min_words"] <= sc.words <= rules["max_words"]:
        errors.append(f"script is {sc.words} words (~{sc.words / wpm:.1f} min); "
                      f"target {rules['min_words']}-{rules['max_words']}")
    cold = sc.section("cold_open")
    if cold:
        est = cold.words / wpm * 60
        if est > rules["cold_open_max_seconds"]:
            errors.append(f"cold open ~{est:.0f}s ({cold.words} words) is too long for a Short; "
                          f"max {rules['cold_open_max_seconds']}s (~{int(rules['cold_open_max_seconds'] * wpm / 60)} words)")

    # Red lines
    text = " ".join(p.lower() for s in sc.sections for p in s.paragraphs)
    hits = [t for t in rules["red_line_terms"] if t in text]
    if hits:
        warns.append(f"red-line terms present, review wording: {', '.join(hits)}")

    # Anti-template: don't reuse a recent structure
    prev = _previous_structures(ep, rules["no_repeat_structure_window"])
    if meta.get("structure") in prev:
        errors.append(f"structure '{meta['structure']}' was used in the last "
                      f"{rules['no_repeat_structure_window']} episodes {prev}: pick another")

    if stage in ("render", "publish"):
        if meta.get("sensitivity") == "high" and not meta.get("sensitivity_ok_by_alex"):
            errors.append("sensitivity is 'high': needs sensitivity_ok_by_alex: true in episode.json")
        fc_path = ep / "factcheck.json"
        if not fc_path.exists():
            errors.append("missing factcheck.json: run the red-team fact-check first")
        else:
            fc = load_json(fc_path)
            claims = fc.get("claims", [])
            if len(claims) < 10:
                errors.append(f"factcheck.json has only {len(claims)} claims: check every factual statement")
            src_ids = {s["id"] for s in fc.get("sources", [])}
            for c in claims:
                if c.get("status") not in ALLOWED_CLAIM_STATUS:
                    errors.append(f"claim {c.get('id')}: status '{c.get('status')}' blocks render: {c.get('text', '')[:80]}")
                missing = [s for s in c.get("sources", []) if s not in src_ids]
                if not c.get("sources") or missing:
                    errors.append(f"claim {c.get('id')}: no valid source ids {missing or ''}")
            primary = [s for s in fc.get("sources", []) if s.get("type") in ("primary", "press-archive")]
            if not primary:
                warns.append("no primary or period-press sources: the channel's edge is Portuguese primary sources")

    if stage == "publish":
        if not meta.get("approved"):
            errors.append("not approved: Alex must review and approve (dbp.py approve)")
        for f in ("final.mp4", "short.mp4", "captions.srt", "description.txt"):
            if not (ep / "out" / f).exists():
                errors.append(f"missing out/{f}")

    return errors, warns
