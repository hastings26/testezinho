"""Narration via ElevenLabs (with character timestamps), or a silent dry run.

Produces out/narration.wav and out/timeline.json:
  {duration, sections:[{index,title,subtitle,kind,start,end}],
   paragraphs:[{section,index,start,end,text}], words:[{w,start,end}]}
"""
from __future__ import annotations

import base64
import os
from pathlib import Path

from common import config, duration, ffmpeg, log, out_dir, save_json
from script import Script, narration_paragraphs, parse

API = "https://api.elevenlabs.io"


def _headers() -> dict:
    # In Claude Code cloud sessions the key is injected by the network proxy, so a
    # placeholder is fine there. Locally, export ELEVENLABS_API_KEY.
    return {"xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "proxy-injected"),
            "Content-Type": "application/json"}


def resolve_voice(vcfg: dict) -> str:
    if vcfg.get("voice_id"):
        return vcfg["voice_id"]
    name = vcfg.get("voice_name")
    if not name:
        raise SystemExit("config.json voice.voice_id or voice.voice_name must be set")
    import requests
    r = requests.get(f"{API}/v2/voices", headers=_headers(), params={"search": name, "page_size": 20}, timeout=30)
    if r.status_code in (401, 403):
        raise SystemExit("ElevenLabs refused the voice lookup. A restricted key may lack 'voices_read': "
                         "put the voice_id in config.json instead (ElevenLabs > Voices > ... > Copy voice ID).")
    r.raise_for_status()
    voices = [v for v in r.json().get("voices", []) if v["name"].lower() == name.lower()] or r.json().get("voices", [])
    if not voices:
        raise SystemExit(f"No ElevenLabs voice named '{name}'")
    log(f"voice '{name}' -> {voices[0]['voice_id']}")
    return voices[0]["voice_id"]


def _words_from_alignment(al: dict, offset: float) -> list[dict]:
    words, cur, start, end = [], "", None, 0.0
    for ch, s, e in zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]):
        if ch.isspace():
            if cur:
                words.append({"w": cur, "start": round(offset + start, 3), "end": round(offset + end, 3)})
            cur, start = "", None
            continue
        if start is None:
            start = s
        cur += ch
        end = e
    if cur:
        words.append({"w": cur, "start": round(offset + start, 3), "end": round(offset + end, 3)})
    return words


def _synth(text: str, prev: str, nxt: str, voice_id: str, vcfg: dict, dest: Path) -> dict:
    import requests
    body = {
        "text": text,
        "model_id": vcfg["model_id"],
        "previous_text": prev[-500:] or None,
        "next_text": nxt[:500] or None,
        "voice_settings": {k: vcfg[k] for k in ("stability", "similarity_boost", "style", "speed") if k in vcfg},
    }
    for attempt in range(4):
        r = requests.post(f"{API}/v1/text-to-speech/{voice_id}/with-timestamps",
                          params={"output_format": vcfg["output_format"]},
                          headers=_headers(), json=body, timeout=180)
        if r.status_code == 429 or r.status_code >= 500:
            import time
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise SystemExit(f"ElevenLabs error {r.status_code}: {r.text[:400]}")
        data = r.json()
        dest.write_bytes(base64.b64decode(data["audio_base64"]))
        return data.get("alignment") or data.get("normalized_alignment")
    raise SystemExit("ElevenLabs kept failing (rate limit or server error)")


def _silence(path: Path, seconds: float) -> None:
    ffmpeg("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{seconds:.3f}", "-c:a", "pcm_s16le", str(path))


