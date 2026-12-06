"""Pydantic contracts for the AI Career Guide demo.

The five ``*Result`` / ``RoadmapDraft`` / ``ScheduleProposal`` models describe
LLM outputs. The other models describe user input or application-owned state.
Keep confirmation, versioning, and external actions under Python control.

Target: Pydantic v2.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


class SchemaModel(BaseModel):
    """Shared settings: reject unexpected fields instead of silently dropping them."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------------------
# Shared evidence types
# ---------------------------------------------------------------------------


class EvidenceReference(SchemaModel):
    """Points to an excerpt prepared by document ingestion; never trust an LLM quote alone."""

    document_id: str
    excerpt_id: str
    excerpt: str | None


class CareerRequirement(SchemaModel):
    requirement_id: str
    description: str
    importance: Literal["required", "preferred", "unspecified"]
    prevalence: Literal["recurring", "single_posting", "unclear"]
    source_document_ids: list[str]


# ---------------------------------------------------------------------------
# Career Analyst output
# ---------------------------------------------------------------------------


class CareerQuestion(SchemaModel):
    id: str
    question: str
    why_it_matters: str
    answer_choices: list[str]


class CareerInterestsSummary(SchemaModel):
    interest_narrative: str = ""
    target_role_families: list[str]
    interest_themes: list[str]
    preferred_responsibilities: list[str]
    uncertain_or_excluded_directions: list[str]
    recurring_job_requirements: list[CareerRequirement]


class CareerAnalysisResult(SchemaModel):
    """Draft produced from job postings and user answers; confirmation is app-owned."""

    status: Literal["needs_clarification", "ready_to_confirm"]
    questions: list[CareerQuestion]
    summary: CareerInterestsSummary | None
    source_document_ids: list[str]
    uncertainties: list[str]

    @model_validator(mode="after")
    def status_matches_content(self) -> CareerAnalysisResult:
        if self.status == "needs_clarification":
            if self.summary is not None:
                raise ValueError("summary must be null while clarification is required")
            if not 1 <= len(self.questions) <= 3:
                raise ValueError("needs_clarification requires one to three questions")
        elif self.summary is None:
            raise ValueError("ready_to_confirm requires a summary")
        elif self.questions:
            raise ValueError("ready_to_confirm should not contain unanswered questions")
        return self


# ---------------------------------------------------------------------------
# Gap Analyst output and user corrections
# ---------------------------------------------------------------------------


EvidenceStatus = Literal["supported", "transferable", "not_enough_evidence"]
SkillSelfAssessment = Literal["already_has", "partial", "learning_needed"]


class SkillAssessment(SchemaModel):
    requirement_id: str
    requirement: str
    importance: Literal["high", "medium", "low"]
    evidence_status: EvidenceStatus
    rationale: str
    evidence: list[EvidenceReference]


class SkillConfirmationPrompt(SchemaModel):
    requirement_id: str
    prompt: str
    allowed_answers: list[SkillSelfAssessment]


class EducationFact(SchemaModel):
    value: str
    evidence: EvidenceReference


class EducationExtraction(SchemaModel):
    university: EducationFact | None
    degree: EducationFact | None
    major_or_field: EducationFact | None
    graduation_date: EducationFact | None


class GapAnalysisResult(SchemaModel):
    career_summary_version: int
    assessments: list[SkillAssessment]
    user_confirmations_required: list[SkillConfirmationPrompt]
    education: EducationExtraction
    missing_constraints: list[Literal["target_completion_date", "weekly_study_hours"]]
    uncertainties: list[str]

    @model_validator(mode="after")
    def confirmations_match_unverified_assessments(self) -> GapAnalysisResult:
        unverified = {
            item.requirement_id
            for item in self.assessments
            if item.evidence_status == "not_enough_evidence"
        }
        confirmation_ids = [item.requirement_id for item in self.user_confirmations_required]
        if len(confirmation_ids) != len(set(confirmation_ids)):
            raise ValueError("each requirement can have only one confirmation prompt")
        if len(confirmation_ids) > 5:
            raise ValueError("at most five skill confirmation prompts are allowed")
        if not set(confirmation_ids).issubset(unverified):
            raise ValueError(
                "confirmation prompts must refer to not_enough_evidence assessments"
            )
        assessments_by_id = {item.requirement_id: item for item in self.assessments}
        if any(
            assessments_by_id[item.requirement_id].importance == "low"
            for item in self.user_confirmations_required
        ):
            raise ValueError("confirmation prompts must focus on high- or medium-priority requirements")
        expected = {"already_has", "partial", "learning_needed"}
        for item in self.user_confirmations_required:
            if set(item.allowed_answers) != expected:
                raise ValueError("each confirmation must offer all three skill choices")
        return self


