"""Create and validate a roadmap against user-confirmed inputs."""
import json
from pathlib import Path
from typing import Callable
from openai.types.responses import ResponseUsage

from app.schemas import RoadmapDraft


class RoadmapValidationError(ValueError):
    """Safe description of a rejected roadmap."""


def create_roadmap(client, model, career, gap, gap_version, corrections, constraints, on_usage: Callable[[str, ResponseUsage], None] | None = None):
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "planner.md").read_text(encoding="utf-8")
    planning_gap = {**gap, "field_skills": [
        {"requirement_id": skill["requirement_id"], "description": skill["description"]}
        for skill in gap.get("field_skills", [])
    ]}
    inputs = {"confirmed_career_summary": career, "gap_analysis": planning_gap, "gap_analysis_version": gap_version, "user_corrections": corrections, "constraints": constraints.model_dump(mode="json")}
    response = client.responses.parse(model=model, instructions=prompt, input=json.dumps(inputs, ensure_ascii=False), text_format=RoadmapDraft, store=False)
    if response.usage is not None and on_usage is not None:
        on_usage(response.model or model, response.usage)
    result = response.output_parsed
    if result is None or result.career_summary_version != career["version"] or result.gap_analysis_version != gap_version:
        raise RoadmapValidationError("Missing output or incorrect input versions.")
    allowed = {c["requirement_id"] for c in corrections if c["answer"] in ("partial", "learning_needed")}
    if result.course_suggestions:
        raise RoadmapValidationError("Course lookup is not available.")
    for week in result.weeks:
        if week.start_date < constraints.start_date or week.end_date > constraints.target_completion_date or (week.end_date - week.start_date).days > 6:
            raise RoadmapValidationError("Roadmap dates are outside the allowed period.")
        if sum(task.estimated_hours for task in week.tasks) > constraints.weekly_study_hours + 0.001:
            raise RoadmapValidationError("Roadmap exceeds weekly study hours.")
        for task in week.tasks:
            if not task.gap_ids or not set(task.gap_ids).issubset(allowed):
                raise RoadmapValidationError("A task refers to an unconfirmed learning need.")
            if task.evidence_references:
                raise RoadmapValidationError("Task evidence is not available to the planner.")
    return result
