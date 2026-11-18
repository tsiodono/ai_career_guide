import json
from pathlib import Path

from app.schemas import GapAnalysisResult


def analyze_gap(client, model, career, resume):
    prompt = (Path(__file__).resolve().parents[1] / "prompts" / "gap_analyst.md").read_text(encoding="utf-8")
    response = client.responses.parse(
        model=model, instructions=prompt,
        input=json.dumps({"confirmed_career_summary": career, "resume": resume}, ensure_ascii=False),
        text_format=GapAnalysisResult, store=False,
    )
    result = response.output_parsed
    if result is None or result.career_summary_version != career["version"]:
        raise ValueError("Invalid gap analysis version or missing output")
    requirements = {x["requirement_id"]: x for x in career["summary"]["recurring_job_requirements"]}
    ids = [x.requirement_id for x in result.assessments]
    if len(ids) != len(set(ids)) or not set(ids).issubset(requirements):
        raise ValueError("Invalid requirement IDs")
    references = []
    for item in result.assessments:
        if item.requirement != requirements[item.requirement_id]["description"]:
            raise ValueError("Requirement text does not match")
        if item.evidence_status in ("supported", "transferable") and not item.evidence:
            raise ValueError("Assessment requires evidence")
        references.extend(item.evidence)
    for fact in (result.education.university, result.education.degree, result.education.major_or_field, result.education.graduation_date):
        if fact is not None:
            references.append(fact.evidence)
    for ref in references:
        if ref.document_id != resume["document_id"] or ref.excerpt_id != resume["excerpt_id"] or (ref.excerpt is not None and ref.excerpt not in resume["text"]):
            raise ValueError("Invalid resume evidence")
    return result
