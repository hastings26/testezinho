"""Parse the markdown script format described in channel/style-guide.md."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

COMMENT = re.compile(r"<!--.*?-->", re.S)


@dataclass
class Section:
    index: int
    title: str
    subtitle: str = ""
    paragraphs: list[str] = field(default_factory=list)
    # quote cards: (paragraph index the card follows, text)
    quotes: list[tuple[int, str]] = field(default_factory=list)
    visuals: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        t = self.title.lower()
        if t.startswith("cold open"):
            return "cold_open"
        if t.startswith("next time"):
            return "next_time"
        return "chapter"

    @property
    def words(self) -> int:
        return sum(len(p.split()) for p in self.paragraphs)


@dataclass
class Script:
    title: str
    sections: list[Section]

    @property
    def words(self) -> int:
        return sum(s.words for s in self.sections)

    def section(self, kind: str) -> Section | None:
        return next((s for s in self.sections if s.kind == kind), None)


def clean_for_speech(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\w)[*_](.+?)[*_](?!\w)", r"\1", text)
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1", text)  # markdown links
    return re.sub(r"\s+", " ", text).strip()


def parse(path: Path) -> Script:
    raw = COMMENT.sub("", path.read_text(encoding="utf-8"))
    title = ""
    sections: list[Section] = []
    buf: list[str] = []

    def flush():
        if buf and sections:
            para = clean_for_speech(" ".join(buf))
            if para:
                sections[-1].paragraphs.append(para)
        buf.clear()

    for line in raw.splitlines():
        s = line.strip()
        if s.startswith("# ") and not title:
            title = s[2:].strip()
        elif s.startswith("## "):
            flush()
            head = s[3:].strip()
            name, _, sub = head.partition("|")
            sections.append(Section(index=len(sections), title=name.strip(), subtitle=sub.strip()))
        elif not sections:
            continue
        elif s.startswith(">"):
            flush()
            sec = sections[-1]
            sec.quotes.append((max(len(sec.paragraphs) - 1, 0), s.lstrip("> ").strip()))
        elif re.match(r"^\[(VISUAL|IMAGE|SFX|NOTE)\b", s, re.I):
            flush()
            sections[-1].visuals.append(s.strip("[]"))
        elif not s:
            flush()
        else:
            buf.append(s)
    flush()
    return Script(title=title, sections=sections)


def narration_paragraphs(script: Script):
    """Yield (section_index, paragraph_index, text) in reading order."""
    for sec in script.sections:
        for i, p in enumerate(sec.paragraphs):
            yield sec.index, i, p
