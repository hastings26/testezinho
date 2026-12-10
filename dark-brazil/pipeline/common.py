"""Shared paths, config loading and ffmpeg helpers."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EPISODES = ROOT / "episodes"
ASSETS = ROOT / "assets"
FONTS = {
    "serif_bold": "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "serif": "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "serif_italic": "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
    "sans_bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "sans": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "mono": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
}
# Drop your own brand fonts in assets/fonts with these names to override.
for key in list(FONTS):
    custom = ASSETS / "fonts" / f"{key}.ttf"
    if custom.exists():
        FONTS[key] = str(custom)


def load_json(path: Path, default=None):
    if not path.exists():
        if default is not None:
            return default
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def config() -> dict:
    return load_json(ROOT / "config.json")


def episode_dir(ref: str) -> Path:
    """Accept 's01e01', 's01e01-lead-masks' or a path."""
    p = Path(ref)
    if p.is_dir():
        return p.resolve()
    matches = sorted(d for d in EPISODES.iterdir() if d.is_dir() and d.name.startswith(ref))
    if len(matches) != 1:
        sys.exit(f"Episode '{ref}' matched {len(matches)} folders in {EPISODES}")
    return matches[0]


def out_dir(ep: Path) -> Path:
    d = ep / "out"
    d.mkdir(exist_ok=True)
    return d


def log(msg: str) -> None:
    print(f"[dbp] {msg}", flush=True)


def run(cmd: list[str], quiet: bool = True) -> None:
    if not quiet:
        log(" ".join(cmd))
    res = subprocess.run(cmd, capture_output=quiet, text=True)
    if res.returncode != 0:
        tail = (res.stderr or "")[-3000:]
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd[:6])} ...\n{tail}")


def ffmpeg(*args: str) -> None:
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args])


def duration(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def require_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is required but not installed")


def ts(seconds: float, sep: str = ",") -> str:
    """Seconds -> HH:MM:SS,mmm (SRT) or HH:MM:SS.mmm."""
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def yt_ts(seconds: float) -> str:
    """Seconds -> YouTube chapter stamp (M:SS or H:MM:SS)."""
    s = int(seconds)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
