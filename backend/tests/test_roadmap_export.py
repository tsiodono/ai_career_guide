"""Offline PDF rendering and stale-export regression tests."""
from copy import deepcopy
from datetime import datetime, timezone
from io import BytesIO
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

# Never load the project's .env or use a real model client in these checks.
with patch("dotenv.load_dotenv"), patch.dict(os.environ, {"OPENAI_API_KEY":"offline-dummy", "OPENAI_MODEL":"offline-model"}):
    from app import main
from fastapi.testclient import TestClient
from pypdf import PdfReader
from app.schemas import ConfirmedCareerSummary, GapAnalysisResult, PlanningConstraints, RoadmapDraft, SkillCorrection
from app.roadmap_pdf import render_roadmap_pdf


def snapshot():
    return {
        "career_version":1,"gap_version":1,"roadmap_version":1,
        "confirmed_career_summary":{"version":1,"confirmed_at":"2026-11-28T12:00:00Z","summary":{
            "target_role_families":["Application developer"],"interest_themes":["Build useful Python tools"],
            "preferred_responsibilities":["Collaborate with users and deliver reliable applications"],
            "uncertain_or_excluded_directions":[],"recurring_job_requirements":[{"requirement_id":"git","description":"Collaborative Git workflows","importance":"required","prevalence":"recurring","source_document_ids":["job1"]}]}},
        "gap_analysis":{"career_summary_version":1,"assessments":[{"requirement_id":"git","requirement":"Collaborative Git workflows","importance":"high","evidence_status":"not_enough_evidence","rationale":"Resume does not describe Git workflows.","evidence":[]}],"user_confirmations_required":[{"requirement_id":"git","prompt":"What remains to learn?","allowed_answers":["already_has","partial","learning_needed"]}],"education":{"university":None,"degree":None,"major_or_field":None,"graduation_date":None},"missing_constraints":[],"uncertainties":[]},
        "gap_corrections":{"git":{"requirement_id":"git","answer":"partial","remaining_learning_need":"Practice pull requests, branches, and merge conflicts."}},
        "planning_constraints":{"start_date":"2027-01-06","target_completion_date":"2027-04-20","weekly_study_hours":5,"time_zone":"America/Denver"},
        "roadmap":{"status":"ready_for_review","career_summary_version":1,"gap_analysis_version":1,"feasibility":{"is_feasible":True,"reasons":[]},"decision_questions":[],"weeks":[
            {"week_number":1,"start_date":"2027-01-06","end_date":"2027-01-12","tasks":[{"task_id":"t1","gap_ids":["git"],"instructions":"Create a feature branch for a small Python change. Open a pull request and explain the implementation.","estimated_hours":2,"measurable_deliverable":"One reviewed pull request with a clear description.","evidence_references":[]},{"task_id":"t2","gap_ids":["git"],"instructions":"Create and resolve a merge conflict in a practice repository. Document the steps you used.","estimated_hours":2,"measurable_deliverable":"A resolved conflict and a short troubleshooting note.","evidence_references":[]}]},
            {"week_number":2,"start_date":"2027-01-13","end_date":"2027-01-19","tasks":[{"task_id":"t3","gap_ids":["git"],"instructions":"Collaborate on a second feature and respond to review feedback.","estimated_hours":3,"measurable_deliverable":"A merged contribution and a reflection on review feedback.","evidence_references":[]}]}],"course_suggestions":[],"total_estimated_hours":7,"assumptions":["The plan focuses on the Git skills you confirmed as partial."]}}


def render(data):
    return render_roadmap_pdf(ConfirmedCareerSummary.model_validate(data["confirmed_career_summary"]),GapAnalysisResult.model_validate(data["gap_analysis"]),[SkillCorrection.model_validate(x) for x in data["gap_corrections"].values()],PlanningConstraints.model_validate(data["planning_constraints"]),RoadmapDraft.model_validate(data["roadmap"]),data["roadmap_version"])


class ExportTests(unittest.TestCase):
    def setUp(self):
        main.sessions.clear()
        main.sessions["offline"] = snapshot()
        self.client = TestClient(main.app)

    def tearDown(self):
        main.sessions.clear()

    def download(self,version=1):
        return self.client.get(f"/sessions/current/roadmap/export/pdf?roadmap_version={version}",headers={"X-Session-ID":"offline"})

    def test_pdf_contains_saved_content_and_headers(self):
        response=self.download()
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers["content-type"],"application/pdf")
        self.assertIn("v1.pdf",response.headers["content-disposition"])
        self.assertEqual(response.headers["cache-control"],"no-store")
        text="\n".join(p.extract_text() for p in PdfReader(BytesIO(response.content)).pages)
        for expected in ("Application developer","Week 01","Week 02","7 hours","America/Denver","pull request","Draft 1","Page 1"):
            self.assertIn(expected,text)

    def test_stale_version_rejected(self):
        self.assertEqual(self.download(2).status_code,409)

    def test_incomplete_draft_rejected(self):
        main.sessions["offline"]["roadmap"]["status"]="needs_user_input"
        self.assertEqual(self.download().status_code,409)

    def test_missing_session_rejected(self):
        main.sessions.clear()
        self.assertEqual(self.download().status_code,404)

    def test_upstream_mutations_clear_export(self):
        for invalidator in (main.invalidate_career_analysis,main.invalidate_gap,main.invalidate_roadmap):
            main.sessions["offline"]=snapshot()
            invalidator(main.sessions["offline"])
            self.assertEqual(self.download().status_code,409)

    def test_correction_change_clears_export(self):
        response=self.client.put("/sessions/current/gap-analysis/corrections",headers={"X-Session-ID":"offline"},json={"gap_version":1,"corrections":[{"requirement_id":"git","answer":"learning_needed","remaining_learning_need":None}]})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.download().status_code,409)

    def test_changed_inputs_during_render_rejected(self):
        def change(*args):
            main.invalidate_gap(main.sessions["offline"])
            return b"%PDF-test"
        with patch.object(main,"render_roadmap_pdf",side_effect=change):
            self.assertEqual(self.download().status_code,409)

    def test_long_content_markup_and_accents(self):
        data=snapshot()
        task=data["roadmap"]["weeks"][0]["tasks"][0]
        task["instructions"]="Use <feature> & review café changes. " * 100
        task["measurable_deliverable"]="Final café deliverable."
        pdf=render(data)
        reader=PdfReader(BytesIO(pdf))
        text="\n".join(p.extract_text() for p in reader.pages)
        self.assertIn("<feature> & review café",text)
        self.assertIn("Final café deliverable.",text)
        self.assertGreater(len(reader.pages),1)


if __name__=="__main__":
    unittest.main()