class WebSkillSource(SchemaModel):
    title: str
    url: HttpUrl


class ReviewedFieldSkill(SchemaModel):
    requirement_id: str
    description: str
    sources: list[WebSkillSource]


WebResearchStatus = Literal["reviewed", "no_relevant_findings", "unavailable"]


class GapAnalysisWithResearch(GapAnalysisResult):
    """Gap Analyst output with web research metadata supplied by the backend."""

    field_skills: list[ReviewedFieldSkill] = Field(default_factory=list)
    web_research_status: WebResearchStatus | None = None


class SkillCorrection(SchemaModel):
    """User-owned answer kept separately from the Gap Analyst's evidence judgment."""

    requirement_id: str
    answer: SkillSelfAssessment
    remaining_learning_need: str | None

    @model_validator(mode="after")
    def partial_needs_scope(self) -> SkillCorrection:
        if self.answer == "partial" and not self.remaining_learning_need:
            raise ValueError("partial answers need a description of the remaining learning need")
        if self.answer != "partial" and self.remaining_learning_need is not None:
            raise ValueError("remaining_learning_need is only used for partial answers")
        return self


class PlanningConstraints(SchemaModel):
    """Values explicitly supplied or confirmed by the user."""

    start_date: date
    target_completion_date: date
    weekly_study_hours: float
    time_zone: str

    @model_validator(mode="after")
    def validate_constraints(self) -> PlanningConstraints:
        if self.target_completion_date < self.start_date:
            raise ValueError("target_completion_date must be on or after start_date")
        if not 0 < self.weekly_study_hours <= 168:
            raise ValueError("weekly_study_hours must be greater than 0 and at most 168")
        _validate_time_zone(self.time_zone)
        return self


# ---------------------------------------------------------------------------
# Planner output
# ---------------------------------------------------------------------------


class PlannerDecisionQuestion(SchemaModel):
    id: str
    question: str
    why_it_matters: str
    choices: list[str]


class FeasibilityAssessment(SchemaModel):
    is_feasible: bool
    reasons: list[str]


