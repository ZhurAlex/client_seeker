"""Web page with the results of the last run: uv run uvicorn client_seeker.web:app

Read-only: it renders output/<profile>.json that main.py saved. Runs stay in
the console, because they take minutes and the page would need background jobs.
"""

import re

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from client_seeker.export import OUTPUT_DIR, load_result, render_report

app = FastAPI(title="client-seeker")


@app.get("/", response_class=HTMLResponse)
def report(profile: str | None = None) -> str:
    if profile is None:
        links = "".join(f'<li><a href="/?profile={p.stem}">{p.stem}</a></li>' for p in sorted(OUTPUT_DIR.glob("*.json")))
        return f"<!DOCTYPE html><h1>Profiles</h1><ul>{links or '<li>no runs yet: uv run main.py --profile NAME</li>'}</ul>"
    if not re.fullmatch(r"[\w-]+", profile):  # the name becomes a file path: no slashes or dots
        raise HTTPException(400, "Invalid profile name")
    result = load_result(profile)
    if result is None:
        raise HTTPException(404, f"No results for '{profile}': run uv run main.py --profile {profile}")
    return render_report(result)
