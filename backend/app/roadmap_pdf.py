"""Render saved roadmap data into a repeatable field-notebook PDF."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
import re

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable

from app.schemas import ConfirmedCareerSummary, GapAnalysisResult, PlanningConstraints, RoadmapDraft, SkillCorrection

PAPER = colors.HexColor("#F5F2E9")
INK = colors.HexColor("#252D32")
MUTED = colors.HexColor("#606963")
RUST = colors.HexColor("#A3442E")
GREEN = colors.HexColor("#46634C")
STONE = colors.HexColor("#D9D6CC")
# ReportLab ships these redistributable TrueType fonts. No host fonts required.
FONT_DIR = Path(reportlab.__file__).parent / "fonts"
for name, filename in (("Notebook", "Vera.ttf"), ("Notebook-Bold", "VeraBd.ttf")):
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / filename)))


def text(value):
    """Treat all model/user strings as text, never ReportLab markup."""
    value = re.sub(r"[\u2010-\u2015\u2212]", "-", str(value))
    return escape(value).replace("\n", "<br/>")


def render_roadmap_pdf(career: ConfirmedCareerSummary, gap: GapAnalysisResult,
                       corrections: list[SkillCorrection], constraints: PlanningConstraints,
                       roadmap: RoadmapDraft, version: int) -> bytes:
    styles = {
        "title": ParagraphStyle("Title", fontName="Times-Roman", fontSize=31, leading=35, textColor=INK, spaceAfter=15),
        "role": ParagraphStyle("Role", fontName="Notebook-Bold", fontSize=14, leading=20, textColor=INK, spaceAfter=14),
        "heading": ParagraphStyle("Heading", fontName="Times-Roman", fontSize=20, leading=25, textColor=RUST, spaceBefore=19, spaceAfter=10, keepWithNext=True),
        "week_meta": ParagraphStyle("WeekMeta", fontName="Notebook", fontSize=8.5, leading=13, textColor=MUTED, spaceAfter=9, keepWithNext=True),
        "week": ParagraphStyle("Week", fontName="Times-Roman", fontSize=19, leading=24, textColor=RUST, spaceBefore=22, spaceAfter=5, keepWithNext=True),
        "body": ParagraphStyle("Body", fontName="Notebook", fontSize=10, leading=15.5, textColor=INK, spaceAfter=9, splitLongWords=True, alignment=TA_LEFT),
        "meta": ParagraphStyle("Meta", fontName="Notebook", fontSize=8.5, leading=13, textColor=MUTED, spaceAfter=9),
        "task": ParagraphStyle("Task", fontName="Notebook-Bold", fontSize=10, leading=15, textColor=INK, spaceBefore=11, spaceAfter=6, keepWithNext=True),
        "label": ParagraphStyle("Label", fontName="Notebook-Bold", fontSize=8.5, leading=13, textColor=GREEN, spaceAfter=3, keepWithNext=True),
    }
    def para(value, style="body"):
        return Paragraph(text(value), styles[style])
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=letter, leftMargin=52, rightMargin=52,
                            topMargin=63, bottomMargin=55, title="AI Career Guide - Learning roadmap", author="AI Career Guide")
    story = [para("Your learning roadmap", "title"),
             para(" / ".join(career.summary.target_role_families), "role"),
             para(f"Draft {version} | Career version {roadmap.career_summary_version} | Skill review {roadmap.gap_analysis_version}", "meta"),
             para(f"Study period: {constraints.start_date:%b %d, %Y} - {constraints.target_completion_date:%b %d, %Y}\n"
                  f"Weekly capacity: {constraints.weekly_study_hours:g} hours | Planned effort: {roadmap.total_estimated_hours:g} hours\n"
                  f"Time zone: {constraints.time_zone}"),
             para("This is a learning draft, not a completion guarantee or a record of scheduled calendar events.", "meta"),
             HRFlowable(width="100%", thickness=0.6, color=STONE), para("01  Your direction", "heading")]
    for label, items in (("Interests", career.summary.interest_themes), ("Preferred responsibilities", career.summary.preferred_responsibilities)):
        if items:
            story.append(para(label, "label"))
            story.extend(para("- " + item) for item in items)
    story.append(para("02  Confirmed learning needs", "heading"))
    assessments = {a.requirement_id:a.requirement for a in gap.assessments}
    for correction in corrections:
        if correction.answer == "already_has":
            continue
        story.append(para(assessments.get(correction.requirement_id, correction.requirement_id), "task"))
        story.append(para("Your answer: " + ("I know part of this" if correction.answer == "partial" else "I need to learn this"), "meta"))
        if correction.remaining_learning_need:
            story.append(para(correction.remaining_learning_need))
    story.append(para("03  Weekly itinerary", "heading"))
    for week in roadmap.weeks:
        total = sum(task.estimated_hours for task in week.tasks)
        rule = HRFlowable(width="100%", thickness=0.6, color=STONE)
        rule.keepWithNext = True
        story.extend([para(f"Week {week.week_number:02d}   |   {week.start_date:%b %d} - {week.end_date:%b %d, %Y}", "week"),
                      para(f"{total:g} hours planned / {constraints.weekly_study_hours:g} hours available", "week_meta"),
                      rule])
        for index, task in enumerate(week.tasks, start=1):
            story.extend([para(f"Week {week.week_number:02d} / Task {index:02d}   /   {task.estimated_hours:g} hours", "task"), para(task.instructions),
                          para("What you will produce", "label"), para(task.measurable_deliverable)])
    if roadmap.assumptions:
        story.append(para("Planning assumptions", "heading"))
        story.extend(para("- " + item) for item in roadmap.assumptions)

    def decorate(canvas, document):
        canvas.saveState()
        width, height = letter
        canvas.setFillColor(PAPER)
        canvas.rect(0, 0, width, height, fill=1, stroke=0)
        canvas.setFillColor(INK)
        canvas.setFont("Notebook-Bold", 9)
        canvas.drawString(52, height - 31, "AI Career Guide")
        canvas.setFillColor(MUTED)
        canvas.setFont("Notebook", 8)
        canvas.drawRightString(width - 52, height - 31, "A career field notebook")
        canvas.setStrokeColor(STONE)
        canvas.line(52, height - 42, width - 52, height - 42)
        canvas.line(52, 40, width - 52, 40)
        canvas.drawString(52, 26, f"Learning roadmap | Draft {version}")
        canvas.drawRightString(width - 52, 26, f"Page {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return stream.getvalue()