class RoadmapTask(SchemaModel):
    task_id: str
    gap_ids: list[str]
    instructions: str
    estimated_hours: float
    measurable_deliverable: str
    evidence_references: list[EvidenceReference]

    @field_validator("estimated_hours")
    @classmethod
    def positive_hours(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("estimated_hours must be greater than zero")
        return value


class RoadmapWeek(SchemaModel):
    week_number: int
    start_date: date
    end_date: date
    tasks: list[RoadmapTask]

    @model_validator(mode="after")
    def valid_week(self) -> RoadmapWeek:
        if self.week_number < 1:
            raise ValueError("week_number must be at least 1")
        if self.end_date < self.start_date:
            raise ValueError("week end_date must be on or after start_date")
        return self


class CourseSuggestion(SchemaModel):
    """Optional university-program suggestion backed by an approved lookup result."""

    institution: str
    course_code: str | None
    title: str
    gap_ids: list[str]
    rationale: str
    evidence: list[EvidenceReference]

    @model_validator(mode="after")
    def needs_source_evidence(self) -> CourseSuggestion:
        if not self.evidence:
            raise ValueError("course suggestions require retrieved program evidence")
        return self


class RoadmapDraft(SchemaModel):
    status: Literal["ready_for_review", "needs_user_input", "needs_user_decision"]
    career_summary_version: int
    gap_analysis_version: int
    feasibility: FeasibilityAssessment
    decision_questions: list[PlannerDecisionQuestion]
    weeks: list[RoadmapWeek]
    course_suggestions: list[CourseSuggestion]
    total_estimated_hours: float
    assumptions: list[str]

    @model_validator(mode="after")
    def validate_roadmap_totals(self) -> RoadmapDraft:
        task_ids = [task.task_id for week in self.weeks for task in week.tasks]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("task_id values must be unique within a roadmap")
        if any(
            next_week.start_date <= prior_week.end_date
            for prior_week, next_week in zip(self.weeks, self.weeks[1:])
        ):
            raise ValueError("roadmap weeks must be ordered and must not overlap")
        calculated_hours = sum(
            task.estimated_hours for week in self.weeks for task in week.tasks
        )
        if abs(calculated_hours - self.total_estimated_hours) > 0.01:
            raise ValueError("total_estimated_hours must equal the sum of task hours")
        if self.total_estimated_hours < 0:
            raise ValueError("total_estimated_hours cannot be negative")
        if self.status == "ready_for_review":
            if not self.feasibility.is_feasible:
                raise ValueError("ready_for_review requires a feasible roadmap")
            if not self.weeks:
                raise ValueError("ready_for_review requires at least one roadmap week")
        if self.status == "needs_user_decision" and not self.decision_questions:
            raise ValueError("needs_user_decision requires at least one decision question")
        if self.status == "needs_user_input" and not self.decision_questions:
            raise ValueError("needs_user_input requires at least one question for the user")
        if self.status == "ready_for_review" and self.decision_questions:
            raise ValueError("ready_for_review cannot contain unanswered decision questions")
        if self.status == "needs_user_decision" and self.feasibility.is_feasible:
            raise ValueError("needs_user_decision is for an infeasible or scope-limited plan")
        return self


# ---------------------------------------------------------------------------
# Reviewer output
# ---------------------------------------------------------------------------


class ReviewCheck(SchemaModel):
    rubric_item: Literal[
        "career_alignment",
        "evidence",
        "user_corrections",
        "coverage",
        "feasibility",
        "university_suggestions",
    ]
    result: Literal["passed", "issue", "not_assessed"]
    explanation: str
    related_task_ids: list[str]
    evidence: list[EvidenceReference]


class ReviewIssue(SchemaModel):
    severity: Literal["blocking", "minor"]
    affected_task_ids: list[str]
    evidence: list[EvidenceReference]
    reason: str
    actionable_correction: str


class ReviewResult(SchemaModel):
    decision: Literal["approved", "needs_revision", "needs_user_input"]
    career_summary_version: int
    gap_analysis_version: int
    roadmap_version: int
    checks: list[ReviewCheck]
    issues: list[ReviewIssue]
    summary: str

    @model_validator(mode="after")
    def decision_matches_issues(self) -> ReviewResult:
        required_checks = {
            "career_alignment",
            "evidence",
            "user_corrections",
            "coverage",
            "feasibility",
            "university_suggestions",
        }
        checked = {check.rubric_item for check in self.checks}
        if checked != required_checks:
            raise ValueError("review must report a check for every rubric item")
        blocking_issues = any(issue.severity == "blocking" for issue in self.issues)
        if self.decision == "approved" and blocking_issues:
            raise ValueError("approved review cannot contain blocking issues")
        if self.decision == "needs_revision" and not blocking_issues:
            raise ValueError("needs_revision requires at least one blocking issue")
        return self


# ---------------------------------------------------------------------------
# Scheduler input and proposal output
# ---------------------------------------------------------------------------


class AvailabilityWindow(SchemaModel):
    day_of_week: Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def end_after_start(self) -> AvailabilityWindow:
        if self.end_time <= self.start_time:
            raise ValueError("availability end_time must be after start_time")
        return self


class SchedulerInput(SchemaModel):
    """Availability entered by the user; this demo does not read Calendar availability."""

    roadmap_version: int
    schedule_start_date: date
    selected_roadmap_weeks: int
    time_zone: str
    availability: list[AvailabilityWindow]
    preferred_session_minutes: int

    @model_validator(mode="after")
    def validate_scheduler_input(self) -> SchedulerInput:
        if self.selected_roadmap_weeks < 1:
            raise ValueError("selected_roadmap_weeks must be at least one")
        if not 15 <= self.preferred_session_minutes <= 480:
            raise ValueError("preferred_session_minutes must be between 15 and 480")
        if not self.availability:
            raise ValueError("at least one availability window is required")
        _validate_time_zone(self.time_zone)
        return self


class ProposedCalendarEvent(SchemaModel):
    task_ids: list[str] = Field(min_length=1, max_length=1)
    title: str = Field(min_length=1, max_length=120)
    details: str = Field(max_length=1000)
    start_at: datetime
    end_at: datetime
    time_zone: str

    @model_validator(mode="after")
    def validate_event_time(self) -> ProposedCalendarEvent:
        zone = _validate_time_zone(self.time_zone)
        if self.start_at.tzinfo is None or self.end_at.tzinfo is None:
            raise ValueError("event datetimes must include a UTC offset")
        if self.end_at <= self.start_at:
            raise ValueError("event end_at must be after start_at")
        for value in (self.start_at, self.end_at):
            expected_offset = value.astimezone(zone).utcoffset()
            if value.utcoffset() != expected_offset:
                raise ValueError("event datetime offset does not match time_zone")
        if not self.task_ids:
            raise ValueError("each event must refer to at least one roadmap task")
        return self


class FrequencySummary(SchemaModel):
    sessions_per_week: float
    description: str


class UncoveredWork(SchemaModel):
    task_ids: list[str]
    remaining_hours: float
    reason: str


class ScheduleProposal(SchemaModel):
    """Proposed calendar payload; backend supplies and verifies proposal_version."""

    status: Literal["ready_for_confirmation", "needs_user_input"]
    roadmap_version: int
    proposal_version: int
    time_zone: str
    events: list[ProposedCalendarEvent]
    frequency_summary: FrequencySummary
    total_hours: float
    uncovered_work: list[UncoveredWork]
    calendar_conflicts_checked: bool
    missing_information: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_proposal(self) -> ScheduleProposal:
        _validate_time_zone(self.time_zone)
        if self.calendar_conflicts_checked:
            raise ValueError("this demo does not check existing Calendar conflicts")
        if any(event.time_zone != self.time_zone for event in self.events):
            raise ValueError("all events must use the proposal time zone")
        event_hours = sum(
            (event.end_at - event.start_at).total_seconds() / 3600
            for event in self.events
        )
        if abs(event_hours - self.total_hours) > 0.01:
            raise ValueError("total_hours must equal the sum of proposed event durations")
        if self.total_hours < 0:
            raise ValueError("total_hours cannot be negative")
        if self.status == "ready_for_confirmation" and not self.events:
            raise ValueError("ready_for_confirmation requires at least one event")
        if self.status == "needs_user_input" and (self.events or not self.missing_information):
            raise ValueError("needs_user_input requires missing information and no events")
        return self


# ---------------------------------------------------------------------------
# Application-owned confirmation and execution records
# ---------------------------------------------------------------------------


class ConfirmedCareerSummary(SchemaModel):
    """Create this only after the user confirms the draft in the UI."""

    version: int
    summary: CareerInterestsSummary
    confirmed_at: datetime

class JobPostingInput(SchemaModel):
    text: str = Field(min_length=1)


class CareerAnswer(SchemaModel):
    question_id: str = Field(min_length=1)
    answer: str = Field(min_length=1)


class CareerAnswersInput(SchemaModel):
    """Use version 0 for the first analysis, then the version returned by the API."""

    version: int = Field(default=0, ge=0)
    answers: list[CareerAnswer] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_question_ids(self) -> CareerAnswersInput:
        ids = [answer.question_id for answer in self.answers]
        if len(ids) != len(set(ids)):
            raise ValueError("submit only one answer per question")
        return self


class CareerConfirmationInput(SchemaModel):
    version: int = Field(ge=1)


UsageStageName = Literal["career_analysis", "gap_analysis", "roadmap", "scheduler"]


class UsageStage(SchemaModel):
    stage: UsageStageName
    model: str
    calls: int
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: float | None


class UsageSummary(SchemaModel):
    calls: int
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: float | None
    by_stage: list[UsageStage]


class CareerAnalysisState(SchemaModel):
    """API state surrounding model output; versions and confirmation are server-owned."""

    version: int
    analysis: CareerAnalysisResult | None
    confirmed_summary: ConfirmedCareerSummary | None
    analysis_in_progress: bool
    usage: UsageSummary


class ScheduleApprovalRequest(SchemaModel):
    """The user approves or rejects one exact proposal version."""

    proposal_id: str
    proposal_version: int
    decision: Literal["approve", "reject"]


class ScheduleExecutionResult(SchemaModel):
    event_index: int
    task_ids: list[str]
    status: Literal["created", "failed", "unknown"]
    event_id: str | None = None
    event_url: str | None = None
    message: str | None = None


class ScheduleProposalRecord(SchemaModel):
    """Session-owned wrapper; never ask the model to set approval_status."""

    proposal_id: str
    proposal: ScheduleProposal
    approval_status: Literal["pending", "approved", "rejected"]
    approved_at: datetime | None
    execution_status: Literal["not_started", "running", "complete", "partial", "unknown"]
    execution_results: list[ScheduleExecutionResult]


class ScheduleState(SchemaModel):
    proposal: ScheduleProposalRecord | None
    proposal_in_progress: bool
    usage: UsageSummary


class CommitApprovedScheduleArgs(SchemaModel):
    """Only pass a proposal ID to the guarded backend wrapper."""

    proposal_id: str


def _validate_time_zone(value: str) -> ZoneInfo:
    try:
        return ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"unknown IANA time zone: {value}") from exc


class ResumeInput(SchemaModel):
    text: str = Field(min_length=1, max_length=50000)


class GapRunInput(SchemaModel):
    career_version: int


class GapCorrectionsInput(SchemaModel):
    gap_version: int
    corrections: list[SkillCorrection]


class GapState(SchemaModel):
    version: int
    analysis: GapAnalysisWithResearch | None
    corrections: list[SkillCorrection]
    analysis_in_progress: bool
    usage: UsageSummary

class RoadmapRunInput(SchemaModel):
    gap_version: int


class RoadmapState(SchemaModel):
    version: int
    constraints: PlanningConstraints | None
    roadmap: RoadmapDraft | None
    analysis_in_progress: bool
    usage: UsageSummary
