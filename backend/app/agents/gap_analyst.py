import json
from pathlib import Path
import unicodedata
from typing import Callable
from openai.types.responses import ResponseUsage

from app.schemas import GapAnalysisResult


class GapAnalysisValidationError(ValueError):
    """A safe application-generated reason a model result was rejected."""


def analyze_gap(client, model, career, resume, on_usage: Callable[[str, ResponseUsage], None] | None = None):
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "gap_analyst.md").read_text(encoding="utf-8")
    response = client.responses.parse(
        model=model, instructions=prompt,
        input=json.dumps({"confirmed_career_summary": career, "resume": resume}, ensure_ascii=False),
        text_format=GapAnalysisResult, store=False,
    )
    if response.usage is not None and on_usage is not None:
        on_usage(response.model or model, response.usage)
    result = response.output_parsed
    if result is None or result.career_summary_version != career["version"]:
        raise GapAnalysisValidationError("Invalid gap analysis version or missing output")
    requirements = {x["requirement_id"]: x for x in career["summary"]["recurring_job_requirements"]}
    ids = [x.requirement_id for x in result.assessments]
    if len(ids) != len(set(ids)) or not set(ids).issubset(requirements):
        raise GapAnalysisValidationError("Invalid requirement IDs")
    references = []
    for item in result.assessments:
        if item.requirement != requirements[item.requirement_id]["description"]:
            raise GapAnalysisValidationError("Requirement text does not match")
        if item.evidence_status in ("supported", "transferable") and not item.evidence:
            raise GapAnalysisValidationError("Assessment requires evidence")
        references.extend(item.evidence)
    for fact in (result.education.university, result.education.degree, result.education.major_or_field, result.education.graduation_date):
        if fact is not None:
            references.append(fact.evidence)
    for ref in references:
        validate_resume_reference(ref, resume)
    return result


def normalized_source(text):
    """Normalize PDF whitespace/Unicode and retain original character offsets."""
    characters, offsets = [], []
    for index, character in enumerate(text):
        for normalized in unicodedata.normalize("NFKC", character):
            if normalized.isspace():
                if characters and characters[-1] == " ":
                    offsets[-1] = (offsets[-1][0], index + 1)
                    continue
                normalized = " "
            characters.append(normalized)
            offsets.append((index, index + 1))
    return "".join(characters), offsets


def match_resume_excerpt(quote, source):
    """Return the original source span; reject paraphrases and invented words."""
    needle = normalized_source(quote)[0].strip()
    if not needle:
        raise GapAnalysisValidationError("Resume evidence quote is empty")
    normalized, offsets = normalized_source(source)
    start = normalized.find(needle)
    if start < 0:
        raise GapAnalysisValidationError("Resume evidence quote does not match the uploaded text")
    return source[offsets[start][0]:offsets[start + len(needle) - 1][1]]


def validate_resume_reference(ref, resume):
    if ref.document_id != resume["document_id"]:
        raise GapAnalysisValidationError("Resume evidence uses an unknown document ID")
    if ref.excerpt_id != resume["excerpt_id"]:
        raise GapAnalysisValidationError("Resume evidence uses an unknown excerpt ID")
    if ref.excerpt is not None:
        # Display the extracted source wording, including its original spacing.
        ref.excerpt = match_resume_excerpt(ref.excerpt, resume["text"])