def build(ep: Path, dry_run: bool = False, force: bool = False) -> dict:
    cfg = config()
    vcfg, rcfg = cfg["voice"], cfg["render"]
    sc: Script = parse(ep / "script.md")
    od = out_dir(ep)
    cache = od / "tts"
    cache.mkdir(exist_ok=True)
    paras = list(narration_paragraphs(sc))
    voice_id = None if dry_run else resolve_voice(vcfg)
    wps = cfg["script_rules"]["words_per_minute"] / 60

    pieces: list[Path] = []
    words: list[dict] = []
    para_tl: list[dict] = []
    sec_tl: dict[int, dict] = {}
    t = 0.0
    pause_p, pause_c = rcfg["paragraph_pause_s"], rcfg["chapter_pause_s"]

    for n, (si, pi, text) in enumerate(paras):
        sec = sc.sections[si]
        if pi == 0 and n > 0:  # chapter break
            gap = od / f"tts/gap_c.wav"
            if not gap.exists():
                _silence(gap, pause_c)
            pieces.append(gap)
            t += pause_c
        if si not in sec_tl:
            sec_tl[si] = {"index": si, "title": sec.title, "subtitle": sec.subtitle, "kind": sec.kind, "start": round(t, 3)}

        wav = cache / f"{'dry' if dry_run else 'el'}_{si:02d}_{pi:02d}.wav"
        meta_f = wav.with_suffix(".words.json")
        if dry_run:
            dur = max(1.5, len(text.split()) / wps)
            if force or not wav.exists():
                _silence(wav, dur)
            toks = text.split()
            step = dur / len(toks)
            pw = [{"w": w, "start": round(t + i * step, 3), "end": round(t + (i + 0.85) * step, 3)} for i, w in enumerate(toks)]
        else:
            import json
            if force or not wav.exists() or not meta_f.exists():
                prev = paras[n - 1][2] if n else ""
                nxt = paras[n + 1][2] if n + 1 < len(paras) else ""
                mp3 = wav.with_suffix(".mp3")
                log(f"TTS {si:02d}.{pi:02d} ({len(text)} chars)")
                al = _synth(text, prev, nxt, voice_id, vcfg, mp3)
                ffmpeg("-i", str(mp3), "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(wav))
                meta_f.write_text(json.dumps(al))
            al = json.loads(meta_f.read_text())
            pw = _words_from_alignment(al, t)
            dur = duration(wav)
        pieces.append(wav)
        words.extend(pw)
        para_tl.append({"section": si, "index": pi, "start": round(t, 3), "end": round(t + dur, 3), "text": text})
        t += dur
        sec_tl[si]["end"] = round(t, 3)
        if n + 1 < len(paras) and paras[n + 1][1] != 0:
            gap = od / "tts/gap_p.wav"
            if not gap.exists():
                _silence(gap, pause_p)
            pieces.append(gap)
            t += pause_p

    tail = od / "tts/tail.wav"
    _silence(tail, 2.0)
    pieces.append(tail)
    t += 2.0

    lst = od / "tts/concat.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces))
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(od / "narration.wav"))
    timeline = {"duration": round(t, 3), "dry_run": dry_run, "title": sc.title,
                "sections": [sec_tl[k] for k in sorted(sec_tl)], "paragraphs": para_tl, "words": words}
    save_json(od / "timeline.json", timeline)
    chars = sum(len(p[2]) for p in paras)
    log(f"narration {t / 60:.1f} min, {len(words)} words, {chars} characters"
        + (" (DRY RUN: silent placeholder audio)" if dry_run else ""))
    return timeline


def section_clip(ep: Path, section_index: int, voice_id: str, tag: str,
                 max_paragraphs: int | None = None) -> tuple[Path, list[dict], float]:
    """Voice one section with a specific voice (for voice A/B Shorts). Returns (wav, words, duration).

    Cached under out/variants/<tag>/ so re-running costs no credits.
    """
    cfg = config()
    vcfg = dict(cfg["voice"])
    sc: Script = parse(ep / "script.md")
    sec = sc.sections[section_index]
    paras = sec.paragraphs[:max_paragraphs] if max_paragraphs else sec.paragraphs
    vd = out_dir(ep) / "variants" / tag
    vd.mkdir(parents=True, exist_ok=True)
    import json
    pieces, words, t = [], [], 0.0
    gap = vd / "gap.wav"
    if not gap.exists():
        _silence(gap, cfg["render"]["paragraph_pause_s"])
    for i, text in enumerate(paras):
        wav = vd / f"s{section_index:02d}_{i:02d}.wav"
        meta_f = wav.with_suffix(".words.json")
        if not (wav.exists() and meta_f.exists()):
            prev = paras[i - 1] if i else ""
            nxt = paras[i + 1] if i + 1 < len(paras) else ""
            mp3 = wav.with_suffix(".mp3")
            log(f"TTS [{tag}] {section_index:02d}.{i:02d} ({len(text)} chars)")
            al = _synth(text, prev, nxt, voice_id, vcfg, mp3)
            ffmpeg("-i", str(mp3), "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(wav))
            meta_f.write_text(json.dumps(al))
        words.extend(_words_from_alignment(json.loads(meta_f.read_text()), t))
        pieces.append(wav)
        t += duration(wav)
        if i + 1 < len(paras):
            pieces.append(gap)
            t += cfg["render"]["paragraph_pause_s"]
    lst = vd / f"s{section_index:02d}_concat.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces))
    out = vd / f"s{section_index:02d}.wav"
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(out))
    return out, words, t
