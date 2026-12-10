"""Gates and score: pure logic, no I/O (see SPEC section 6).

Unknown = neutral: a stated and matching value gets full points, an unknown
value (`None`) gets half, a stated and non-matching value gets zero.
The exception is seniority: an unknown level gets the least, because such
postings usually ask for senior-level skills.
"""

import re

from client_seeker.config import Preferences
from client_seeker.models import Excluded, Lead, Posting, PostingFacts, Profile, RatePeriod, Schedule, Seniority, WorkFormat


def gate(posting: Posting, facts: PostingFacts, profile: Profile, prefs: Preferences) -> str | None:
    """Return why the posting is excluded, or None if it passes."""
    text = f"{posting.title}\n{posting.text}".casefold()
    for word in prefs.stop_words:
        if word.casefold() in text:
            return f"stop word: {word}"
    if facts.work_format == WorkFormat.onsite:
        return "onsite"
    languages = {language.casefold() for language in profile.primary_languages}
    if facts.primary_language is not None and facts.primary_language.casefold() not in languages:
        return f"language: {facts.primary_language}"
    if not _fits_level(facts.seniority, profile.seniority):
        return f"seniority: {facts.seniority}"
    return None


def score(facts: PostingFacts, profile: Profile, prefs: Preferences) -> dict[str, int]:
    """Points per criterion; the total score is the sum of the values."""
    w = prefs.weights
    return {
        "type": w.type.get(facts.posting_type, 0),
        "format": _known(facts.work_format, w.work_format.get(facts.work_format, 0), max(w.work_format.values())),
        "schedule": _known(facts.schedule, w.flexible_schedule if facts.schedule == Schedule.flexible else 0, w.flexible_schedule),
        "frameworks": _frameworks(facts.stack, profile.frameworks, w.frameworks),
        "rate": _rate(facts, prefs),
        "seniority": _seniority(facts.seniority, profile.seniority, prefs),
    }


def rank(
    items: list[tuple[Posting, PostingFacts]], profile: Profile, prefs: Preferences
) -> tuple[list[Lead], list[Excluded]]:
    """Split postings into leads (best first) and excluded ones with the reason."""
    leads, excluded = [], []
    for posting, facts in items:
        reason = gate(posting, facts, profile, prefs)
        if reason:
            excluded.append(Excluded(posting=posting, reason=reason))
            continue
        breakdown = score(facts, profile, prefs)
        leads.append(Lead(posting=posting, facts=facts, score=sum(breakdown.values()), breakdown=breakdown))
    leads.sort(key=lambda lead: lead.score, reverse=True)
    return leads, excluded


def _known(value: object, points: int, weight: int) -> int:
    """Half the weight when the value is unknown, otherwise the given points."""
    return weight // 2 if value is None else points


def _fits_level(posting: Seniority | None, profile: Seniority | None) -> bool:
    """The posting asks for the profile's level or one step above.

    Applying one level up is normal practice (a strong junior applies to
    middle roles). An unknown profile level fits anything.
    """
    if posting is None or profile is None:
        return True
    levels = list(Seniority)
    return 0 <= levels.index(posting) - levels.index(profile) <= 1


def _seniority(posting: Seniority | None, profile: Seniority | None, prefs: Preferences) -> int:
    """Own level first, one step up next, unknown last (gates drop the rest)."""
    w = prefs.weights.seniority
    if posting is None:
        return w.unknown
    if profile is None or posting == profile:
        return w.match
    return w.one_up


def _frameworks(stack: list[str], frameworks: list[str], weight: int) -> int:
    """Full points if at least one profile framework is in the stack.

    Names are compared by whole words, one name's words inside the other's,
    so "Rails" matches "Ruby on Rails" and "Django REST Framework (DRF)"
    matches "Django", but "SQL" does not match "SQLAlchemy".
    """
    if not stack:
        return weight // 2
    wanted = [words for name in frameworks if (words := _words(name))]
    for item in stack:
        words = _words(item)
        if words and any(words <= name or name <= words for name in wanted):
            return weight
    return 0


def _words(name: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", name.casefold()))


def _rate(facts: PostingFacts, prefs: Preferences) -> int:
    """Full points if the upper bound of the pay reaches the minimum.

    Only USD per hour or per month can be compared; anything else is unknown.
    """
    weight = prefs.weights.rate
    offered = facts.rate_max if facts.rate_max is not None else facts.rate_min
    minimum = {RatePeriod.hour: prefs.min_rate.hour, RatePeriod.month: prefs.min_rate.month}.get(facts.rate_period)
    if offered is None or facts.rate_period not in (RatePeriod.hour, RatePeriod.month) or facts.currency != "USD":
        return weight // 2
    if minimum is None:
        return weight
    return weight if offered >= minimum else 0
