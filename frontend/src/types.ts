export interface Evidence {
  document_id: string;
  excerpt_id: string;
  excerpt: string | null;
}
export interface Requirement {
  requirement_id: string;
  description: string;
  importance: string;
  prevalence: string;
  source_document_ids: string[];
}
export interface Summary {
  target_role_families: string[];
  interest_themes: string[];
  preferred_responsibilities: string[];
  uncertain_or_excluded_directions: string[];
  recurring_job_requirements: Requirement[];
}
export interface UsageStage {
  stage: "career_analysis" | "gap_analysis" | "roadmap";
  model: string;
  calls: number;
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
  reasoning_tokens: number;
  cost_usd: number | null;
}
export interface UsageSummary {
  calls: number;
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
  reasoning_tokens: number;
  cost_usd: number | null;
  by_stage: UsageStage[];
}
export const emptyUsage: UsageSummary = {
  calls: 0,
  input_tokens: 0,
  cached_input_tokens: 0,
  output_tokens: 0,
  reasoning_tokens: 0,
  cost_usd: 0,
  by_stage: [],
};
export interface Question {
  id: string;
  question: string;
  why_it_matters: string;
  answer_choices: string[];
}
export interface Career {
  version: number;
  analysis: {
    status: "needs_clarification" | "ready_to_confirm";
    questions: Question[];
    summary: Summary | null;
    source_document_ids: string[];
    uncertainties: string[];
  } | null;
  confirmed_summary: {
    version: number;
    summary: Summary;
    confirmed_at: string;
  } | null;
  analysis_in_progress: boolean;
  usage?: UsageSummary;
}
export type Choice = "already_has" | "partial" | "learning_needed";
export interface Correction {
  requirement_id: string;
  answer: Choice;
  remaining_learning_need: string | null;
}
export interface Assessment {
  requirement_id: string;
  requirement: string;
  importance: string;
  evidence_status: "supported" | "transferable" | "not_enough_evidence";
  rationale: string;
  evidence: Evidence[];
}
export interface Gap {
  version: number;
  analysis: {
    career_summary_version: number;
    assessments: Assessment[];
    user_confirmations_required: {
      requirement_id: string;
      prompt: string;
      allowed_answers: Choice[];
    }[];
    education: Record<string, { value: string; evidence: Evidence } | null>;
    missing_constraints: string[];
    uncertainties: string[];
  } | null;
  corrections: Correction[];
  analysis_in_progress: boolean;
  usage?: UsageSummary;
}
export interface Constraints {
  start_date: string;
  target_completion_date: string;
  weekly_study_hours: number;
  time_zone: string;
}
export interface Roadmap {
  version: number;
  constraints: Constraints | null;
  roadmap: {
    status: "ready_for_review" | "needs_user_input" | "needs_user_decision";
    career_summary_version: number;
    gap_analysis_version: number;
    feasibility: { is_feasible: boolean; reasons: string[] };
    decision_questions: {
      id: string;
      question: string;
      why_it_matters: string;
      choices: string[];
    }[];
    weeks: {
      week_number: number;
      start_date: string;
      end_date: string;
      tasks: {
        task_id: string;
        gap_ids: string[];
        instructions: string;
        estimated_hours: number;
        measurable_deliverable: string;
        evidence_references: Evidence[];
      }[];
    }[];
    course_suggestions: { title: string; rationale: string }[];
    total_estimated_hours: number;
    assumptions: string[];
  } | null;
  analysis_in_progress: boolean;
  usage?: UsageSummary;
}
