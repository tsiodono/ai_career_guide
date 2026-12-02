import { emptyUsage, type Career, type Gap, type Roadmap } from "./types";
export const careerFixture: Career = {
  version: 1,
  analysis: {
    status: "needs_clarification",
    questions: [
      {
        id: "q1",
        question: "Which part of building software would you like to focus on?",
        why_it_matters:
          "Your postings span development and deployment. This helps choose a direction.",
        answer_choices: [
          "Building applications",
          "Deploying reliable services",
        ],
      },
    ],
    summary: null,
    source_document_ids: [],
    uncertainties: [],
  },
  confirmed_summary: null,
  analysis_in_progress: false,
  usage: emptyUsage,
};
export const gapFixture: Gap = {
  version: 1,
  analysis: {
    career_summary_version: 1,
    assessments: [
      {
        requirement_id: "git",
        requirement: "Collaborate using Git branches and pull requests",
        importance: "high",
        evidence_status: "not_enough_evidence",
        rationale:
          "The résumé describes Python projects, but does not mention version-control workflows.",
        evidence: [],
      },
      {
        requirement_id: "python",
        requirement: "Build and maintain Python applications",
        importance: "high",
        evidence_status: "supported",
        rationale:
          "A project describes building a Python API and integrating external services.",
        evidence: [
          {
            document_id: "resume",
            excerpt_id: "resume-text",
            excerpt: "Built a Python API integrating external services.",
          },
        ],
      },
    ],
    user_confirmations_required: [
      {
        requirement_id: "git",
        prompt: "How familiar are you with collaborative Git workflows?",
        allowed_answers: ["already_has", "partial", "learning_needed"],
      },
    ],
    education: {
      degree: {
        value: "Bachelor of Science",
        evidence: {
          document_id: "resume",
          excerpt_id: "resume-text",
          excerpt: null,
        },
      },
    },
    missing_constraints: [],
    uncertainties: [],
  },
  corrections: [
    {
      requirement_id: "git",
      answer: "partial",
      remaining_learning_need:
        "Practice pull requests and resolving merge conflicts.",
    },
  ],
  analysis_in_progress: false,
  usage: emptyUsage,
};
export const roadmapFixture: Roadmap = {
  version: 1,
  constraints: {
    start_date: "2027-01-06",
    target_completion_date: "2027-04-20",
    weekly_study_hours: 5,
    time_zone: "America/Denver",
  },
  roadmap: {
    status: "ready_for_review",
    career_summary_version: 1,
    gap_analysis_version: 1,
    feasibility: { is_feasible: true, reasons: [] },
    decision_questions: [],
    weeks: [
      {
        week_number: 1,
        start_date: "2027-01-06",
        end_date: "2027-01-12",
        tasks: [
          {
            task_id: "t1",
            gap_ids: ["git"],
            instructions:
              "Create a feature branch for a small Python change. Open a pull request and explain your implementation choices.",
            estimated_hours: 2,
            measurable_deliverable:
              "One reviewed pull request with a clear description and a passing check.",
            evidence_references: [],
          },
          {
            task_id: "t2",
            gap_ids: ["git"],
            instructions:
              "Create and resolve a merge conflict in a practice repository. Document the steps you used.",
            estimated_hours: 2,
            measurable_deliverable:
              "A resolved conflict and a short troubleshooting note.",
            evidence_references: [],
          },
        ],
      },
      {
        week_number: 2,
        start_date: "2027-01-13",
        end_date: "2027-01-19",
        tasks: [
          {
            task_id: "t3",
            gap_ids: ["git"],
            instructions:
              "Collaborate on a second feature and respond to review feedback.",
            estimated_hours: 3,
            measurable_deliverable:
              "A merged contribution and a reflection on review feedback.",
            evidence_references: [],
          },
        ],
      },
    ],
    course_suggestions: [],
    total_estimated_hours: 7,
    assumptions: [
      "The plan focuses on the Git skills you confirmed as partial.",
    ],
  },
  analysis_in_progress: false,
  usage: emptyUsage,
};
export const infeasibleFixture: Roadmap = {
  ...roadmapFixture,
  roadmap: {
    ...roadmapFixture.roadmap!,
    status: "needs_user_decision",
    weeks: [],
    total_estimated_hours: 0,
    feasibility: {
      is_feasible: false,
      reasons: [
        "The confirmed learning needs exceed the hours available before your target date.",
      ],
    },
    decision_questions: [
      {
        id: "capacity",
        question: "Can you extend the target date or increase weekly hours?",
        why_it_matters: "More practice time is needed for the confirmed scope.",
        choices: ["Extend the target date", "Increase weekly hours"],
      },
    ],
  },
};
