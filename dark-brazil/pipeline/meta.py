"""YouTube metadata: description with chapters and sources, plus Metricool-ready payloads."""
from __future__ import annotations

from pathlib import Path

from common import config, load_json, out_dir, save_json, yt_ts

DISCLOSURE = ("Narration uses a synthetic (AI) voice. Every episode is researched from documented sources, "
              "fact-checked and reviewed by a human before publishing.")


def build(ep: Path) -> dict:
    cfg = config()
    meta = load_json(ep / "episode.json")
    od = out_dir(ep)
    tl = load_json(od / "timeline.json")
    fc = load_json(ep / "factcheck.json", default={"sources": []})

    chapters = []
    for s in tl["sections"]:
        if s["kind"] == "cold_open":
            chapters.append(f"0:00 {meta.get('cold_open_chapter', 'Cold open')}")
        elif s["kind"] == "next_time":
            chapters.append(f"{yt_ts(s['start'])} Next time")
        else:
            chapters.append(f"{yt_ts(s['start'])} {s['title']}")

    src_lines = []
    for s in fc.get("sources", []):
        if s.get("cite_in_description", True):
            src_lines.append(f"- {s['title']}" + (f": {s['url']}" if s.get("url") else ""))

    tags = meta["tags"]
    hashtags = " ".join(f"#{t.replace(' ', '')}" for t in meta.get("hashtags", ["TrueCrime", "Brazil", "Unsolved"]))
    desc = "\n".join([
        meta["hook"], "",
        meta.get("description_body", ""), "",
        "CHAPTERS", *chapters, "",
        "SOURCES", *(src_lines or ["(see pinned comment)"]), "",
        meta.get("sensitivity_note", "This episode discusses real deaths. It contains no graphic imagery."), "",
        DISCLOSURE, "",
        hashtags,
    ]).replace("\n\n\n", "\n\n")
    (od / "description.txt").write_text(desc, encoding="utf-8")

    short_desc = "\n".join([meta.get("short_caption", meta["hook"]), "", "Full case on the channel.", "",
                            DISCLOSURE, "", hashtags + " #Shorts"])
    (od / "short_description.txt").write_text(short_desc, encoding="utf-8")

    title_idx = (meta.get("approved") or {}).get("title_choice", 1) - 1
    payload = {
        "_note": "Fill 'media' with a public video URL (or a Google Drive link if Drive is linked in Metricool), "
                 "then schedule with Metricool createScheduledPost. Never schedule without approval.",
        "video": {
            "text": desc,
            "providers": [{"network": "youtube"}],
            "media": [],
            "autoPublish": True,
            "draft": False,
            "youtubeData": {
                "title": meta["title_options"][title_idx],
                "type": "video",
                "privacy": "public",
                "tags": tags,
                "category": cfg["channel"]["youtube_category"],
                "madeForKids": cfg["channel"]["made_for_kids"],
                "isAiGeneratedContent": cfg["channel"]["ai_disclosure"],
            },
        },
        "short": {
            "text": short_desc,
            "providers": [{"network": "youtube"}],
            "media": [],
            "autoPublish": True,
            "draft": False,
            "youtubeData": {
                "title": meta.get("short_title", meta["title_options"][title_idx])[:95] + " #Shorts",
                "type": "short",
                "privacy": "public",
                "tags": tags,
                "category": cfg["channel"]["youtube_category"],
                "madeForKids": cfg["channel"]["made_for_kids"],
                "isAiGeneratedContent": cfg["channel"]["ai_disclosure"],
            },
        },
    }
    save_json(od / "youtube_payload.json", payload)
    return payload
