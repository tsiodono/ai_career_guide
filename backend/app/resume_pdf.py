"""Extract resume text from an uploaded PDF."""

from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 25
MAX_RESUME_CHARACTERS = 50_000


class ResumePDFError(ValueError):
    """An uploaded resume cannot be processed."""


def extract_resume_text(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise ResumePDFError("Upload a valid PDF file.")
    if len(data) > MAX_PDF_BYTES:
        raise ResumePDFError("PDF exceeds the 5 MB limit.")
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ResumePDFError("Password-protected PDFs are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ResumePDFError("PDF exceeds the 25-page limit.")
        parts = []
        total = 0
        for page in reader.pages:
            text = (page.extract_text() or "").strip()
            total += len(text) + 1
            if total > MAX_RESUME_CHARACTERS:
                raise ResumePDFError("Extracted resume text exceeds 50,000 characters.")
            parts.append(text)
    except ResumePDFError:
        raise
    except (PdfReadError, ValueError, TypeError, OSError, IndexError, KeyError, RecursionError) as exc:
        raise ResumePDFError("Could not read the PDF. Upload a valid, unprotected PDF.") from exc
    text = "\n".join(parts).strip()
    if not text:
        raise ResumePDFError("No text could be extracted. Scanned PDFs require OCR; upload a text-based PDF or paste the resume text.")
    return text
