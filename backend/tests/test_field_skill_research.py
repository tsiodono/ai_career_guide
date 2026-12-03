"""Offline checks for the review gate and résumé evidence in research-assisted gaps."""

import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from openai import OpenAIError

from app.agents.field_skill_research import FieldSkillReview
from app.agents.gap_analyst import GapAnalysisValidationError, analyze_gap
from app.schemas import GapAnalysisResult


CAREER = {
    "version": 2,
    "summary": {
        "target_role_families": ["Backend developer"],
        "preferred_responsibilities": ["Maintain production APIs"],
        "interest_themes": ["Reliable services"],
        "interest_narrative": "Wants to troubleshoot service failures.",
        "recurring_job_requirements": [
            {"requirement_id": "api", "description": "Build APIs"},
        ],
    },
}
RESUME = {"document_id": "resume", "excerpt_id": "text", "text": "Built APIs."}
SOURCE_URL = "https://example.org/service-reliability"


def search_response():
    content = "Distributed tracing | Teams trace requests across services. [1]\n"
    content += "Illustration | Illustrators sketch concepts. [2]\n"
    content += "Uncited skill | No citation here."
    return SimpleNamespace(status="completed", usage=None, output=[
        SimpleNamespace(
            type="web_search_call", status="completed", action=SimpleNamespace(type="search"),
        ),
        SimpleNamespace(type="message", content=[
            SimpleNamespace(type="output_text", text=content, annotations=[
                SimpleNamespace(
                    type="url_citation", start_index=content.index("[1]"),
                    title="Service reliability", url=SOURCE_URL,
                ),
                SimpleNamespace(
                    type="url_citation", start_index=content.index("[2]"),
                    title="Illustration", url="https://example.org/illustration",
                ),
            ]),
        ]),
    ])


def gap_response(field=None, field_evidence=None):
    assessments = [{
        "requirement_id": "api", "requirement": "Build APIs", "importance": "high",
        "evidence_status": "supported", "rationale": "The résumé describes building APIs.",
        "evidence": [{"document_id": "resume", "excerpt_id": "text", "excerpt": "Built APIs"}],
    }]
    confirmations = []
    if field is not None:
        assessments.append({
            "requirement_id": field["requirement_id"], "requirement": field["description"],
            "importance": "medium", "rationale": "Tracing supports API troubleshooting.",
            "evidence_status": "supported" if field_evidence else "not_enough_evidence",
            "evidence": [field_evidence] if field_evidence else [],
        })
        if not field_evidence:
            confirmations.append({
                "requirement_id": field["requirement_id"], "prompt": "Have you used tracing?",
                "allowed_answers": ["already_has", "partial", "learning_needed"],
            })
    return SimpleNamespace(usage=None, output_parsed=GapAnalysisResult.model_validate({
        "career_summary_version": 2,
        "assessments": assessments,
        "user_confirmations_required": confirmations,
        "education": dict.fromkeys(("university", "degree", "major_or_field", "graduation_date")),
        "missing_constraints": ["target_completion_date", "weekly_study_hours"],
        "uncertainties": [],
    }))


class FieldSkillResearchTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.responses.create.return_value = search_response()

    def run_researched_gap(self, field_evidence=None):
        def parse(**kwargs):
            inputs = json.loads(kwargs["input"])
            if kwargs["text_format"] is FieldSkillReview:
                self.assertEqual(
                    [candidate["skill"] for candidate in inputs["candidates"]],
                    ["Distributed tracing", "Illustration"],
                )
                self.assertNotIn("resume", inputs)
                return SimpleNamespace(usage=None, output_parsed=FieldSkillReview.model_validate({
                    "verdicts": [
                        {"candidate_id": 1, "relevant": True, "source_supports_skill": True, "adds_to_postings": True},
                        {"candidate_id": 2, "relevant": False, "source_supports_skill": True, "adds_to_postings": True},
                    ],
                }))
            skills = inputs["reviewed_field_skills"]
            self.assertEqual([skill["description"] for skill in skills], ["Distributed tracing"])
            return gap_response(skills[0], field_evidence)

        self.client.responses.parse.side_effect = parse
        return analyze_gap(self.client, "offline-model", CAREER, RESUME)

    def test_only_cited_approved_skills_reach_gap_and_need_user_confirmation(self):
        result = self.run_researched_gap()
        search_input = json.loads(self.client.responses.create.call_args.kwargs["input"])
        self.assertEqual(set(search_input), {"roles", "responsibilities", "interests"})
        self.assertEqual(result.web_research_status, "reviewed")
        skill, = result.field_skills
        self.assertEqual(str(skill.sources[0].url), SOURCE_URL)
        self.assertEqual(result.user_confirmations_required[0].requirement_id, skill.requirement_id)

    def test_web_source_cannot_be_used_as_resume_evidence(self):
        evidence = {"document_id": SOURCE_URL, "excerpt_id": "text", "excerpt": None}
        with self.assertRaisesRegex(GapAnalysisValidationError, "unknown document ID"):
            self.run_researched_gap(field_evidence=evidence)

    def test_unavailable_search_or_invalid_review_preserves_posting_assessment(self):
        for failure in ("search", "review"):
            with self.subTest(failure=failure):
                self.client.reset_mock(side_effect=True)
                if failure == "search":
                    self.client.responses.create.side_effect = OpenAIError("search unavailable")
                    self.client.responses.parse.return_value = gap_response()
                else:
                    self.client.responses.parse.side_effect = [
                        SimpleNamespace(
                            usage=None, output_parsed=FieldSkillReview.model_validate({"verdicts": []}),
                        ),
                        gap_response(),
                    ]
                result = analyze_gap(self.client, "offline-model", CAREER, RESUME)
                gap_input = json.loads(self.client.responses.parse.call_args.kwargs["input"])
                self.assertEqual(gap_input["reviewed_field_skills"], [])
                self.assertEqual(result.web_research_status, "unavailable")
                self.assertEqual([a.requirement_id for a in result.assessments], ["api"])
