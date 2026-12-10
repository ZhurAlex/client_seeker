# Client Seeker — Specification

> Living document: records agreed decisions and open questions.
> Code is written only for items agreed here.

## 1. Goal

Robomate test task (AI Automation Developer): "Build an automation for finding clients
in any field."

The system finds clients for a freelance/contract Python/Rails developer: it collects
fresh postings from DOU and Djinni, uses an LLM to tell projects and contracts apart from
staff positions and agencies, scores the fit against a profile and drafts a proposal.
A human sends the proposal.

**Client** = whoever publishes a project or a contract. Staff positions are kept,
but ranked lower.

Repository description:
> AI-powered client finder for freelance Python/Rails developers: pulls fresh postings
> from DOU and Djinni RSS feeds, classifies them with an LLM (project, contract, staff
> or agency), scores the fit against a configurable profile and drafts a proposal for
> a human to review and send.

## 2. Scope

**In the first version:**
- two sources: DOU RSS and Djinni RSS;
- fact extraction and posting classification via LLM (structured output);
- deterministic scoring against a profile from config;
- proposal drafts for the top N;
- results saved as JSON and shown on a read-only FastAPI page, sorted by score (CSV / Google Sheets is a stretch goal);
- tests for pure logic.

**Deliberately out of scope:**
- automatic sending of proposals or emails (human-in-the-loop);
- HTML scraping: official RSS feeds only;
- LinkedIn: no legal access to job postings (the Jobs API is partner/ATS-only,
  scraping is prohibited by the terms);
- Upwork: the API requires key approval, which won't fit the deadline. Candidate for
  the next source.

**Constraints:** ~2 evenings, a 3–5 minute Loom demo, deadline ≈ Dec 11–12, 2026,
free API tiers where possible.

## 3. Sources

| Source | URL | Contents | Limitations |
|---|---|---|---|
| DOU | `https://jobs.dou.ua/vacancies/feeds/?category=Python` | 25 latest postings per category, full description (HTML), title "Role в Company, City, format" | only the latest 25, no history |
| Djinni | `https://djinni.co/jobs/rss/?primary_keyword=Python` | ~75 postings per keyword, full description (HTML) | company is not in the title, sometimes not in the text either |

Checked 2026-12-08: both are case-insensitive. Ruby: DOU 4 postings, Djinni 0 (keyword
valid, just empty). Djinni ignores an unknown keyword and returns all categories.

Both feeds checked on 2026-12-07: HTTP 200, `application/rss+xml`, not disallowed by
robots.txt. Categories/keywords (Python, Ruby, …) are set in config.

Observation: Djinni has project postings ("We are looking to develop … application").
These are the most valuable leads.

## 4. Pipeline

```
resume (PDF) → profile.json (LLM, once; re-extracted only if the file hash changes)

fetch (RSS) → normalize (HTML → text) → prefilter (stop words, no LLM)
  → extract (LLM, cached by link) → language gate (code)
  → score (code + profile) → drafts for top N (LLM) → export
```

Designed for scheduled runs (cron / n8n): each run processes only new postings,
already processed ones come from the cache.

The profile is chosen per run (e.g. `--profile rails`), so several resumes can be used.

## 5. Data model (draft)

### Profile

Two parts:

- `profile.json` — extracted from the resume by the LLM, then reviewed and edited by
  the user if needed (human-in-the-loop for the profile too):
  `primary_languages` (what the user actually works in, used as the gate),
  `frameworks`, `other_skills`, `seniority`, `years_experience`, `summary`.
- `preferences.toml` — filled in manually, because a resume usually has none of this:
  top N for drafts, minimum rate (monthly and hourly), stop words / excluded
  industries (empty for the author, but the mechanism stays for other users),
  scoring weights.

The resume PDF is sent to the LLM as a file (LangChain standard `file` content block),
as already done in EduCore-Analytics. Both Gemini and OpenAI accept PDF input, so the
fallback chain works for this step too. No local PDF parser is needed.

### Posting

What the LLM extracts from a posting:

| Field | Type | Why |
|---|---|---|
| `posting_type` | project / contract / staff / agency | the key signal: client or employer |
| `company` | str \| None | grouping, deduplication |
| `primary_language` | str \| None | the language gate; "mentioned somewhere" is not enough |
| `stack` | list[str] | frameworks and tools, for the score |
| `seniority` | junior / middle / senior \| None | |
| `work_format` | remote / hybrid / onsite \| None | gate + score |
| `schedule` | flexible / fixed \| None | score |
| `employment` | full-time / part-time / project \| None | shown in the table, not scored |
| `rate_min`, `rate_max` | int \| None | compared with the minimum rate |
| `rate_period` | hour / month / project \| None | a project price cannot be compared → treated as unknown |
| `currency` | str \| None | |
| `summary` | str | one line: "what needs to be done" |
| `posting_language` | ISO 639-1 | draft language = posting language |

Link, source and publication date are filled in by code, not by the LLM.

Unknown is always `None` (no separate "unknown" enum value). Field descriptions in
`models.py` are part of the prompt: they are sent to the LLM as the JSON schema.

## 6. Scoring (draft)

