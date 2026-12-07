# CLAUDE.md

Robomate test task: client finder for a freelance Python/Rails developer
based on DOU and Djinni RSS feeds. All agreed decisions and open questions
are in [SPEC.md](SPEC.md).

## How we work

- Discuss first, code second. Write code only for items agreed in SPEC.md.
- One topic at a time. End a reply with a single question, not a list.
- Explain what you propose and why: the author defends the solution personally
  and must understand every line.
- Minimal working version, not a product: ~2 evenings, a 3–5 minute demo.
- Record every agreed decision in SPEC.md right away ("Decisions and rationale",
  "Open questions").
- Chat in Russian; all project files (code, comments, docs) in English.

## Hard constraints

- No automatic sending of proposals or emails.
- No HTML scraping: official RSS/APIs only.
- Keys live only in `.env`, never committed.

## Code conventions

- Python 3.13, uv (no Poetry), pytest.
- Setup: `uv sync`. Tests: `uv run pytest`. Add dependencies with `uv add`.
- Pure logic (scoring, filters) separate from I/O (RSS, LLM, export).
- Tests must not require real keys or network access.

Run and test commands will be added once there is code.
