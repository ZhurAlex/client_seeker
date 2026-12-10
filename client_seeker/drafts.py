"""Proposal drafts for the top leads via LLM, in batches.

Drafts are only written, never sent: they go into the export, and the user
edits and sends them by hand. They are not cached: they depend on the profile
and on which leads made the top, and N is small.

Batching and index mapping work as in extract.py.
"""

import re

from pydantic import BaseModel, Field

from client_seeker.llm import LLMClient
from client_seeker.models import Lead, Profile

BATCH_SIZE = 5  # a draft is longer than extracted facts, so fewer per request

SYSTEM_PROMPT = (
    "You write short first-contact proposals from a freelance developer to the author "
    "of a job posting. The developer's profile comes first, then postings, each starting "
    "with a header '### Posting N'. Return exactly one draft per posting, with `index` set to its N.\n"
    "Rules for every draft:\n"
    "- Write in the language given in the posting's 'Language' line.\n"
    "- 4 to 6 sentences, plain text, no subject line, no placeholders like [Name].\n"
    "- Say what caught the developer's interest in this specific posting.\n"
    "- Mention only experience that is in the profile; never invent skills, years or projects.\n"
    "- Match the tone to the posting type: for 'project' and 'contract' talk about the task, "
    "approach and availability; for 'staff' and 'agency' write a brief cover letter.\n"
    "- End with a concrete next step, e.g. a short call or a question about the task."
)


def posting_language(text: str) -> str:
    """'uk' if most letters of the description are Cyrillic, otherwise 'en'.

    Decided by code, not the LLM, and only from the description: DOU appends
    a Ukrainian tail to every RSS title ("в Company, $1000, віддалено"), which
    made the LLM answer Ukrainian to English postings.
    """
    letters = re.findall(r"[^\W\d_]", text)
    cyrillic = sum("а" <= ch.lower() <= "я" or ch.lower() in "іїєґё" for ch in letters)
    return "uk" if letters and cyrillic / len(letters) > 0.5 else "en"


class Draft(BaseModel):
    index: int = Field(description="N from the '### Posting N' header of the posting this draft answers.")
    text: str = Field(description="The proposal text, ready to edit and send by hand.")


class DraftBatch(BaseModel):
    items: list[Draft]


def write_drafts(leads: list[Lead], profile: Profile, llm: LLMClient, batch_size: int = BATCH_SIZE) -> None:
    """Fill `draft` on the given leads in place; a failed batch leaves them empty."""
    batches = [leads[i : i + batch_size] for i in range(0, len(leads), batch_size)]
    for n, batch in enumerate(batches, start=1):
        try:
            drafts = _draft_batch(batch, profile, llm)
        except Exception as error:  # one bad batch must not stop the run
            print(f"Drafts batch {n}/{len(batches)} failed: {error}", flush=True)
            continue
        for i, lead in enumerate(batch):
            lead.draft = drafts.get(i)
        print(f"Drafts batch {n}/{len(batches)}: {len(drafts)}/{len(batch)} written", flush=True)


def _draft_batch(batch: list[Lead], profile: Profile, llm: LLMClient) -> dict[int, str]:
    postings = "\n\n".join(
        f"### Posting {i}\n"
        f"Type: {lead.facts.posting_type}\n"
        f"Language: {posting_language(lead.posting.text)}\n"
        f"{lead.posting.title}\n\n{lead.posting.text}"
        for i, lead in enumerate(batch)
    )
    message = f"## Developer profile\n{profile.model_dump_json(indent=2)}\n\n## Postings\n{postings}"
    result = llm.request(message, SYSTEM_PROMPT, DraftBatch)
    return {item.index: item.text for item in result.items if 0 <= item.index < len(batch)}
