"""Resume PDF → Profile, cached as JSON.

The PDF is sent to the LLM as a file (LangChain standard `file` content block),
so no local PDF parser is needed. The result is saved next to the SHA-256 of the
resume: the LLM is called again only when the resume file changes.

The saved JSON is meant to be reviewed and edited by the user. Edits are kept
until the resume itself changes; then the profile is extracted again.
"""

import base64
import hashlib
import json
from pathlib import Path

from client_seeker.llm import LLMClient
from client_seeker.models import Profile

DATA_DIR = Path("data")

SYSTEM_PROMPT = (
    "You extract a developer's professional profile from their resume. "
    "Follow the schema field descriptions. Do not invent anything that is not in the resume."
)


def load_profile(name: str, llm: LLMClient, data_dir: Path = DATA_DIR) -> Profile:
    resume_path = data_dir / "resumes" / f"{name}.pdf"
    profile_path = data_dir / "profiles" / f"{name}.json"

    resume_bytes = resume_path.read_bytes()
    resume_hash = hashlib.sha256(resume_bytes).hexdigest()

    if profile_path.exists():
        saved = json.loads(profile_path.read_text(encoding="utf-8"))
        if saved.get("resume_sha256") == resume_hash:
            return Profile.model_validate(saved["profile"])
        print(f"Resume {resume_path} changed: extracting the profile again (manual edits are replaced).")

    profile = _extract_profile(resume_bytes, resume_path.name, llm)

    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile_path.write_text(
        json.dumps(
            {"resume_sha256": resume_hash, "profile": profile.model_dump(mode="json")},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"Profile saved to {profile_path}. Review it and edit if needed.")
    return profile


def _extract_profile(resume_bytes: bytes, filename: str, llm: LLMClient) -> Profile:
    message = [
        {"type": "text", "text": "Extract the profile from this resume."},
        {
            "type": "file",
            "base64": base64.b64encode(resume_bytes).decode("ascii"),
            "mime_type": "application/pdf",
            "filename": filename,
        },
    ]
    return llm.request(message, SYSTEM_PROMPT, Profile)
