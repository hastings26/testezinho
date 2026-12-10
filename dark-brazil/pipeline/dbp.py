#!/usr/bin/env python3
"""Dark Brazil pipeline CLI.

  python pipeline/dbp.py check   s01e01 [--stage script|render|publish]
  python pipeline/dbp.py tts     s01e01 [--dry-run] [--force]
  python pipeline/dbp.py render  s01e01 [--preview] [--until SECONDS]
  python pipeline/dbp.py short   s01e01
  python pipeline/dbp.py thumbs  s01e01
  python pipeline/dbp.py meta    s01e01
  python pipeline/dbp.py review  s01e01
  python pipeline/dbp.py all     s01e01 [--dry-run] [--preview]   # everything above, gated
  python pipeline/dbp.py approve s01e01 --title 2
  python pipeline/dbp.py marathon marathons/season-1.json
  python pipeline/dbp.py next                                     # which backlog case is next
  python pipeline/dbp.py voice-ab s01e01                          # two Shorts, two voices (A/B test)
  python pipeline/dbp.py voice-report                             # read the A/B result
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gates  # noqa: E402
import meta as meta_mod  # noqa: E402
import render  # noqa: E402
import review  # noqa: E402
import tts  # noqa: E402
import voicetest  # noqa: E402
from common import ROOT, episode_dir, load_json, log, require_tools, save_json  # noqa: E402


def gate(ep: Path, stage: str, strict: bool = True) -> bool:
    errors, warns = gates.check(ep, stage)
    for w in warns:
        log(f"WARN  {w}")
    for e in errors:
        log(f"ERROR {e}")
    if errors and strict:
        log(f"gate '{stage}' FAILED for {ep.name}")
        return False
    log(f"gate '{stage}' {'passed' if not errors else 'has errors'} for {ep.name}")
    return not errors


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd")
    ap.add_argument("target", nargs="?")
    ap.add_argument("--stage", default="render")
    ap.add_argument("--dry-run", action="store_true", help="silent placeholder narration, no ElevenLabs calls")
    ap.add_argument("--preview", action="store_true", help="fast 540p render")
    ap.add_argument("--until", type=float, help="render only sections starting before N seconds (opening.mp4)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--title", type=int, default=1)
    a = ap.parse_args()
    require_tools()

    if a.cmd == "next":
        cases = load_json(ROOT / "backlog" / "cases.json")["cases"]
        q = sorted((c for c in cases if c["status"] == "queued"), key=lambda c: c["priority"])
        for c in q[:3]:
            print(f"{c['priority']:>2}  {c['id']:<22} {c['sensitivity']:<6} {c['title']}")
        return
    if a.cmd == "voice-report":
        print(voicetest.report())
        return
    if a.cmd == "marathon":
        render.marathon(Path(a.target).resolve())
        return

    ep = episode_dir(a.target)
    if a.cmd == "check":
        sys.exit(0 if gate(ep, a.stage, strict=False) else 1)
    elif a.cmd == "tts":
        if gate(ep, "script"):
            tts.build(ep, dry_run=a.dry_run, force=a.force)
    elif a.cmd == "render":
        if a.preview or gate(ep, "render"):
            render.long_video(ep, preview=a.preview, until=a.until)
    elif a.cmd == "short":
        render.short_video(ep)
    elif a.cmd == "voice-ab":
        voicetest.render_pair(ep)
    elif a.cmd == "thumbs":
        render.thumbnails(ep)
    elif a.cmd == "meta":
        meta_mod.build(ep)
    elif a.cmd == "review":
        log(f"review page: {review.build(ep)}")
    elif a.cmd == "all":
        if not gate(ep, "script"):
            sys.exit(1)
        tts.build(ep, dry_run=a.dry_run, force=a.force)
        if not a.preview and not gate(ep, "render"):
            log("fact-check gate failed: rendering a PREVIEW only so you can still review it")
            a.preview = True
        render.long_video(ep, preview=a.preview)
        render.short_video(ep)
        render.thumbnails(ep)
        meta_mod.build(ep)
        log(f"review page: {review.build(ep)}")
    elif a.cmd == "approve":
        m = load_json(ep / "episode.json")
        if not gate(ep, "render"):
            sys.exit("cannot approve while the render gate has errors")
        m["approved"] = {"by": "Alex", "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "title_choice": a.title}
        save_json(ep / "episode.json", m)
        meta_mod.build(ep)
        log(f"approved {ep.name} with title: {m['title_options'][a.title - 1]}")
    else:
        sys.exit(f"unknown command {a.cmd}")


if __name__ == "__main__":
    main()
