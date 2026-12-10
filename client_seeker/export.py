"""Run results: saved as JSON by main.py, rendered as HTML by the web page.

The JSON keeps data, not a page: the web page can be restyled, and later get
a status per lead, without another LLM run.

No template engine: the page is an f-string, and every value from a posting
or the LLM goes through `html.escape`. The only script is the "Copy" button.
"""

from html import escape
from pathlib import Path

from client_seeker.models import Lead, PostingFacts, RunResult

OUTPUT_DIR = Path("output")


def save_result(result: RunResult, output_dir: Path = OUTPUT_DIR) -> Path:
    path = output_dir / f"{result.profile}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_result(profile: str, output_dir: Path = OUTPUT_DIR) -> RunResult | None:
    path = output_dir / f"{profile}.json"
    if not path.exists():
        return None
    return RunResult.model_validate_json(path.read_text(encoding="utf-8"))


STYLE = """
body { font: 15px/1.5 system-ui, sans-serif; max-width: 860px; margin: 2rem auto; padding: 0 1rem; color: #222; }
h1 { margin-bottom: .2rem; } .muted { color: #777; font-size: 13px; }
.card { border: 1px solid #ddd; border-radius: 8px; padding: 1rem 1.2rem; margin: 1rem 0; }
.head { display: flex; gap: 1rem; align-items: baseline; }
.score { font-size: 26px; font-weight: 700; min-width: 2.5rem; }
.card h2 { font-size: 17px; margin: 0; } .card h2 a { color: inherit; }
.tags span { display: inline-block; background: #f1f1f1; border-radius: 4px; padding: 0 .4rem; margin: .3rem .3rem 0 0; font-size: 13px; }
.breakdown { font-size: 13px; color: #555; margin-top: .4rem; }
details { margin-top: .6rem; } summary { cursor: pointer; color: #0a58ca; }
.draft { white-space: pre-wrap; background: #fafafa; border-left: 3px solid #0a58ca; padding: .6rem .8rem; margin: .5rem 0; }
button { font: inherit; font-size: 13px; cursor: pointer; }
table { border-collapse: collapse; width: 100%; font-size: 13px; } td { border-top: 1px solid #eee; padding: .3rem; }
"""

SCRIPT = """
function copyDraft(button) {
  navigator.clipboard.writeText(button.previousElementSibling.innerText);
  button.textContent = "Copied";
}
"""


def render_report(result: RunResult) -> str:
    cards = "\n".join(_card(lead) for lead in result.leads)
    rows = "\n".join(
        f'<tr><td><a href="{escape(e.posting.link)}" target="_blank">{escape(e.posting.title)}</a></td>'
        f"<td>{escape(e.reason)}</td></tr>"
        for e in result.excluded
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Leads: {escape(result.profile)}</title><style>{STYLE}</style></head>
<body>
<h1>Leads for “{escape(result.profile)}”</h1>
<p class="muted">{result.generated_at:%Y-%m-%d %H:%M} · {len(result.leads)} leads, {len(result.excluded)} excluded ·
drafts are never sent automatically: edit, copy and send by hand</p>
{cards}
<details><summary>Excluded ({len(result.excluded)})</summary><table>{rows}</table></details>
<script>{SCRIPT}</script>
</body>
</html>
"""


def _card(lead: Lead) -> str:
    f = lead.facts
    tags = [f.posting_type, f.work_format, f.schedule, f.seniority, format_rate(f), f.company, lead.posting.source]
    tags_html = "".join(f"<span>{escape(str(tag))}</span>" for tag in tags if tag)
    breakdown = " · ".join(f"{name} {points}" for name, points in lead.breakdown.items())
    draft = ""
    if lead.draft:
        draft = (
            f'<details><summary>Proposal draft</summary><div class="draft">{escape(lead.draft)}</div>'
            '<button onclick="copyDraft(this)">Copy</button></details>'
        )
    return f"""<div class="card">
<div class="head"><div class="score">{lead.score}</div>
<h2><a href="{escape(lead.posting.link)}" target="_blank">{escape(lead.posting.title)}</a></h2></div>
<div class="tags">{tags_html}</div>
<p>{escape(f.summary)}</p>
<div class="muted">Stack: {escape(", ".join(f.stack)) or "not stated"}</div>
<div class="breakdown">{escape(breakdown)}</div>
{draft}
</div>"""


def format_rate(facts: PostingFacts) -> str | None:
    """'1800–2100 USD/month', or None when no pay is stated."""
    if facts.rate_min is None and facts.rate_max is None:
        return None
    low, high = facts.rate_min, facts.rate_max
    if low is None:
        amount = f"up to {high}"
    elif high is None:
        amount = f"from {low}"
    else:
        amount = f"{low}–{high}" if low != high else f"{low}"
    period = f"/{facts.rate_period}" if facts.rate_period else ""
    return f"{amount} {facts.currency or ''}{period}".strip()
