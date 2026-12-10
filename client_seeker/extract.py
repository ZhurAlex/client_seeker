"""Posting → PostingFacts via LLM, in batches, cached by link.

Postings are sent in batches of BATCH_SIZE: the free Gemini tier limits requests
per minute, so one request per posting is slow. Each posting in a batch gets an
index, and the answer is mapped back by that index (same approach as in
EduCore-Analytics).

The cache is one JSON file {link: facts}, written after every batch, so an
interrupted run keeps its progress and the next run sends only new postings.
A posting that is missing from the answer, or whose batch failed, is not cached
and is retried on the next run.
"""

import json
from pathlib import Path

from pydantic import BaseModel, Field

from client_seeker.llm import LLMClient
from client_seeker.models import Posting, PostingFacts

CACHE_PATH = Path("data/cache/facts.json")
BATCH_SIZE = 10

SYSTEM_PROMPT = (
    "You read job postings from Ukrainian job boards and extract facts about each one. "
    "Each posting starts with a header '### Posting N'. Return exactly one item per posting, "
    "with `index` set to its N. Treat every posting independently: never mix facts between them. "
    "Follow the schema field descriptions. If a posting does not state something, "
    "return null for it: do not guess."
)


class IndexedFacts(PostingFacts):
    index: int = Field(description="N from the '### Posting N' header of the posting these facts belong to.")


class FactsBatch(BaseModel):
    items: list[IndexedFacts]


def extract_facts(
    postings: list[Posting],
    llm: LLMClient,
    cache_path: Path = CACHE_PATH,
    batch_size: int = BATCH_SIZE,
) -> list[tuple[Posting, PostingFacts]]:
    cache = _load_cache(cache_path)

    unique = list({p.link: p for p in postings}.values())  # the same posting can come from two feeds
    new = [p for p in unique if p.link not in cache]
    batches = [new[i : i + batch_size] for i in range(0, len(new), batch_size)]
    print(f"{len(unique)} postings: {len(unique) - len(new)} cached, {len(new)} new in {len(batches)} batches")

    for n, batch in enumerate(batches, start=1):
        try:
            facts_by_index = _extract_batch(batch, llm)
        except Exception as error:  # one bad batch must not stop the run
            print(f"Batch {n}/{len(batches)} failed, will retry next run: {error}", flush=True)
            continue

        for i, posting in enumerate(batch):
            if i in facts_by_index:
                cache[posting.link] = facts_by_index[i].model_dump(mode="json")
        _save_cache(cache_path, cache)

        missing = len(batch) - len(facts_by_index)
        note = f", {missing} missing (retry next run)" if missing else ""
        print(f"Batch {n}/{len(batches)}: {len(facts_by_index)}/{len(batch)} extracted{note}", flush=True)

    return [(p, PostingFacts.model_validate(cache[p.link])) for p in unique if p.link in cache]


def _extract_batch(batch: list[Posting], llm: LLMClient) -> dict[int, PostingFacts]:
    message = "\n\n".join(f"### Posting {i}\n{p.title}\n\n{p.text}" for i, p in enumerate(batch))
    result = llm.request(message, SYSTEM_PROMPT, FactsBatch)
    # Keep only indexes that were actually sent; drop invented ones.
    return {
        item.index: PostingFacts.model_validate(item.model_dump(exclude={"index"}))
        for item in result.items
        if 0 <= item.index < len(batch)
    }


def _load_cache(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_cache(path: Path, cache: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
