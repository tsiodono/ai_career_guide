from pathlib import Path
import json
from typing import Callable
from openai import OpenAI
from openai.types.responses import ResponseUsage
from app.schemas import CareerAnalysisResult


PROMPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "prompts"
    / "career_analyst.md"
)

class CareerAnalysisValidationError(ValueError):
    """A safe, application-generated reason a model result cannot be used."""

def load_career_analyst_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")

def analyze_career_interests(
    client: OpenAI,
    model: str,
    job_postings: list[dict[str, object]],
    user_answers: list[dict[str, str]] | None = None,
    remaining_questions: int = 6,
    on_usage: Callable[[str, ResponseUsage], None] | None = None,
) -> CareerAnalysisResult:
    input_data = {
        "job_postings": job_postings,
        "user_answers": user_answers or [],
        "remaining_questions": remaining_questions,
    }

    response = client.responses.parse(
        model=model,
        instructions=load_career_analyst_prompt(),
        input=json.dumps(input_data, ensure_ascii=False),
        text_format=CareerAnalysisResult,
        store=False,
    )

    if response.usage is not None and on_usage is not None:
        on_usage(response.model or model, response.usage)

    if response.output_parsed is None:
        raise CareerAnalysisValidationError("The model did not return structured output.")

    result = response.output_parsed
    if len(result.questions) > min(3, remaining_questions):
        raise CareerAnalysisValidationError("The model exceeded the remaining career question limit.")
    validate_posting_sources(result, job_postings)
    return result


def validate_posting_sources(
    result: CareerAnalysisResult,
    job_postings: list[dict[str, object]],
) -> None:
    """Ensure career claims refer only to submitted job posting documents."""
    document_ids = {posting["document_id"] for posting in job_postings}
    references = list(result.source_document_ids)
    if result.summary is not None:
        requirements = result.summary.recurring_job_requirements
        ids = [item.requirement_id for item in requirements]
        if len(ids) != len(set(ids)):
            raise CareerAnalysisValidationError("Career requirements must have unique IDs.")
        for requirement in requirements:
            if not requirement.source_document_ids:
                raise CareerAnalysisValidationError("A career requirement is missing its source posting.")
            references.extend(requirement.source_document_ids)
    unknown_documents = set(references) - document_ids
    if unknown_documents:
        raise CareerAnalysisValidationError("The analysis cited an unknown job posting.")