The score is computed by code, not by the LLM: deterministic, explainable, testable.
Weights live in `preferences.toml`.

**Gates (pass/fail, before scoring):**
- stop words → excluded;
- `work_format` = onsite → excluded (remote work is a requirement; unknown and hybrid pass);
- `primary_language` not in the profile's `primary_languages` → excluded;
  `None` passes (unknown = neutral: mixed stacks like Python + TypeScript have no
  single main language).
  A wrong language is not "a lower score": a Java posting is not considered at all.
- `seniority` more than one step above the profile's level → excluded (a junior profile
  does not see senior roles; a middle profile sees senior); unknown passes.
  The RSS category alone is not enough (the Djinni Python feed contains a Jira role).

**Score (only for postings that passed the gates; total 100):**
- type: project 25, contract 20, staff 5, agency 0;
- format: remote 20, hybrid 5;
- flexible schedule: 10;
- framework match with the profile: 0–20 (full if at least one profile framework is in
  the stack, compared by whole words; empty stack = unknown);
- rate at or above the minimum: 5 (upper bound vs `min_rate`; only USD per hour or
  per month is comparable, anything else = unknown);
- seniority: own level 20, one step up 8, not stated 0 (an exception to "unknown =
  neutral": such postings usually ask for senior-level skills).

**Unknown = neutral:** a stated and matching value gets full points, an unknown value
gets half, a stated and non-matching value gets zero. Rate and schedule are usually not
stated, and a good project must not sink just because the client omitted them.

Rate weighs less than format and schedule on purpose: those matter more to the author.

The export shows the score breakdown per item.

## 7. Decisions and rationale

| Decision | Why |
|---|---|
| Client search for a freelancer, not job search | answers the task directly; useful to the author; differs from the webinar project about job search on DOU |
| Proposal on the platform instead of cold emails | the client has already published the need; cold outreach is a sales team's job and not needed by a solo developer |
| DOU and Djinni RSS | official channels, no registration, no scraping |
| LLM extracts facts, code computes the score | an LLM score drifts between runs and is unexplainable; the LLM is used where the text is free-form |
| Human-in-the-loop | the system prepares a draft, the decision to send is the human's |
| Profile from the resume via LLM, cached as JSON | any freelancer can plug in their own resume; drafts use real experience; one LLM call per resume version |
| Preferences in a separate manual file | a resume does not contain format, rate or excluded industries |
| Language as a gate, not a weight | a posting in the wrong language is irrelevant regardless of other factors |
| PDF only, no DOCX | PDF is the format resumes are sent in; DOCX is not accepted everywhere and would need a local parser |
| Resume PDF sent to the LLM as a file | proven in EduCore-Analytics; both providers in the chain accept PDF; no parser dependency |
| LangChain: `with_structured_output` + `with_fallbacks` | the author's working code from EduCore-Analytics; one extraction call does not need an agent loop (`create_agent`) |
| Onsite as a gate | remote work is a requirement, onsite postings are noise; hybrid stays with a low score |
| Unknown values score half | most postings omit rate and schedule; zero would punish missing data |
| Part-time is neither rewarded nor penalized | acceptable to the author, so it is only shown |
| HTML report instead of CSV; CSV / Google Sheets only if time allows | a person reads long drafts badly in table cells; one self-contained HTML file (f-string + `html.escape`, no template engine) shows cards by score, the breakdown, a collapsible draft with a Copy button and the excluded postings with reasons; it also demos well. Sheets needs a Google service account (~20–40 min) |
| `main.py` saves `output/<profile>.json`; a read-only FastAPI page renders it | the page shows data, not a pre-built file, so it can be restyled (or get a per-lead status later) without another LLM run; no "Run" button: a run takes minutes and would need background jobs |
| Dedup by posting link only; no cross-source merge in v1 | the link is needed for the cache anyway; Djinni often omits the company and names differ across sites, so merging is unreliable — listed under next steps |
| MVP first, extensions later | n8n and Google Sheets are decided only after the MVP works; the README gets a short "How to plug into n8n" section |
| `.env` is loaded once in `main.py` (via `client_seeker.settings`) | the entry point configures the environment; modules do not import settings just to load keys; tests load `.env.test` in `conftest.py` |
| `LLMClient` class instead of a function; scoring stays as functions | models are built once; the client is passed into profile/extract/drafts, so tests use a fake client instead of `@patch`; classes only where there is state or interchangeable implementations |
| One `RssSource` class, two instances | both feeds are plain RSS 2.0 and differ only in URL; the LLM reads the company from the title, so no per-site parsing |
| Feed keywords come from `profile.primary_languages` | one field drives both feed selection and the language gate; another resume switches feeds automatically |
| Drop Djinni items whose `<category>` differs from the keyword | Djinni silently returns all categories for an unknown keyword (checked 2026-12-08); DOU returns an empty feed instead |
| Optional LangSmith tracing via env vars only | LangChain traces automatically when `LANGSMITH_TRACING=true`; shows which provider answered, latency and retries; no code change |
| Postings extracted in batches of 10, mapped back by index | the free tier limits requests per minute: one request per posting took ~100 s each, a batch of 6 took ~30 s; only sent indexes are accepted, missing ones are retried next run; small batches limit the loss on failure and fact mixing (same approach as EduCore) |
| Language gate passes `primary_language = None` | mixed-stack postings (Codebridge: Python + TypeScript) are valid leads; the score still ranks them, and excluding unknowns would contradict "unknown = neutral" |
| Preferences in TOML (`data/preferences.toml`), validated by Pydantic | `tomllib` is in the standard library (no `pyyaml` dependency), same format as `pyproject.toml`; validation turns a typo in a weight into a clear error |
| Framework match: one common framework = full points, names compared by whole words | a share of matches punishes long stacks full of tools (Docker, AWS); plain substring matching gave false hits ("SQL" in "SQLAlchemy") |
| Seniority fits = the profile's level or one step above | the level is set per resume by the user (strong junior in Python, middle in Ruby); applying one level up is normal, and 5 points only nudge the order, never exclude |
| Seniority is also a gate: more than one step above the profile → excluded | as a 5-point criterion it barely mattered: a "Senior & Team Lead" mentorship ranked first (90) for a junior profile; a role the user cannot get is not "a lower score", same as a wrong language |
| Seniority weighs 20 (own level 20, one up 8, unknown 0); type, schedule and rate give up 15 points | own-level postings should come first, but softly: a great middle contract may still beat a weak junior staff role; an unstated level usually hides senior requirements; the best posting still scores 100 and rate stays below format and schedule |
| Drafts: top N only, in the posting's language, batches of 5, not cached | the user sends by hand anyway; the posting language is already extracted; drafts are longer than facts, so smaller batches; they depend on the profile and the top, so caching gains little |
| Draft language is detected by code from the description (Cyrillic share > 50% → uk, else en), not by the LLM | DOU appends a Ukrainian tail to every RSS title ("в Rangein, $1000–3000, віддалено"), so the LLM answered Ukrainian to English postings; a letter count is deterministic, testable and needs no re-extraction |
| Gemini → OpenAI, no Mistral | Mistral did not work in EduCore and adds nothing essential; both keys are required: the chain is always Gemini → OpenAI, no branching |

The LLM wrapper is based on the author's EduCore-Analytics (`app/providers.py`).

## 8. Code structure

```
main.py            # entry point: uv run main.py --profile python → output/python.json
client_seeker/
  models.py        # Pydantic: Profile, Posting (from RSS), PostingFacts (from LLM), Lead (scored)
  settings.py      # env vars from .env (keys), fails fast if a required one is missing
  config.py        # reads preferences.toml
  sources.py       # RssSource: fetch (httpx) + parse_feed (pure); DOU and Djinni are two instances
  llm.py           # Gemini → OpenAI chain (based on EduCore's providers.py)
  profile.py       # resume PDF → profile.json, re-extracted only when the hash changes
  extract.py       # posting → PostingFacts, cached by link
  scoring.py       # gates + score, pure functions, no I/O
  drafts.py        # proposal drafts for the top N
  export.py        # RunResult JSON save/load + HTML rendering (pure f-string)
  web.py           # FastAPI page: uv run uvicorn client_seeker.web:app, GET /?profile=python
tests/             # scoring, gates, RSS parsing on a saved fixture, cache
data/              # resumes/<name>.pdf, profiles/<name>.json, cache/ (all gitignored); preferences.toml
```

- Flat package: the pure logic / I/O boundary is kept by module, not by folders.
- Synchronous LLM calls: 50–100 postings per run with a cache; simpler code.
- Dependencies: httpx, beautifulsoup4, langchain + Gemini and OpenAI providers,
  python-dotenv, fastapi + uvicorn; preferences are read with the standard `tomllib`. RSS is parsed with the standard `xml.etree`.

**Implementation order:**
- Evening 1 (data): models, sources + fixtures, `llm.py`, profile extraction, posting
  extraction with cache. Result: JSON with facts, classification quality checked by eye.
- Evening 2 (logic and output): scoring with tests, drafts, HTML report, `main.py`, README.

## 9. Open questions

- [x] Profile: from the resume (PDF) + manual preferences.
- [x] Preferences content: remote only (onsite is a gate), flexible schedule, part-time OK,
  minimum rate with low weight, no excluded industries.
- [x] LLM wrapper: LangChain, Gemini → OpenAI (both keys required), no Mistral.
- [x] Resume formats: PDF only (DOCX dropped: not accepted everywhere, and LLMs do not take it as a file).
- [x] LLM keys: Gemini (primary) and OpenAI (fallback), both in `.env`.
- [x] Export: JSON per run + read-only FastAPI page; CSV / Google Sheets (with a `status` column) as a stretch goal.
- [x] Deduplication: by link only; cross-source merge by company goes to README "Next steps".
- [x] n8n: postponed until after the MVP (with Google Sheets).
- [x] Loom video: 4 minutes: problem → live demo of the page → how it works → decisions → next steps.
- [x] Tests: skipped; code was not a required deliverable, the video is. Pure modules
  (`scoring`, `parse_feed`, `posting_language`) are ready for tests as a next step.
- [x] Code structure and implementation order (section 8).
