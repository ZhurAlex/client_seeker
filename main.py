# Loads .env and fails fast if a required key is missing.
# Must stay the first project import: LangChain reads the keys from the environment.
from client_seeker import settings  # noqa: F401

import argparse
from datetime import datetime

from client_seeker.config import load_preferences
from client_seeker.drafts import write_drafts
from client_seeker.export import save_result
from client_seeker.extract import extract_facts
from client_seeker.llm import LLMClient
from client_seeker.models import RunResult
from client_seeker.profile import load_profile
from client_seeker.scoring import rank
from client_seeker.sources import SOURCES


def main() -> None:
    parser = argparse.ArgumentParser(description="Find freelance leads on DOU and Djinni for a resume.")
    parser.add_argument("--profile", required=True, help="resume name: data/resumes/<name>.pdf")
    args = parser.parse_args()

    llm = LLMClient()
    profile = load_profile(args.profile, llm)
    prefs = load_preferences()

    postings = []
    for keyword in (language.lower() for language in profile.primary_languages):
        for source in SOURCES:
            try:
                found = source.fetch(keyword)
            except Exception as error:  # one unavailable feed must not stop the run
                print(f"{source.name} '{keyword}': failed: {error}")
                continue
            print(f"{source.name} '{keyword}': {len(found)} postings")
            postings.extend(found)

    items = extract_facts(postings, llm)
    leads, excluded = rank(items, profile, prefs)
    print(f"{len(leads)} leads, {len(excluded)} excluded")

    write_drafts(leads[: prefs.top_n], profile, llm)
    result = RunResult(profile=args.profile, generated_at=datetime.now(), leads=leads, excluded=excluded)
    print(f"Saved: {save_result(result)}")
    print(f"View: uv run uvicorn client_seeker.web:app, then http://127.0.0.1:8000/?profile={args.profile}")


if __name__ == "__main__":
    main()
