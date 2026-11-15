from pathlib import Path


PROMPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "prompts"
    / "career_analyst.md"
)


def load_career_analyst_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")