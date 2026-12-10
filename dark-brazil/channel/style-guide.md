# Dark Brazil: style guide

The rules every script follows. The weekly run reads this before writing.

## Voice

- One narrator, always the same ElevenLabs voice. Calm, close, slightly dry. Never shouting, never "hey guys".
- British English spelling. Portuguese names and places spelt correctly, with accents (Niterói, not Niteroi).
- Short sentences in tense moments. Longer ones for context.
- Say a Portuguese phrase in Portuguese once, then translate it. That is the channel's edge.
- No invented dialogue. If we quote someone, it is from a source and attributed.

## Red lines (monetisation and decency)

- Tension, never gore. No description of injuries, decomposition or suffering beyond what the story needs in one plain sentence.
- No speculation presented as fact. Use "according to O Cruzeiro", "police believed", "it has never been proven".
- Every named living person, or anyone accused of a crime, needs a source and neutral wording.
- Skip cases where the main draw would be a victim's suffering. `sensitivity: high` cases need Alex's OK before scripting.
- End on the people, not the spectacle.

## Episode structures (rotate: never repeat one used in the last 2 episodes)

| id | Shape | Good for |
|---|---|---|
| `cold-case` | Discovery → victims' last days → investigation → theories → what we actually know | Unsolved deaths |
| `countdown` | Told against the clock, hour by hour, to the moment it went wrong | Disasters, accidents |
| `legend-vs-record` | Open with the legend as people tell it, then rebuild it from documents, scene by scene | Hauntings, UFOs, myths |
| `two-timelines` | Alternate the event and a later investigation (exhumation, trial, journalist) | Forensic reveals |
| `place-biography` | The place is the main character across decades | Institutions, towns, islands |
| `survivor-led` | Follow one or two survivors or witnesses through it | Survival stories |

## Script format (what the pipeline parses)

```markdown
# Episode title

## Cold open
Narration paragraphs. This section becomes the Short (keep it under 75 seconds, ~140 words).

## Chapter title | Place, date
Narration paragraphs.

> Quote card text shown on screen (not narrated twice: narrate it in the paragraph).

[VISUAL: note for the editor or image search, not narrated]
<!-- comments are ignored -->

## Next time
Cliffhanger teaser for the next case (15–25 seconds).
```

- Target length: 1,800–3,000 words (15–25 minutes at ~115 wpm with the slow narrator voice).
- 5–8 chapters. Each chapter becomes a YouTube chapter marker automatically.
- The last section is always `## Next time`.

## Titles and thumbnails

- Title pattern options: "The ___ of ___" (place-led), "Two Men, Two Lead Masks, One Note" (concrete-detail), "Brazil's Most ___ Unsolved Case" (superlative, only if defensible).
- Thumbnail text: 2–4 words, all caps, one red accent word. Never a real victim's face.
- Compilation titles: "3 Disturbing True Cases from the Amazon" style, filled from `compilation_themes` in the backlog.
