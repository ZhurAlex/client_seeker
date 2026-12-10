"""Data models.

Field descriptions are part of the LLM prompt: `with_structured_output` sends
them to the model as the JSON schema, so they say what to extract and how.

Unknown values are always `None`: scoring treats `None` as neutral
(half points), so the LLM must not guess when the text says nothing.
"""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Seniority(StrEnum):
    junior = "junior"
    middle = "middle"
    senior = "senior"


class PostingType(StrEnum):
    project = "project"
    contract = "contract"
    staff = "staff"
    agency = "agency"


class WorkFormat(StrEnum):
    remote = "remote"
    hybrid = "hybrid"
    onsite = "onsite"


class Schedule(StrEnum):
    flexible = "flexible"
    fixed = "fixed"


class Employment(StrEnum):
    full_time = "full-time"
    part_time = "part-time"
    project = "project"


class RatePeriod(StrEnum):
    hour = "hour"
    month = "month"
    project = "project"


# ── Profile: extracted from the resume once, then reviewed by the user ──


class Profile(BaseModel):
    primary_languages: list[str] = Field(
        description=(
            "Programming languages the person actually works in professionally "
            "(main commercial experience), e.g. ['Python', 'Ruby']. "
            "Do not include languages that are only mentioned or used occasionally."
        )
    )
    frameworks: list[str] = Field(
        default_factory=list,
        description="Frameworks and libraries the person knows well, e.g. 'Django', 'FastAPI', 'Rails'.",
    )
    other_skills: list[str] = Field(
        default_factory=list,
        description="Other technologies and tools: databases, infrastructure, secondary languages.",
    )
    seniority: Seniority | None = None
    years_experience: float | None = Field(None, description="Total years of commercial experience.")
    summary: str = Field(description="Two or three sentences about the person's experience, in English.")


# ── Posting: one item from an RSS feed, filled in by code ──


class Posting(BaseModel):
    source: Literal["dou", "djinni"]
    link: str
    title: str
    text: str
    published_at: datetime | None = None


# ── PostingFacts: what the LLM extracts from a posting ──


class PostingFacts(BaseModel):
    posting_type: PostingType = Field(
        description=(
            "project: a one-off piece of work to build or fix something "
            "(e.g. 'we are looking to develop an application'). "
            "contract: ongoing work for a contractor or freelancer, often hourly or part-time. "
            "staff: a regular employee position in the hiring company. "
            "agency: posted by a recruiting, outsourcing or outstaffing agency on behalf of a client."
        )
    )
    company: str | None = Field(None, description="Hiring company name, null if not stated.")
    primary_language: str | None = Field(
        None,
        description=(
            "The main programming language of the role, the one the work is mostly done in. "
            "A language mentioned only as a nice-to-have or a side tool is not the main one."
        ),
    )
    stack: list[str] = Field(default_factory=list, description="Frameworks, libraries and tools required.")
    seniority: Seniority | None = None
    work_format: WorkFormat | None = None
    schedule: Schedule | None = Field(
        None, description="flexible only if the posting says so explicitly; null if not stated."
    )
    employment: Employment | None = None
    rate_min: int | None = Field(None, ge=0, description="Lower bound of the pay, a number only.")
    rate_max: int | None = Field(None, ge=0, description="Upper bound of the pay, a number only.")
    rate_period: RatePeriod | None = Field(None, description="What the pay is for: per hour, per month or the whole project.")
    currency: str | None = Field(None, description="ISO 4217 code, e.g. 'USD', 'EUR', 'UAH'.")
    summary: str = Field(description="One sentence in English: what needs to be done.")


# ── Lead: a posting that passed the gates, with its score ──


class Lead(BaseModel):
    posting: Posting
    facts: PostingFacts
    score: int
    breakdown: dict[str, int] = Field(description="Points per scoring criterion, shown in the export.")
    draft: str | None = None


class Excluded(BaseModel):
    posting: Posting
    reason: str = Field(description="Which gate excluded it, e.g. 'language: Groovy'.")


# ── RunResult: what one run saves to output/<profile>.json for the web page ──


class RunResult(BaseModel):
    profile: str
    generated_at: datetime
    leads: list[Lead]
    excluded: list[Excluded]
