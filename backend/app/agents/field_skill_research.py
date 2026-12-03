"""Find cited field skills and pass them through a separate relevance review."""

from collections.abc import Callable
import json
import logging
from pathlib import Path
from uuid import uuid4

from openai import OpenAI, OpenAIError
from openai.types.responses import Response, ResponseUsage
from pydantic import HttpUrl, ValidationError

from app.schemas import ReviewedFieldSkill, SchemaModel, WebResearchStatus, WebSkillSource


logger = logging.getLogger(__name__)
PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
MAX_CANDIDATES = 6
MAX_APPROVED = 3


class FieldSkillCandidate(SchemaModel):
    candidate_id: int
    skill: str
    source_support: str
    sources: list[WebSkillSource]


class FieldSkillVerdict(SchemaModel):
    candidate_id: int
    relevant: bool
    source_supports_skill: bool
    adds_to_postings: bool


class FieldSkillReview(SchemaModel):
    verdicts: list[FieldSkillVerdict]


def cited_candidates(response: Response) -> list[FieldSkillCandidate]:
    """Only keep findings tied to URL citations from the search response."""
    candidates = []
    seen = set()
    for item in response.output:
        if item.type != "message":
            continue
        for content in item.content:
            if content.type != "output_text":
                continue
            offset = 0
            for line in content.text.splitlines(keepends=True):
                end = offset + len(line)
                sources = {}
                claim_end = len(line)
                for citation in content.annotations:
                    if citation.type != "url_citation" or not offset <= citation.start_index < end:
                        continue
                    try:
                        source = WebSkillSource(url=HttpUrl(citation.url), title=citation.title)
                    except ValidationError:
                        continue
                    sources[str(source.url)] = source
                    claim_end = min(claim_end, citation.start_index - offset)
                offset = end
                skill, separator, support = line[:claim_end].partition("|")
                skill = skill.strip()
                support = support.strip()
                if not sources or not separator or not skill or not support:
                    continue
                if len(skill) > 120 or skill.casefold() in seen:
                    continue
                seen.add(skill.casefold())
                candidates.append(FieldSkillCandidate(
                    candidate_id=len(candidates) + 1,
                    skill=skill,
                    source_support=support,
                    sources=list(sources.values()),
                ))
                if len(candidates) == MAX_CANDIDATES:
                    return candidates
    return candidates


def research_field_skills(
    client: OpenAI,
    model: str,
    career_summary: dict,
    on_usage: Callable[[str, ResponseUsage], None] | None,
) -> tuple[list[ReviewedFieldSkill], WebResearchStatus]:
    search_context = {
        "roles": career_summary["target_role_families"],
        "responsibilities": career_summary["preferred_responsibilities"],
        "interests": career_summary["interest_themes"],
    }
    try:
        response = client.responses.create(
            model=model,
            instructions=(PROMPTS / "field_skill_research.md").read_text(encoding="utf-8"),
            input=json.dumps(search_context, ensure_ascii=False),
            tools=[{"type": "web_search"}],
            tool_choice="required",
            max_tool_calls=4,
            store=False,
        )
        if response.usage is not None and on_usage is not None:
            on_usage(response.model or model, response.usage)
        if response.status != "completed" or not any(
            item.type == "web_search_call" and item.status == "completed" and item.action.type == "search"
            for item in response.output
        ):
            raise ValueError("Web search did not complete.")
        candidates = cited_candidates(response)
        if not candidates:
            return [], "no_relevant_findings"

        review = client.responses.parse(
            model=model,
            instructions=(PROMPTS / "field_skill_reviewer.md").read_text(encoding="utf-8"),
            input=json.dumps({
                "confirmed_career_summary": career_summary,
                "candidates": [candidate.model_dump(mode="json") for candidate in candidates],
            }, ensure_ascii=False),
            text_format=FieldSkillReview,
            store=False,
        )
        if review.usage is not None and on_usage is not None:
            on_usage(review.model or model, review.usage)
        result = review.output_parsed
        expected_ids = [candidate.candidate_id for candidate in candidates]
        if result is None or sorted(verdict.candidate_id for verdict in result.verdicts) != expected_ids:
            raise ValueError("Review must judge each returned candidate exactly once.")
    except (OpenAIError, ValueError) as exc:
        logger.warning("Career skill research or review unavailable (error_type=%s)", type(exc).__name__)
        return [], "unavailable"

    approved_ids = {
        verdict.candidate_id for verdict in result.verdicts
        if verdict.relevant and verdict.source_supports_skill and verdict.adds_to_postings
    }
    reviewed = [
        ReviewedFieldSkill(
            requirement_id=f"web-skill-{uuid4()}",
            description=candidate.skill,
            sources=candidate.sources,
        )
        for candidate in candidates if candidate.candidate_id in approved_ids
    ][:MAX_APPROVED]
    return reviewed, "reviewed" if reviewed else "no_relevant_findings"
