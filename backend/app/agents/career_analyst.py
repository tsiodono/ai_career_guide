from pathlib import Path
import json
from openai import OpenAI
from app.schemas import CareerAnalysisResult


PROMPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "prompts"
    / "career_analyst.md"
)


def load_career_analyst_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")

def analyze_career_interests(
    client: OpenAI,
    model: str,
    job_postings: list[dict[str, object]],
    user_answers: list[str] | None = None,
) -> CareerAnalysisResult:
    input_data = {
        "job_postings": job_postings,
        "user_answers": user_answers or [],
    }

    response = client.responses.parse(
        model=model,
        instructions=load_career_analyst_prompt(),
        input=json.dumps(input_data, ensure_ascii=False),
        text_format=CareerAnalysisResult,
    )

    if response.output_parsed is None:
        raise ValueError("The Career Analyst did not return structured output.")

    return response.output_parsed