"""Offline regression checks for PDF evidence matching; no API/model calls."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agents.gap_analyst import (
    GapAnalysisValidationError, match_resume_excerpt, validate_resume_reference,
)
from app.schemas import EvidenceReference


class ResumeEvidenceTests(unittest.TestCase):
    def test_exact_quote(self):
        self.assertEqual(match_resume_excerpt("Built Python APIs", "Experience: Built Python APIs."), "Built Python APIs")

    def test_pdf_whitespace_returns_original_source(self):
        text = "Experience: Built\nPython  APIs\tfor clients."
        self.assertEqual(match_resume_excerpt("Built Python APIs for clients", text), "Built\nPython  APIs\tfor clients")

    def test_ligatures_and_nonbreaking_spaces(self):
        self.assertEqual(match_resume_excerpt("office workflows", "oﬃce\u00a0workflows"), "oﬃce\u00a0workflows")

    def test_paraphrase_rejected(self):
        with self.assertRaises(GapAnalysisValidationError):
            match_resume_excerpt("Led a team", "Helped a team")

    def test_combined_noncontiguous_passages_rejected(self):
        with self.assertRaises(GapAnalysisValidationError):
            match_resume_excerpt("Built APIs and deployed services", "Built APIs. Reviewed code and deployed services.")

    def test_wrong_ids_rejected_even_with_matching_text(self):
        resume = {"document_id": "resume", "excerpt_id": "resume-text", "text": "Built APIs"}
        for doc, excerpt in [("invented", "resume-text"), ("resume", "invented")]:
            with self.subTest(doc=doc, excerpt=excerpt), self.assertRaises(GapAnalysisValidationError):
                validate_resume_reference(EvidenceReference(document_id=doc, excerpt_id=excerpt, excerpt="Built APIs"), resume)

    def test_null_quote_with_valid_ids(self):
        validate_resume_reference(EvidenceReference(document_id="r", excerpt_id="e", excerpt=None), {"document_id":"r", "excerpt_id":"e", "text":"Text"})

    def test_blank_quote_rejected(self):
        with self.assertRaises(GapAnalysisValidationError):
            match_resume_excerpt(" \n", "Experience")

    def test_reference_quote_restored_to_source_span(self):
        ref=EvidenceReference(document_id="r", excerpt_id="e", excerpt="Python APIs")
        validate_resume_reference(ref, {"document_id":"r", "excerpt_id":"e", "text":"Python\nAPIs"})
        self.assertEqual(ref.excerpt, "Python\nAPIs")


if __name__ == "__main__":
    unittest.main()
