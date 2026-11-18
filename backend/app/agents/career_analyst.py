from pathlib import Path
import json
from openai import OpenAI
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
    user_answers: list[dict[str,str]] | None = None,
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
        store=False
    )

    if response.output_parsed is None:
        raise CareerAnalysisValidationError("The model did not return structured output.")

    result = response.output_parsed
    validate_posting_evidence(result, job_postings)

    return result

def validate_posting_evidence(
    result: CareerAnalysisResult,
    job_postings: list[dict[str, object]],
) -> None:
    """Reject invented evidence IDs or quotes before saving a model result."""
    excerpts = {
        (posting["document_id"], excerpt["excerpt_id"]): excerpt["excerpt"]
        for posting in job_postings
        for excerpt in posting["excerpts"]
    }
    references = list(result.source_evidence)
    if result.summary is not None:
        requirements = result.summary.recurring_job_requirements
        ids = [item.requirement_id for item in requirements]
        if len(ids) != len(set(ids)):
            raise CareerAnalysisValidationError("Career requirements must have unique IDs.")
        for requirement in requirements:
            if not requirement.source_evidence:
                raise CareerAnalysisValidationError("Every career requirement needs posting evidence.")
            references.extend(requirement.source_evidence)
    for reference in references:
        original = excerpts.get((reference.document_id, reference.excerpt_id))
        if original is None:
            raise CareerAnalysisValidationError("Career analysis cited unknown posting evidence.")
        if reference.excerpt is not None and reference.excerpt not in original:
            raise CareerAnalysisValidationError("Career analysis quoted text not present in its source.")