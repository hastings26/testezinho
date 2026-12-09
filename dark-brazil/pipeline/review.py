"""A single self-contained review page per episode: watch, read, check, approve."""
from __future__ import annotations

import html
from pathlib import Path

import gates
from common import load_json, out_dir


def build(ep: Path) -> Path:
    meta = load_json(ep / "episode.json")
    od = out_dir(ep)
    fc = load_json(ep / "factcheck.json", default={"claims": [], "sources": [], "conflicts": [], "legal_review": []})
    errors, warns = gates.check(ep, "render")
    tl = load_json(od / "timeline.json", default={"duration": 0, "dry_run": True})
    desc = (od / "description.txt").read_text(encoding="utf-8") if (od / "description.txt").exists() else ""
    script = (ep / "script.md").read_text(encoding="utf-8")
    e = html.escape

    status_cls = {"verified": "ok", "attributed": "ok", "disputed-flagged": "warn"}
    claims = "".join(
        f"<tr><td>{e(c['id'])}</td><td>{e(c['text'])}</td><td class='{status_cls.get(c['status'], 'bad')}'>{e(c['status'])}</td>"
        f"<td>{e(', '.join(c.get('sources', [])))}</td><td>{e(c.get('note', ''))}</td></tr>" for c in fc["claims"])
    sources = "".join(f"<li><b>{e(s['id'])}</b> {e(s['title'])} <i>({e(s.get('type', ''))})</i>"
                      + (f" <a href='{e(s['url'])}'>link</a>" if s.get("url") else "") + "</li>" for s in fc["sources"])
    conflicts = "".join(f"<li>{e(c)}</li>" for c in fc.get("conflicts", []))
    legal = "".join(f"<li><b>{e(l['person'])}</b>: {e(l['risk'])} → {e(l['handling'])}</li>" for l in fc.get("legal_review", []))
    titles = "".join(f"<li>{e(t)}</li>" for t in meta["title_options"])
    thumbs = "".join(f"<figure><img src='thumb_{i}.jpg'><figcaption>Option {i}</figcaption></figure>"
                     for i in range(1, len(meta["thumbnail_texts"]) + 1) if (od / f"thumb_{i}.jpg").exists())
    gate_html = "".join(f"<li class='bad'>{e(x)}</li>" for x in errors) + "".join(f"<li class='warn'>{e(x)}</li>" for x in warns) \
        or "<li class='ok'>All automated gates pass.</li>"
    video = "final.mp4" if (od / "final.mp4").exists() else "preview.mp4"
    dry = "<p class='bad'><b>DRY RUN:</b> narration is silent placeholder audio. Add the ElevenLabs key to hear the voice.</p>" if tl.get("dry_run") else ""

    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review · {e(meta['id'])}</title><style>
body{{background:#0d0f10;color:#e8e2d6;font:16px/1.55 system-ui,sans-serif;max-width:1100px;margin:0 auto;padding:32px 20px}}
h1{{font-family:Georgia,serif;font-size:34px;margin:0}} h2{{border-top:1px solid #333;padding-top:22px;margin-top:36px;font-family:Georgia,serif}}
.k{{color:#c82626;font:600 13px/1 ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase}}
video{{width:100%;background:#000;border-radius:6px}} .row{{display:grid;grid-template-columns:2fr 1fr;gap:20px;align-items:start}}
.thumbs{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}} img{{width:100%;border-radius:4px}} figure{{margin:0}}
table{{width:100%;border-collapse:collapse;font-size:14px}} td,th{{border-bottom:1px solid #2a2a2a;padding:6px 8px;vertical-align:top;text-align:left}}
.ok{{color:#7fc99a}} .warn{{color:#e2b45a}} .bad{{color:#ff6b6b}} pre{{white-space:pre-wrap;background:#15181a;padding:16px;border-radius:6px;font-size:14px}}
label{{display:block;padding:6px 0}} a{{color:#9cc3ff}}
</style></head><body>
<div class="k">Dark Brazil · review · S{meta['season']:02d}E{meta['number']:02d}</div>
<h1>{e(meta['title_options'][0])}</h1>
<p>Structure: <b>{e(meta['structure'])}</b> · Sensitivity: <b>{e(meta['sensitivity'])}</b> · Runtime: <b>{tl['duration'] / 60:.1f} min</b></p>
{dry}
<h2>1 · Watch (2× speed is fine)</h2>
<div class="row"><video controls preload="metadata" src="{video}"><track kind="captions" src="captions.srt" srclang="en" label="English"></video>
<video controls preload="metadata" src="short.mp4" style="aspect-ratio:9/16"></video></div>
<h2>2 · Automated gates</h2><ul>{gate_html}</ul>
<h2>3 · Fact-check ({len(fc['claims'])} claims)</h2>
<table><tr><th>#</th><th>Claim in script</th><th>Status</th><th>Sources</th><th>Note</th></tr>{claims}</table>
<h3>Source conflicts handled</h3><ul>{conflicts}</ul>
<h3>Legal / people risk</h3><ul>{legal}</ul>
<h3>Sources</h3><ol>{sources}</ol>
<h2>4 · Title and thumbnail</h2><ol>{titles}</ol><div class="thumbs">{thumbs}</div>
<h2>5 · Description</h2><pre>{e(desc)}</pre>
<h2>6 · Your checklist</h2>
<label><input type="checkbox"> Nothing sounds wrong, mispronounced or invented</label>
<label><input type="checkbox"> Living people and accused people are described neutrally and with sources</label>
<label><input type="checkbox"> No moment relies on a victim's suffering</label>
<label><input type="checkbox"> Title and thumbnail are honest about the content</label>
<label><input type="checkbox"> AI-voice disclosure will be ticked on upload (automatic)</label>
<p>To approve, tell Claude: <code>approve {e(meta['id'])} with title N</code>, or run
<code>python pipeline/dbp.py approve {e(meta['id'])} --title N</code>. To request changes, just say what to fix.</p>
<h2>Script</h2><pre>{e(script)}</pre>
</body></html>"""
    out = od / "review.html"
    out.write_text(page, encoding="utf-8")
    return out
