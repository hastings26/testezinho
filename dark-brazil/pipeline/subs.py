"""Subtitle cues from word timings: SRT for YouTube upload, ASS for burned-in Short captions."""
from __future__ import annotations

from pathlib import Path

from common import ts

SENT_END = (".", "?", "!", "…", ":")


def cues(words: list[dict], max_chars: int = 84, max_dur: float = 6.0, line_chars: int = 42) -> list[dict]:
    out, cur = [], []

    def flush():
        if cur:
            out.append({"start": cur[0]["start"], "end": cur[-1]["end"], "text": " ".join(w["w"] for w in cur)})
            cur.clear()

    for w in words:
        if cur:
            text_len = len(" ".join(x["w"] for x in cur)) + 1 + len(w["w"])
            gap = w["start"] - cur[-1]["end"]
            if text_len > max_chars or w["end"] - cur[0]["start"] > max_dur or gap > 0.5:
                flush()
        cur.append(w)
        if w["w"].endswith(SENT_END) and len(" ".join(x["w"] for x in cur)) > max_chars * 0.4:
            flush()
    flush()
    for c in out:
        c["text"] = _wrap(c["text"], line_chars)
    # keep each cue on screen until just before the next one (max +0.8s)
    for a, b in zip(out, out[1:]):
        a["end"] = min(b["start"] - 0.05, a["end"] + 0.8)
    return out


def _wrap(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    words = text.split()
    best, best_diff = text, 1e9
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        diff = abs(len(a) - len(b))
        if diff < best_diff and len(a) <= width + 6 and len(b) <= width + 6:
            best, best_diff = f"{a}\n{b}", diff
    return best


def write_srt(cs: list[dict], path: Path, offset: float = 0.0) -> None:
    lines = []
    for i, c in enumerate(cs, 1):
        lines += [str(i), f"{ts(c['start'] - offset)} --> {ts(c['end'] - offset)}", c["text"], ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_short_ass(words: list[dict], path: Path, start: float, end: float, w: int, h: int, font: str) -> None:
    """Big, punchy 2-4 word captions for vertical video, current word highlighted in red."""
    sel = [x for x in words if start <= x["start"] < end]
    chunks, cur = [], []
    for x in sel:
        cur.append(x)
        if len(cur) >= 3 or x["w"].endswith(SENT_END + (",",)):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)

    def t(sec):
        sec = max(0.0, sec - start)
        hh, rem = divmod(sec, 3600)
        mm, ss = divmod(rem, 60)
        return f"{int(hh)}:{int(mm):02d}:{ss:05.2f}"

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,6,3,5,80,80,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    for ci, ch in enumerate(chunks):
        c_end = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else ch[-1]["end"] + 0.4
        for wi, word in enumerate(ch):
            w_end = ch[wi + 1]["start"] if wi + 1 < len(ch) else c_end
            parts = [("{\\c&H2A2AE0&}" + x["w"].upper() + "{\\c&HFFFFFF&}") if j == wi else x["w"].upper()
                     for j, x in enumerate(ch)]
            ev.append(f"Dialogue: 0,{t(word['start'])},{t(w_end)},Cap,,0,0,0,,{{\\pos({w // 2},{int(h * 0.68)})}}{' '.join(parts)}")
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
