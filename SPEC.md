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
- export of a sorted table to CSV (Google Sheets is a stretch goal);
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
- `preferences.yaml` — filled in manually, because a resume usually has none of this:
  allowed work formats, minimum rate (monthly and hourly), stop words / excluded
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
| `schedule` | flexible / fixed / unknown | score |
| `employment` | full-time / part-time / project | shown in the table, not scored |
| `rate_min`, `rate_max` | int \| None | compared with the minimum rate |
| `rate_period` | hour / month / project \| None | a project price cannot be compared → treated as unknown |
| `currency` | str \| None | |
| `summary` | str | one line: "what needs to be done" |
| `language` | ISO 639-1 | draft language = posting language |

Link, source and publication date are filled in by code, not by the LLM.

## 6. Scoring (draft)

The score is computed by code, not by the LLM: deterministic, explainable, testable.
Weights live in `preferences.yaml`.

**Gates (pass/fail, before scoring):**
- stop words → excluded;
- `work_format` = onsite → excluded (remote work is a requirement; unknown and hybrid pass);
- `primary_language` not in the profile's `primary_languages` → excluded.
  A wrong language is not "a lower score": a Java posting is not considered at all.
  The RSS category alone is not enough (the Djinni Python feed contains a Jira role).

**Score (only for postings that passed the gates; total 100):**
- type: project 30, contract 25, staff 10, agency 0;
- format: remote 20, hybrid 5;
- flexible schedule: 15;
- framework match with the profile: 0–20;
- rate at or above the minimum: 10;
- seniority fits the profile: 5.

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
| CSV first, Google Sheets only if time allows | CSV needs no setup; Sheets needs a Google service account the author has not set up before (~20–40 min) |
| Dedup by posting link only; no cross-source merge in v1 | the link is needed for the cache anyway; Djinni often omits the company and names differ across sites, so merging is unreliable — listed under next steps |
| MVP first, extensions later | n8n and Google Sheets are decided only after the MVP works; the README gets a short "How to plug into n8n" section |
| Gemini → OpenAI, no Mistral | Mistral did not work in EduCore and adds nothing essential; OpenAI is added only if its key is set |

The LLM wrapper is based on the author's EduCore-Analytics (`app/providers.py`).

## 8. Code structure

```
main.py            # entry point: uv run main.py --profile python
client_seeker/
  models.py        # Pydantic: Profile, Posting (from RSS), PostingFacts (from LLM), Lead (scored)
  config.py        # reads preferences.yaml
  sources/
    rss.py         # shared: fetch a feed, HTML → text
    dou.py         # DOU adapter: title "Role в Company, ..."
    djinni.py      # Djinni adapter
  llm.py           # Gemini → OpenAI chain (based on EduCore's providers.py)
  profile.py       # resume PDF → profile.json, re-extracted only when the hash changes
  extract.py       # posting → PostingFacts, cached by link
  scoring.py       # gates + score, pure functions, no I/O
  drafts.py        # proposal drafts for the top N
  export.py        # CSV
tests/             # scoring, gates, RSS parsing on a saved fixture, cache
data/              # resumes and cache (gitignored), preferences.yaml
```

- Flat package: the pure logic / I/O boundary is kept by module, not by folders.
- Synchronous LLM calls: 50–100 postings per run with a cache; simpler code.
- Dependencies: httpx, beautifulsoup4, langchain + Gemini and OpenAI providers, pyyaml,
  python-dotenv. RSS is parsed with the standard `xml.etree`.

**Implementation order:**
- Evening 1 (data): models, sources + fixtures, `llm.py`, profile extraction, posting
  extraction with cache. Result: JSON with facts, classification quality checked by eye.
- Evening 2 (logic and output): scoring with tests, drafts, CSV, `main.py`, README.

## 9. Open questions

- [x] Profile: from the resume (PDF) + manual preferences.
- [x] Preferences content: remote only (onsite is a gate), flexible schedule, part-time OK,
  minimum rate with low weight, no excluded industries.
- [x] LLM wrapper: LangChain, Gemini → OpenAI (optional), no Mistral.
- [x] Resume formats: PDF only (DOCX dropped: not accepted everywhere, and LLMs do not take it as a file).
- [ ] Available LLM keys.
- [x] Export: CSV; Google Sheets (with a `status` column) as a stretch goal.
- [x] Deduplication: by link only; cross-source merge by company goes to README "Next steps".
- [x] n8n: postponed until after the MVP (with Google Sheets).
- [ ] Loom video structure (after the MVP).
- [x] Code structure and implementation order (section 8).
