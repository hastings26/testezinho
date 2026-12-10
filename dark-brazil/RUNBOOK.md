# Weekly run: what the scheduled Claude Code session does

This is the instruction set for the weekly scheduled task. A fresh Claude Code session
opens this repository, reads this file and works through it top to bottom. Alex's only
job is step 8.

Rules that override everything below:
- **Never publish or schedule anything without Alex's approval** (`episode.json → approved`).
- **Never invent facts, quotes or dialogue.** If a fact can't be sourced, cut it.
- **Skip `sensitivity: high` cases** unless the backlog entry has `"ok_by_alex": true`.
- If any step fails, stop, write what failed into `episodes/<ep>/out/RUN_REPORT.md` and report it.

## 1. Pick the case
`python pipeline/dbp.py next` lists the next queued cases. Take the highest-priority one that is
allowed (see rules). Set its status to `researching` in `backlog/cases.json`.

## 2. Research (Portuguese first)
- Search in Portuguese and English. Prefer, in order: period press scans (Biblioteca Nacional
  Hemeroteca Digital, O Globo Acervo, Estadão Acervo), official reports (court, police, IAEA,
  CENIPA for air accidents), academic work, Brazilian journalism, then English summaries.
- Write `episodes/<ep>/research.md`: timeline, people (mark living / deceased / unknown),
  every fact with a source id, and a list of conflicts between sources.

## 3. Choose a structure
Read `channel/style-guide.md`. Pick a structure **not used in the last 2 episodes**
(the gate enforces this). Pick the one that suits the case, not the easiest.

## 4. Write the script
`episodes/<ep>/script.md` in the style-guide format: cold open under 75 seconds (~140 words), 5–8 chapters,
`## Next time` teasing the *next* backlog case (vague, no unverified facts), 1,800–3,000 words.
Then write `episode.json` (copy the fields from `s01e01-lead-masks/episode.json`).

## 5. Red-team fact-check
Re-read the script as a hostile fact-checker and a family member of the victims. Write
`factcheck.json`: every factual sentence becomes a claim with a status
(`verified` = 2+ independent sources, `attributed` = one source and the script names it,
`disputed-flagged` = sources conflict and the script says so). Anything `unverified` must be
cut or rewritten, then re-checked. Fill `legal_review` for every named person.
`python pipeline/dbp.py check <ep> --stage render` must pass.

## 6. Produce
```bash
python pipeline/dbp.py all <ep>          # narration, video, Short, thumbnails, metadata, review page
python pipeline/dbp.py voice-ab <ep>     # while config voice_test.enabled: two Shorts, two voices
```
Without an ElevenLabs credential, use `--dry-run --preview` and say so in the report.

## 7. Package and notify
- Write `out/RUN_REPORT.md`: case, structure, runtime, gate warnings, open fact-check items,
  ElevenLabs characters used.
- Commit `research.md`, `script.md`, `episode.json`, `factcheck.json` (never the `out/` media)
  on a branch `episodes/<ep>`, push and open a draft PR titled `Review: <episode title>`.
- Deliver the review package (see README › Review delivery) and send Alex the link.
- Set the backlog status to `rendered`.

## 8. Alex reviews (about 2 hours a week)
Alex watches at 2×, reads the fact-check table and replies with either fixes or
`approve <ep> with title N`.

## 9. After approval (a session Alex starts, or the next weekly run)
- `python pipeline/dbp.py approve <ep> --title N`, then `check --stage publish`.
- Schedule with Metricool (`createScheduledPost`) using `out/youtube_payload.json`:
  long video at the configured publish slot, the Short 2 days earlier as the teaser.
  `isAiGeneratedContent` is always true.
- Voice A/B: publish both A/B Shorts (same week, different days), and after 7 days copy views,
  'stayed to watch' % and average % viewed from YouTube Studio into `experiments/voice-ab.json`.
  Run `dbp.py voice-report`; when it names a winner, set `voice.voice_id` and `voice_test.enabled: false`.
- Every 6 episodes, build a marathon (`marathons/*.json`) and a 3–4 case compilation.
- Set backlog status to `published`.
