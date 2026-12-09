# Dark Brazil: the production pipeline

True dark cases from Brazil and Latin America, researched from Portuguese sources and
produced by a weekly automated run. A human (Alex) reviews and approves every episode.
That review is the part that keeps the channel monetisable and legally safe, so it isn't optional.

```
backlog/cases.json ──► research ──► script.md ──► fact-check ──► ElevenLabs ──► render ──► review page ──► Alex approves ──► Metricool ──► YouTube
   (20 cases)        (Claude)     (Claude)     (gate: blocks)   narration    video, Short,    (out/review.html)              (scheduled, AI
                                                                              thumbs, subs                                     disclosure on)
```

## What's here

| Path | What it is |
|---|---|
| `RUNBOOK.md` | Step-by-step instructions the weekly scheduled session follows |
| `channel/style-guide.md` | Voice, red lines, six rotating episode structures, script format |
| `backlog/cases.json` | 20 cases with priority, sensitivity and status |
| `episodes/s01e01-lead-masks/` | Episode 1: script, metadata and a 28-claim fact-check |
| `pipeline/dbp.py` | CLI: `check`, `tts`, `render`, `short`, `thumbs`, `meta`, `review`, `all`, `approve`, `marathon`, `next` |
| `config.json` | Voice, render, Short and schedule settings |
| `marathons/` | Specs for 2–3 hour sleep marathons, re-cut from rendered episodes |

## Quick start

```bash
pip install -r requirements.txt          # Pillow + requests; ffmpeg must be installed
python pipeline/dbp.py check s01e01      # run the gates
python pipeline/dbp.py all s01e01 --dry-run --preview   # whole pipeline, silent audio, 540p (about 6 min)
python pipeline/dbp.py all s01e01        # the real thing (needs the ElevenLabs credential)
open episodes/s01e01-lead-masks/out/review.html
```

## The gates (enforced in code, not by promises)

- **Script gate** (runs before any ElevenLabs credits are spent): cold open must fit a Short,
  2,200–4,000 words, last section is a cliffhanger, red-line words flagged, and the
  **episode structure can't repeat any of the last 2 episodes**. That last rule is the guard
  against YouTube's "repetitive content" policy.
- **Render gate:** `factcheck.json` must exist, with at least 10 claims, each with a valid source and a status of
  `verified`, `attributed` or `disputed-flagged`. High-sensitivity cases need Alex's explicit OK.
  If it fails, `all` renders only a watermark-quality preview.
- **Publish gate:** Alex's approval plus all outputs present.

## Voice: ElevenLabs

- `config.json → voice.voice_id` (best) or `voice_name`. Restricted keys often can't list voices,
  so a voice ID avoids that.
- Key: in Claude Code cloud sessions it's stored as a network secret for `api.elevenlabs.io`
  (header `xi-api-key`) and injected by the proxy. Locally: `export ELEVENLABS_API_KEY=...`.
  The key needs **Text to Speech** access only.
- Uses `/with-timestamps`, so captions and the Short's word-by-word subtitles line up exactly with the voice.
- Narration is cached per paragraph, so fixing one paragraph re-voices only that paragraph.
- Cost: one episode is about 14,000 characters. Check ElevenLabs' current plans, but a
  100k-credit tier covers about 6 episodes a month with room for re-takes.

## Visuals: the honest weak spot

By default every scene gets a procedurally generated "case file" background (fog, survey grid,
the year as a watermark), with chapter cards, quote cards, slow zoom, grain and an ambient
drone. It costs nothing and looks consistent, but **on its own it won't hold viewers for
20 minutes**. To upgrade a section, drop images into `episodes/<ep>/images/NN-anything.jpg`
(NN = section number); several images make a slideshow. `thumb*.jpg` there replaces the
thumbnail background. Music: put royalty-free tracks in `assets/music/` and they are mixed in
and ducked under the narration automatically.

Good image sources: public-domain archive photos (Arquivo Nacional, Biblioteca Nacional),
Wikimedia Commons, licensed stock, or AI-generated scene art (never of real victims' faces).

## Review delivery and publishing

- **Metricool can schedule YouTube videos and Shorts**, with the AI-content flag, from
  `out/youtube_payload.json`. **The brand has no networks connected yet**: connect YouTube in
  Metricool first. Metricool needs the video as a public URL or a Google Drive link.
- Rendered media is not committed to git. Still to decide: where the review copy lives
  (Google Drive is the natural choice, since Metricool can pull from it directly).
