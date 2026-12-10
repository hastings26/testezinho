"""Video rendering: long episode, vertical Short, thumbnails and sleep-marathon cuts."""
from __future__ import annotations

import random
import re
from pathlib import Path

from PIL import Image

import subs
import visuals
from common import ASSETS, ROOT, config, ffmpeg, load_json, log, out_dir, save_json, yt_ts

ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")


def _year(text: str) -> str:
    m = re.search(r"(1[5-9]\d\d|20\d\d)", text or "")
    return m.group(1) if m else ""


def _section_images(ep: Path, idx: int) -> list[Path]:
    d = ep / "images"
    if not d.exists():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_EXT and p.name.startswith(f"{idx:02d}"))


def _image_tag_png(ep: Path, idx: int, w: int, h: int, tmp: Path) -> Path | None:
    """If any image used for this section is AI-generated, return a corner 'Illustration' tag overlay."""
    manifest = load_json(ep / "images" / "manifest.json", default={})
    files = _section_images(ep, idx)
    if not any(manifest.get(p.name, {}).get("source") == "ai" for p in files):
        return None
    out = tmp / f"tag_ai_{w}x{h}.png"
    if not out.exists():
        from PIL import ImageDraw
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        s = min(w, h) / 1080
        f = visuals.font("mono", int(22 * s))
        text = "ILLUSTRATION · AI RECONSTRUCTION"
        tw = d.textlength(text, font=f)
        x, y = w - tw - int(48 * s), h - int(64 * s)
        d.rectangle((x - 14 * s, y - 8 * s, x + tw + 14 * s, y + 34 * s), fill=(0, 0, 0, 150))
        d.text((x, y), text, font=f, fill=(232, 226, 214, 210))
        img.save(out)
    return out


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    r = max(w / img.width, h / img.height)
    img = img.convert("RGB").resize((int(img.width * r) + 1, int(img.height * r) + 1), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _bed_inputs(dur: float, cfg: dict) -> tuple[list[str], str, int]:
    """Ambient drone (always) + optional music from assets/music, returns (inputs, filter, count)."""
    rc = cfg["render"]
    inputs = ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anoisesrc=color=brown:amplitude=0.6:sample_rate=44100"]
    filt = f"lowpass=f=160,lowpass=f=160,volume={rc['ambient_bed_db']}dB,aformat=channel_layouts=stereo"
    music = sorted((ASSETS / "music").glob("*.mp3")) + sorted((ASSETS / "music").glob("*.m4a"))
    if music:
        track = random.Random(dur).choice(music)
        inputs += ["-stream_loop", "-1", "-t", f"{dur:.2f}", "-i", str(track)]
        return inputs, filt, 2
    return inputs, filt, 1


def mix_audio(narration_args: list[str], dur: float, dest: Path, fade_out: float = 2.0) -> None:
    cfg = config()
    bed_in, bed_f, n = _bed_inputs(dur, cfg)
    fc = [f"[0:a]aformat=channel_layouts=stereo,apad=whole_dur={dur:.2f},asplit=2[nar][sc]", f"[1:a]{bed_f}[amb]"]
    if n == 2:
        fc.append(f"[2:a]volume={cfg['render']['music_bed_db']}dB,aformat=channel_layouts=stereo[mus]")
        fc.append("[amb][mus]amix=inputs=2:normalize=0[bed0]")
    else:
        fc.append("[amb]anull[bed0]")
    fc.append("[bed0][sc]sidechaincompress=threshold=0.03:ratio=6:attack=40:release=600[bed]")
    fc.append(f"[nar][bed]amix=inputs=2:normalize=0,afade=t=out:st={max(0, dur - fade_out):.2f}:d={fade_out},"
              f"loudnorm=I=-15:TP=-1.5:LRA=9[out]")
    ffmpeg(*narration_args, *bed_in, "-filter_complex", ";".join(fc), "-map", "[out]",
           "-t", f"{dur:.2f}", "-c:a", "aac", "-b:a", "192k", str(dest))


XFADE_S = 1.2


def _segment(images: list[Image.Image], overlays: list[tuple[Path, float, float]], dur: float,
             w: int, h: int, fps: int, enc: list[str], dest: Path, tmp: Path, zoom_in: bool) -> None:
    frames_total = max(1, round(dur * fps))
    per = [frames_total // len(images)] * len(images)
    per[-1] += frames_total - sum(per)
    args, fc = [], []
    k = len(images)
    # crossfade between stills: every clip but the last runs `xf` frames long, overlapping the next
    xf = min(round(XFADE_S * fps), min(per) // 3) if k > 1 else 0
    for i, (im, nf) in enumerate(zip(images, per)):
        p = tmp / f"{dest.stem}_bg{i}.png"
        _cover(im, int(w * 1.2), int(h * 1.2)).save(p)
        args += ["-i", str(p)]
        n = nf + (xf if i < k - 1 else 0)
        zin = zoom_in if i % 2 == 0 else not zoom_in
        z = f"1+0.12*on/{n}" if zin else f"1.12-0.12*on/{n}"
        fc.append(f"[{i}:v]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={w}x{h}:fps={fps},setsar=1[b{i}]")
    if xf:
        last, acc = "b0", 0
        for i in range(1, k):
            acc += per[i - 1]
            out = "bg" if i == k - 1 else f"x{i}"
            fc.append(f"[{last}][b{i}]xfade=transition=fade:duration={xf / fps:.3f}:offset={acc / fps:.3f}[{out}]")
            last = out
    else:
        fc.append("".join(f"[b{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=0[bg]")
    last = "bg"
    for j, (png, a, b) in enumerate(overlays):
        idx = k + j
        args += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", str(png)]
        fd = min(0.6, (b - a) / 3)
        fc.append(f"[{idx}:v]format=rgba,fade=t=in:st={a:.2f}:d={fd:.2f}:alpha=1,fade=t=out:st={b - fd:.2f}:d={fd:.2f}:alpha=1[o{j}]")
        fc.append(f"[{last}][o{j}]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[v{j}]")
        last = f"v{j}"
    fc.append(f"[{last}]noise=alls=4:allf=t,format=yuv420p[vout]")
    ffmpeg(*args, "-filter_complex", ";".join(fc), "-map", "[vout]", "-frames:v", str(frames_total),
           "-r", str(fps), *enc, str(dest))


def long_video(ep: Path, preview: bool = False, until: float | None = None) -> Path:
    """Render the episode. `until` (seconds) renders only the sections that start before it, to opening.mp4."""
    cfg = config()
    rc = cfg["render"]
    meta = load_json(ep / "episode.json")
    od = out_dir(ep)
    tl = load_json(od / "timeline.json")
    w, h, fps = (960, 540, 15) if preview else (rc["width"], rc["height"], rc["fps"])
    enc = ["-c:v", "libx264", "-preset", "ultrafast" if preview else rc["preset"],
           "-crf", str(rc["crf"] + (5 if preview else 0)), "-g", str(fps * 2), "-pix_fmt", "yuv420p"]
    tmp = od / "render_tmp"
    tmp.mkdir(exist_ok=True)
    secs = tl["sections"]
    if until is not None:
        secs = [s for s in secs if s["start"] < until]
    total = secs[-1]["end"] + 1.0 if until is not None else tl["duration"]
    segs = []
    chapter_no = 0
    for n, s in enumerate(secs):
        start = 0.0 if n == 0 else s["start"]
        end = secs[n + 1]["start"] if n + 1 < len(secs) else total
        dur = end - start
        imgs = [Image.open(p) for p in _section_images(ep, s["index"])] or [
            visuals.background(int(w * 1.2), int(h * 1.2), f"{meta['id']}-{s['index']}",
                               _year(s["subtitle"]), palette=meta.get("palette"))]
        overlays = []
        if s["kind"] == "chapter":
            chapter_no += 1
            off = 0.4
            if chapter_no == 1:
                tc = tmp / "title.png"
                visuals.title_card(w, h, meta.get("on_screen_title") or tl["title"],
                                   f"Dark Brazil · Season {meta['season']}, Episode {meta['number']}").save(tc)
                overlays.append((tc, 0.3, min(5.5, dur - 0.5)))
                off = 6.0
            cc = tmp / f"chap{n}.png"
            visuals.chapter_card(w, h, f"Chapter {ROMAN[chapter_no] if chapter_no < len(ROMAN) else chapter_no}",
                                 s["title"], s["subtitle"]).save(cc)
            if dur > off + 2:
                overlays.append((cc, off, min(off + 4.8, dur - 0.3)))
        elif s["kind"] == "next_time":
            cc = tmp / f"chap{n}.png"
            visuals.chapter_card(w, h, "Next time on Dark Brazil", meta.get("next_case_title", s["title"]),
                                 s["subtitle"]).save(cc)
            overlays.append((cc, 0.4, max(1.0, dur - 0.5)))
        # quote cards
        from script import parse
        sec_obj = parse(ep / "script.md").sections[s["index"]]
        paras = [p for p in tl["paragraphs"] if p["section"] == s["index"]]
        for qi, (pidx, text) in enumerate(sec_obj.quotes):
            if pidx < len(paras):
                a = paras[pidx]["start"] - start + 0.6
                b = paras[pidx]["end"] - start
                if b - a > 2:
                    qc = tmp / f"quote{n}_{qi}.png"
                    visuals.quote_card(w, h, text).save(qc)
                    overlays.append((qc, a, b))
        tag = _image_tag_png(ep, s["index"], w, h, tmp)
        if tag:
            overlays.insert(0, (tag, 0.0, dur))
        seg = tmp / f"seg{n:02d}.mp4"
        log(f"render section {n} '{s['title']}' {dur:.1f}s ({len(imgs)} image(s), {len(overlays)} overlay(s))")
        _segment(imgs, overlays, dur, w, h, fps, enc, seg, tmp, zoom_in=n % 2 == 0)
        segs.append(seg)

    lst = tmp / "segments.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in segs))
    video = tmp / "video.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(video))
    audio = tmp / "audio.m4a"
    mix_audio(["-t", f"{total:.3f}", "-i", str(od / "narration.wav")], total, audio)
    final = od / ("opening.mp4" if until is not None else "preview.mp4" if preview else "final.mp4")
    ffmpeg("-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c", "copy",
           "-movflags", "+faststart", "-shortest", str(final))
    # captions + chapters
    cs = subs.cues(tl["words"])
    subs.write_srt(cs, od / "captions.srt")
    log(f"wrote {final.name} ({total / 60:.1f} min) and captions.srt ({len(cs)} cues)")
    return final


def short_video(ep: Path) -> Path:
    """The main Short: the episode's cold open, in the episode's narrator voice."""
    od = out_dir(ep)
    tl = load_json(od / "timeline.json")
    cold = next(s for s in tl["sections"] if s["kind"] == "cold_open")
    return render_short(ep, od / "narration.wav", tl["words"], cold["start"], cold["end"], cold["index"], "short.mp4")


def render_short(ep: Path, audio_src: Path, words: list[dict], start: float, end: float,
                 section_index: int, out_name: str, label_text: str | None = None) -> Path:
    """Vertical Short from any stretch of narration: audio_src[start:end] with word-timed captions."""
    cfg = config()
    sc = cfg["short"]
    meta = load_json(ep / "episode.json")
    od = out_dir(ep)
    clip_end = min(end + 0.3, start + cfg["script_rules"]["cold_open_max_seconds"])
    clip = clip_end - start
    total = clip + sc["end_card_seconds"]
    w, h, fps = sc["width"], sc["height"], cfg["render"]["fps"]
    tmp = od / "render_tmp" / Path(out_name).stem
    tmp.mkdir(parents=True, exist_ok=True)

    imgs = [Image.open(p) for p in _section_images(ep, section_index)] or [
        visuals.background(int(w * 1.2), int(h * 1.2), f"{meta['id']}-short-{section_index}",
                           _year(meta.get("short_label", "")), palette=meta.get("palette"))]
    label = tmp / "short_label.png"
    lab = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    from PIL import ImageDraw
    d = ImageDraw.Draw(lab)
    f = visuals.font("mono", 40)
    text = (label_text or meta.get("short_label", "TRUE CASE")).upper()
    tw = d.textlength(text, font=f)
    d.rectangle(((w - tw) / 2 - 24, 210, (w + tw) / 2 + 24, 274), fill=(0, 0, 0, 200))
    d.text(((w - tw) / 2, 218), text, font=f, fill=visuals.BONE)
    lab.save(label)
    endc = tmp / "short_end.png"
    visuals.title_card(w, h, meta.get("on_screen_title") or meta["title_options"][0], sc["end_card_text"]).save(endc)

    silent = tmp / "short_silent.mp4"
    enc = ["-c:v", "libx264", "-preset", cfg["render"]["preset"], "-crf", str(cfg["render"]["crf"]), "-pix_fmt", "yuv420p"]
    _segment(imgs, [(label, 0.0, clip), (endc, clip, total)], total, w, h, fps, enc, silent, tmp, zoom_in=True)
    ass = tmp / "short.ass"
    subs.write_short_ass(words, ass, start, clip_end, w, h, "DejaVu Sans")
    captioned = tmp / "short_captioned.mp4"
    ffmpeg("-i", str(silent), "-vf", f"ass={ass}", *enc, str(captioned))
    audio = tmp / "short_audio.m4a"
    mix_audio(["-ss", f"{start:.3f}", "-t", f"{clip:.3f}", "-i", str(audio_src)], total, audio, 1.5)
    out = od / out_name
    ffmpeg("-i", str(captioned), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c", "copy",
           "-movflags", "+faststart", "-shortest", str(out))
    log(f"wrote {out_name} ({total:.1f}s)")
    return out


def thumbnails(ep: Path) -> list[Path]:
    meta = load_json(ep / "episode.json")
    od = out_dir(ep)
    custom = sorted(p for p in (ep / "images").glob("thumb*") if p.suffix.lower() in IMG_EXT) if (ep / "images").exists() else []
    out = []
    for i, t in enumerate(meta["thumbnail_texts"], 1):
        bg = Image.open(custom[(i - 1) % len(custom)]) if custom else visuals.background(
            1280, 720, f"{meta['id']}-thumb{i}", _year(meta.get("short_label", "")), palette=meta.get("palette"))
        p = od / f"thumb_{i}.jpg"
        visuals.thumbnail(_cover(bg, 1280, 720), t["text"], t.get("accent", ""), meta.get("short_label", ""), p)
        out.append(p)
    log(f"wrote {len(out)} thumbnails")
    return out


def marathon(spec_path: Path) -> Path:
    """Concatenate rendered episodes (without their 'Next time' teasers) into a sleep marathon."""
    spec = load_json(spec_path)
    od = spec_path.parent / spec_path.stem / "out"
    od.mkdir(parents=True, exist_ok=True)
    from common import episode_dir
    lines, chapters, t = [], [], 0.0
    for ref in spec["episodes"]:
        ep = episode_dir(ref)
        final = ep / "out" / "final.mp4"
        if not final.exists():
            raise SystemExit(f"{ep.name} has no final.mp4: render it first")
        tl = load_json(ep / "out" / "timeline.json")
        nxt = next((s for s in tl["sections"] if s["kind"] == "next_time"), None)
        outpoint = nxt["start"] if (nxt and spec.get("cut_next_time", True)) else tl["duration"]
        lines.append(f"file '{final.resolve()}'\noutpoint {outpoint:.3f}\n")
        chapters.append(f"{yt_ts(t)} {load_json(ep / 'episode.json')['title_options'][0]}")
        t += outpoint
    lst = od / "concat.txt"
    lst.write_text("".join(lines))
    out = od / "marathon.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out))
    (od / "chapters.txt").write_text("\n".join(chapters) + "\n")
    log(f"wrote {out} ({t / 3600:.2f} h, {len(chapters)} episodes)")
    return out
