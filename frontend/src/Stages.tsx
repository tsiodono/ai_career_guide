import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import type {
  Career,
  Gap,
  Roadmap,
  Constraints,
  Correction,
  Choice,
  Question,
  Evidence,
  ScheduleRecord,
  SchedulerInput,
} from "./types";
import type { Run } from "./App";
import {
  postingError,
  normalize,
  correctionsReady,
  hasLearning,
} from "./logic";
const labels: Record<Choice, string> = {
  already_has: "I already know this",
  partial: "I know part of this",
  learning_needed: "I need to learn this",
};
const date = (value: string) =>
  new Date(value + "T12:00:00").toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
function Heading({
  number,
  title,
  children,
}: {
  number: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="section-heading">
      <span className="section-number">{number}</span>
      <div>
        <h1>{title}</h1>
        <p className="intro">{children}</p>
      </div>
    </div>
  );
}
function Note({ title, children }: { title: string; children: ReactNode }) {
  return (
    <aside className="margin-note">
      <h3>{title}</h3>
      {children}
    </aside>
  );
}
function EvidenceList({ evidence }: { evidence: Evidence[] }) {
  return evidence.length ? (
    <div className="excerpts">
      {evidence.map((e, i) => (
        <div key={i}>
          {e.excerpt ? (
            <blockquote>“{e.excerpt}”</blockquote>
          ) : (
            <p>Source reference supplied; no quoted excerpt available.</p>
          )}
          <small>Résumé evidence / {e.excerpt_id}</small>
        </div>
      ))}
    </div>
  ) : (
    <p className="muted">
      No source excerpt was supplied for this requirement.
    </p>
  );
}
export function Direction({
  career,
  postings,
  count,
  run,
  onAdd,
  onAnalyze,
  onConfirm,
  onContinue,
}: {
  career: Career;
  postings: string[];
  count: number | null;
  run: Run;
  onAdd: (s: string) => Promise<void>;
  onAnalyze: (
    answers: { question_id: string; answer: string }[],
  ) => Promise<void>;
  onConfirm: () => Promise<void>;
  onContinue: () => void;
}) {
  const [text, setText] = useState(""),
    [answers, setAnswers] = useState<Record<string, string>>({}),
    [history, setHistory] = useState<Question[]>([]),
    [editing, setEditing] = useState(false);
  useEffect(() => {
    if (career.analysis?.questions.length)
      setHistory((old) => {
        const next = [...old];
        career.analysis!.questions.forEach((q) => {
          if (!next.some((x) => x.id === q.id)) next.push(q);
        });
        return next;
      });
  }, [career.analysis]);
  const questions = career.analysis?.questions.length
    ? career.analysis.questions
    : editing
      ? history
      : [];
  const summary = career.analysis?.summary || career.confirmed_summary?.summary;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run("Saving your posting…", async () => {
      await onAdd(text);
      setText("");
      setHistory([]);
      setAnswers({});
      setEditing(false);
    });
  };
  return (
    <>
      <Heading number="01" title="Start with the roles that interest you.">
        Collect a few job postings. We’ll use them to clarify the work you want
        to do.
      </Heading>
      <div className="work-columns">
        <div>
          <form onSubmit={submit} className="posting-form">
            <div className="label-line">
              <label htmlFor="posting">Job description</label>
              <span>
                {count === null
                  ? "Saved count unavailable"
                  : `${count} of 5 postings`}
              </span>
            </div>
            <textarea
              id="posting"
              rows={8}
              value={text}
              maxLength={50000}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste the full job description here: responsibilities, requirements, and anything that caught your attention."
              aria-describedby="posting-help"
            />
            <div className="form-foot">
              <small id="posting-help">
                Up to 5 postings / 50,000 characters combined
                <br />
                {normalize(text).length.toLocaleString()} characters in this
                draft
              </small>
              <button
                type="submit"
                className="secondary"
                disabled={!text.trim() || count === 5}
              >
                Add posting <span aria-hidden="true">+</span>
              </button>
            </div>
            {postingError(text, postings, count) && text.trim() && (
              <p className="validation">
                {postingError(text, postings, count)}
              </p>
            )}
          </form>
          <section
            className="posting-collection"
            aria-label="Saved job postings"
          >
            <div className="section-label">
              <h2>Your collection</h2>
              <span>
                {count === null ? "Reconnected session" : `${count} saved`}
              </span>
            </div>
            {!postings.length ? (
              <p className="empty-line">
                {count === null
                  ? "Previously submitted postings are still on the server, but their text and count cannot be retrieved."
                  : "Your first posting will appear here. Add roles you would actually consider."}
              </p>
            ) : (
              postings.map((p, i) => (
                <details className="posting-entry" key={i}>
                  <summary>
                    <span className="entry-number">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <span className="preview">
                      {p.split("\n").find(Boolean)?.slice(0, 110)}
                    </span>
                    <span className="expand-label">Read</span>
                  </summary>
                  <div className="posting-text">{p}</div>
                </details>
              ))
            )}
          </section>
          {!career.analysis && !career.confirmed_summary && (
            <button
              disabled={count === 0 || career.analysis_in_progress}
              onClick={() =>
                void run(
                  "Comparing the requirements across your postings…",
                  () => onAnalyze([]),
                )
              }
            >
              Find my direction
            </button>
          )}
          {questions.length > 0 && (
            <form
              className="interview"
              onSubmit={(e) => {
                e.preventDefault();
                void run("Considering your answers…", () =>
                  onAnalyze(
                    questions.map((q) => ({
                      question_id: q.id,
                      answer: answers[q.id],
                    })),
                  ),
                );
              }}
            >
              <h2>A little more direction</h2>
              {questions.map((q, i) => (
                <fieldset className="question" key={q.id}>
                  <legend>
                    {i + 1}. {q.question}
                  </legend>
                  <p className="muted">{q.why_it_matters}</p>
                  <div className="choices">
                    {q.answer_choices.map((choice) => (
                      <button
                        type="button"
                        className={
                          "choice " +
                          (answers[q.id] === choice ? "selected" : "")
                        }
                        key={choice}
                        aria-pressed={answers[q.id] === choice}
                        onClick={() =>
                          setAnswers((a) => ({ ...a, [q.id]: choice }))
                        }
                      >
                        {choice}
                      </button>
                    ))}
                  </div>
                  <label htmlFor={q.id}>Your answer</label>
                  <textarea
                    id={q.id}
                    rows={2}
                    required
                    value={answers[q.id] || ""}
                    onChange={(e) =>
                      setAnswers((a) => ({ ...a, [q.id]: e.target.value }))
                    }
                  />
                </fieldset>
              ))}
              <button>Update my direction</button>
            </form>
          )}
          {summary && (
            <section className="brief">
              <div className="section-label">
                <h2>Your career brief</h2>
                <span>
                  {career.confirmed_summary
                    ? "Confirmed direction"
                    : "For your review"}
                </span>
              </div>
              <h3 className="role-heading">
                {summary.target_role_families.join(" / ")}
              </h3>
              <h3>What draws you in</h3>
              {summary.interest_narrative && <p>{summary.interest_narrative}</p>}
              <p>{summary.interest_narrative}</p>
              <ul>
                {summary.interest_themes.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
              <h3>The work you want to do</h3>
              <ul>
                {summary.preferred_responsibilities.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
              {summary.uncertain_or_excluded_directions.length > 0 && (
                <>
                  <h3>Uncertain or excluded directions</h3>
                  <ul>
                    {summary.uncertain_or_excluded_directions.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                </>
              )}
              <details>
                <summary>Requirements across these roles</summary>
                {summary.recurring_job_requirements.map((r) => (
                  <p key={r.requirement_id}>
                    {r.description}
                    <small className="block muted">
                      {r.importance.replace("_", " ")} /{" "}
                      {r.prevalence.replace("_", " ")}
                    </small>
                  </p>
                ))}
              </details>
              {career.analysis?.uncertainties.length ? (
                <div className="annotation">
                  <h3>Worth clarifying</h3>
                  <ul>
                    {career.analysis.uncertainties.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              <div className="actions">
                {career.confirmed_summary ? (
                  <button onClick={onContinue}>Continue to skills</button>
                ) : (
                  <button
                    onClick={() =>
                      void run("Confirming your direction…", onConfirm)
                    }
                  >
                    Confirm this direction
                  </button>
                )}
                {history.length > 0 && (
                  <button
                    className="text-button"
                    onClick={() => setEditing(!editing)}
                  >
                    {editing
                      ? "Close earlier answers"
                      : "Revisit earlier answers"}
                  </button>
                )}
              </div>
            </section>
          )}
          {career.analysis_in_progress && (
            <p className="notice">
              An analysis is already running on the server. Reload this page to
              check its result; this won’t send another analysis request.
            </p>
          )}
        </div>
        <Note title="A useful starting point">
          <p>
            Choose postings for the responsibilities that interest you, even if
            you don’t meet every requirement.
          </p>
          <p>
            Adding a posting later means reviewing your direction again. Saved
            postings cannot be edited individually.
          </p>
        </Note>
      </div>
    </>
  );
}
export function Skills({
  gap,
  resumeReady,
  run,
  onResume,
  onAnalyze,
  onSave,
  onContinue,
}: {
  gap: Gap | null;
  resumeReady: boolean;
  run: Run;
  onResume: (body: FormData | { text: string }) => Promise<void>;
  onAnalyze: () => Promise<void>;
  onSave: (c: Correction[]) => Promise<void>;
  onContinue: () => void;
}) {
  const [mode, setMode] = useState("pdf"),
    [text, setText] = useState(""),
    [file, setFile] = useState<File | null>(null),
    [drafts, setDrafts] = useState<Record<string, Correction>>({});
  useEffect(() => {
    if (gap)
      setDrafts(
        Object.fromEntries(gap.corrections.map((c) => [c.requirement_id, c])),
      );
  }, [gap]);
  const analysis = gap?.analysis;
  const fieldSkills = new Map(
    analysis?.field_skills?.map((skill) => [skill.requirement_id, skill]),
  );
  return (
    <>
      <Heading number="02" title="Let your experience speak.">
        Compare your résumé with the requirements, then tell us what you want to
        learn.
      </Heading>
      <div className="work-columns">
        <div>
          <section className="resume-section">
            <h2>Your résumé</h2>
            <div className="tabs" role="group" aria-label="Résumé input method">
              {[
                ["pdf", "Upload PDF"],
                ["text", "Paste résumé text"],
              ].map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  className={mode === id ? "tab active-tab" : "tab"}
                  aria-pressed={mode === id}
                  onClick={() => setMode(id)}
                >
                  {label}
                </button>
              ))}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void run("Reading your résumé…", async () => {
                  if (mode === "pdf") {
                    if (!file) throw new Error("Choose a PDF first.");
                    if (file.size > 5 * 1024 * 1024)
                      throw new Error("Choose a PDF smaller than 5 MiB.");
                    const form = new FormData();
                    form.append("file", file);
                    await onResume(form);
                  } else await onResume({ text: text.trim() });
                });
              }}
            >
              {mode === "pdf" ? (
                <div className="upload-area">
                  <label htmlFor="resume-pdf">Choose your résumé PDF</label>
                  <p>
                    Text-based PDF, up to 5 MiB and 25 pages.
                    <br />
                    For scanned documents, paste the text instead.
                  </p>
                  <input
                    id="resume-pdf"
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                  />
                </div>
              ) : (
                <>
                  <label htmlFor="resume-text">Résumé text</label>
                  <textarea
                    id="resume-text"
                    rows={9}
                    maxLength={50000}
                    required
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                  <small>Up to 50,000 characters.</small>
                </>
              )}
              <div className="actions">
                <button
                  className="secondary"
                  disabled={mode === "pdf" ? !file : !text.trim()}
                >
                  Save résumé
                </button>
                {resumeReady && (
                  <span className="supported">
                    Résumé saved for this session
                  </span>
                )}
              </div>
            </form>
          </section>
          <button
            disabled={!resumeReady || !!gap?.analysis_in_progress}
            onClick={() =>
              void run(
                "Researching field skills and comparing your résumé…",
                onAnalyze,
              )
            }
          >
            {analysis ? "Run a fresh skill analysis" : "Compare my skills"}
          </button>
          {analysis && (
            <section className="assessments">
              <div className="section-label">
                <h2>Your evidence, reviewed</h2>
                <span>{analysis.assessments.length} skills</span>
              </div>
              <p className="muted">
                An omission from your résumé is a question, not a judgment about
                your ability.
              </p>
              {analysis.web_research_status === "unavailable" && (
                <p className="muted">
                  Web research is unavailable. You can continue with the skills
                  from your postings.
                </p>
              )}
              {analysis.web_research_status === "no_relevant_findings" && (
                <p className="muted">
                  No additional cited field skills passed review.
                </p>
              )}
              {[
                {
                  title: "Skills from your job postings",
                  assessments: analysis.assessments.filter(
                    (a) => !fieldSkills.has(a.requirement_id),
                  ),
                },
                {
                  title: "Recommended skills in your field",
                  assessments: analysis.assessments.filter((a) =>
                    fieldSkills.has(a.requirement_id),
                  ),
                },
              ]
                .filter((group) => group.assessments.length > 0)
                .map((group) => (
                  <section key={group.title}>
                    <h3>{group.title}</h3>
                    {group.assessments.map((a) => (
                      <details className="assessment" key={a.requirement_id}>
                        <summary>
                          <div>
                            <span
                              className={"evidence-status " + a.evidence_status}
                            >
                              {
                                {
                                  supported: "Supported",
                                  transferable: "Transferable experience",
                                  not_enough_evidence: "No résumé evidence",
                                }[a.evidence_status]
                              }
                            </span>
                            <h3>{a.requirement}</h3>
                            <p>{a.rationale}</p>
                            <small>
                              {a.importance} priority / View evidence
                            </small>
                          </div>
                        </summary>
                        {fieldSkills
                          .get(a.requirement_id)
                          ?.sources.map((source) => (
                            <p key={source.url}>
                              Field source{" "}
                              <a
                                href={source.url}
                                target="_blank"
                                rel="noreferrer"
                              >
                                {source.title || source.url}
                              </a>
                            </p>
                          ))}
                        <EvidenceList evidence={a.evidence} />
                        {gap.corrections.find(
                          (c) => c.requirement_id === a.requirement_id,
                        ) && (
                          <div className="your-answer">
                            Your answer:{" "}
                            {
                              labels[
                                gap.corrections.find(
                                  (c) => c.requirement_id === a.requirement_id,
                                )!.answer
                              ]
                            }
                          </div>
                        )}
                      </details>
                    ))}
                  </section>
                ))}
              {Object.values(analysis.education).some(Boolean) && (
                <details className="education">
                  <summary>Education found in your résumé</summary>
                  <dl>
                    {Object.entries(analysis.education)
                      .filter(([, v]) => v)
                      .map(([k, v]) => (
                        <div key={k}>
                          <dt>{k.replaceAll("_", " ")}</dt>
                          <dd>{v!.value}</dd>
                        </div>
                      ))}
                  </dl>
                </details>
              )}
              {analysis.uncertainties.length > 0 && (
                <div className="annotation">
                  <h3>Still uncertain</h3>
                  <ul>
                    {analysis.uncertainties.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                </div>
              )}
              {analysis.user_confirmations_required.length > 0 && (
                <form
                  className="self-review"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void run("Saving your skill decisions…", () =>
                      onSave(
                        analysis.user_confirmations_required.map(
                          (q) => drafts[q.requirement_id],
                        ),
                      ),
                    );
                  }}
                >
                  <h2>Your say</h2>
                  <p>
                    Confirm the highest priority skills and requirements. These
                    answers guide the learning plan and stay separate from the
                    résumé evidence above.
                  </p>
                  {analysis.user_confirmations_required.map((q) => (
                    <fieldset className="question" key={q.requirement_id}>
                      <legend>{q.prompt}</legend>
                      <div className="radio-options">
                        {q.allowed_answers.map((answer) => (
                          <label key={answer}>
                            <input
                              type="radio"
                              name={q.requirement_id}
                              required
                              checked={
                                drafts[q.requirement_id]?.answer === answer
                              }
                              onChange={() =>
                                setDrafts((d) => ({
                                  ...d,
                                  [q.requirement_id]: {
                                    requirement_id: q.requirement_id,
                                    answer,
                                    remaining_learning_need:
                                      answer === "partial"
                                        ? d[q.requirement_id]
                                            ?.remaining_learning_need || ""
                                        : null,
                                  },
                                }))
                              }
                            />
                            {labels[answer]}
                          </label>
                        ))}
                      </div>
                      {drafts[q.requirement_id]?.answer === "partial" && (
                        <>
                          <label htmlFor={"remaining-" + q.requirement_id}>
                            What remains to learn?
                          </label>
                          <textarea
                            id={"remaining-" + q.requirement_id}
                            rows={2}
                            required
                            value={
                              drafts[q.requirement_id]
                                ?.remaining_learning_need || ""
                            }
                            onChange={(e) =>
                              setDrafts((d) => ({
                                ...d,
                                [q.requirement_id]: {
                                  ...d[q.requirement_id],
                                  remaining_learning_need: e.target.value,
                                },
                              }))
                            }
                          />
                        </>
                      )}
                    </fieldset>
                  ))}
                  <button>Save my learning needs</button>
                </form>
              )}
              {correctionsReady(gap) && (
                <div className="actions">
                  <button onClick={onContinue}>Continue to plan</button>
                  <span className="muted">
                    {hasLearning(gap)
                      ? "Your learning needs are saved."
                      : "No learning needs identified."}
                  </span>
                </div>
              )}
            </section>
          )}
        </div>
        <Note title="Why your input matters">
          <p>
            Experience can be direct, transferable, or missing from a document.
            Only you can confirm what you still need to learn.
          </p>
          <p>Saving a new résumé replaces the previous assessment and plan.</p>
        </Note>
      </div>
    </>
  );
}
export function Plan({
  gap,
  roadmap,
  schedule,
  run,
  onGenerate,
  onPropose,
  onApproval,
  onCommit,
  onDownload,
  onBack,
}: {
  gap: Gap | null;
  roadmap: Roadmap | null;
  schedule: ScheduleRecord | null;
  run: Run;
  onGenerate: (c: Constraints) => Promise<void>;
  onPropose: (input: SchedulerInput) => Promise<void>;
  onApproval: (
    proposalId: string,
    proposalVersion: number,
    decision: "approve" | "reject",
  ) => Promise<void>;
  onCommit: (proposalId: string) => Promise<void>;
  onDownload?: () => Promise<void>;
  onBack: () => void;
}) {
  const [form, setForm] = useState<Constraints>({
    start_date: roadmap?.constraints?.start_date || "",
    target_completion_date: roadmap?.constraints?.target_completion_date || "",
    weekly_study_hours: roadmap?.constraints?.weekly_study_hours || 5,
    time_zone:
      roadmap?.constraints?.time_zone ||
      Intl.DateTimeFormat().resolvedOptions().timeZone ||
      "UTC",
  });
  const [zoneError, setZoneError] = useState("");
  const plan = roadmap?.roadmap;
  const canPlan = correctionsReady(gap) && hasLearning(gap);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    try {
      new Intl.DateTimeFormat("en", { timeZone: form.time_zone });
      setZoneError("");
    } catch {
      setZoneError("Enter an IANA time zone, such as America/Denver.");
      return;
    }
    void run("Building your weekly learning roadmap…", () => onGenerate(form));
  };
  return (
    <>
      <Heading number="03" title="Make room for the work.">
        Set a pace you can keep. Your roadmap will use only the learning needs
        you confirmed.
      </Heading>
      <div className="work-columns">
        <div>
          {!canPlan && (
            <div className="notice">
              <h2>
                {correctionsReady(gap)
                  ? "No learning needs to plan yet"
                  : "Finish reviewing your skills"}
              </h2>
              <p>
                {correctionsReady(gap)
                  ? "The current assessment has no confirmed partial skills or learning needs. This version cannot create a roadmap without them."
                  : "Answer and save each requested skill confirmation before building a roadmap."}
              </p>
              <button className="secondary" onClick={onBack}>
                Return to skills
              </button>
            </div>
          )}
          <form className="constraints" onSubmit={submit}>
            <div className="form-grid">
              <label>
                Study start date
                <input
                  type="date"
                  required
                  value={form.start_date}
                  onChange={(e) =>
                    setForm({ ...form, start_date: e.target.value })
                  }
                />
              </label>
              <label>
                Target completion date
                <input
                  type="date"
                  required
                  min={form.start_date}
                  value={form.target_completion_date}
                  onChange={(e) =>
                    setForm({ ...form, target_completion_date: e.target.value })
                  }
                />
              </label>
              <label>
                Weekly study hours
                <input
                  type="number"
                  required
                  min="0.5"
                  max="168"
                  step="0.5"
                  value={form.weekly_study_hours}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      weekly_study_hours: Number(e.target.value),
                    })
                  }
                />
              </label>
              <label>
                Time zone
                <input
                  required
                  value={form.time_zone}
                  onChange={(e) =>
                    setForm({ ...form, time_zone: e.target.value })
                  }
                  aria-describedby="zone-help"
                />
              </label>
            </div>
            <p id="zone-help" className="muted">
              Time zone starts with your browser’s setting. Change it if you’ll
              study elsewhere.
            </p>
            {zoneError && (
              <p className="validation" role="alert">
                {zoneError}
              </p>
            )}
            <button disabled={!canPlan || !!roadmap?.analysis_in_progress}>
              {plan ? "Regenerate my roadmap" : "Build my roadmap"}
            </button>
            {plan && (
              <p className="muted">
                Changing these fields takes effect when you regenerate.
              </p>
            )}
          </form>
          {plan && (
            <section className="roadmap">
              <div className="section-label">
                <h2>Your weekly itinerary</h2>
                <span>Draft / {plan.total_estimated_hours} hours</span>
              </div>
              {plan.status === "ready_for_review" && onDownload && (
                <div className="actions">
                  <button
                    className="secondary"
                    onClick={() =>
                      void run("Preparing your roadmap PDF…", onDownload)
                    }
                  >
                    Download roadmap PDF
                  </button>
                  <small>
                    Saved draft, with weekly tasks and deliverables.
                  </small>
                </div>
              )}
              {plan.status !== "ready_for_review" && (
                <div className="decision">
                  <h3>
                    {plan.status === "needs_user_decision"
                      ? "This plan needs an adjustment"
                      : "A little more information is needed"}
                  </h3>
                  {plan.feasibility.reasons.map((x) => (
                    <p key={x}>{x}</p>
                  ))}
                  {plan.decision_questions.map((q) => (
                    <div key={q.id}>
                      <h4>{q.question}</h4>
                      <p>{q.why_it_matters}</p>
                      <ul>
                        {q.choices.map((x) => (
                          <li key={x}>{x}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                  <p className="muted">
                    Adjust the dates or weekly hours above and regenerate. Other
                    answers or scope changes cannot be submitted in this
                    version.
                  </p>
                </div>
              )}
              {plan.weeks.map((week) => {
                const hours = week.tasks.reduce(
                    (n, t) => n + t.estimated_hours,
                    0,
                  ),
                  capacity = roadmap.constraints!.weekly_study_hours;
                return (
                  <article className="week" key={week.week_number}>
                    <div className="week-index">
                      <span>Week</span>
                      <strong>
                        {String(week.week_number).padStart(2, "0")}
                      </strong>
                    </div>
                    <div className="week-body">
                      <div className="week-top">
                        <h3>
                          {date(week.start_date)} – {date(week.end_date)}
                        </h3>
                        <span>
                          {hours} / {capacity} h
                        </span>
                      </div>
                      <meter
                        value={hours}
                        min={0}
                        max={Math.max(capacity, hours)}
                        aria-label={`Week ${week.week_number}: ${hours} planned hours of ${capacity} available hours`}
                      />
                      {week.tasks.map((task, i) => (
                        <div className="task" key={task.task_id}>
                          <span className="task-index">{i + 1}.</span>
                          <div>
                            <p className="task-instruction">
                              {task.instructions}
                            </p>
                            <div className="deliverable">
                              <span>What you’ll produce</span>
                              <p>{task.measurable_deliverable}</p>
                            </div>
                          </div>
                          <span className="task-hours">
                            {task.estimated_hours} h
                          </span>
                        </div>
                      ))}
                    </div>
                  </article>
                );
              })}
              {plan.assumptions.length > 0 && (
                <details className="annotation">
                  <summary>Planning assumptions</summary>
                  <ul>
                    {plan.assumptions.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                </details>
              )}
              <p className="muted">
                This is a learning draft. Calendar conflicts are not checked;
                events are sent only after you review and approve a schedule.
              </p>
            </section>
          )}
          {plan?.status === "ready_for_review" && roadmap?.constraints && (
            <SchedulePanel
              roadmap={roadmap}
              schedule={schedule}
              run={run}
              onPropose={onPropose}
              onApproval={onApproval}
              onCommit={onCommit}
            />
          )}
        </div>
        <Note title="A realistic commitment">
          <p>
            Include time for practice, setbacks, and reviewing your work. Five
            dependable hours can be more useful than an ambitious schedule you
            can’t maintain.
          </p>
          {gap?.corrections
            .filter((c) => c.answer !== "already_has")
            .map((c) => (
              <p key={c.requirement_id}>
                {c.remaining_learning_need ||
                  gap.analysis?.assessments.find(
                    (a) => a.requirement_id === c.requirement_id,
                  )?.requirement}
              </p>
            ))}
        </Note>
      </div>
    </>
  );
}

const weekdays = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
];

function SchedulePanel({
  roadmap,
  schedule,
  run,
  onPropose,
  onApproval,
  onCommit,
}: {
  roadmap: Roadmap;
  schedule: ScheduleRecord | null;
  run: Run;
  onPropose: (input: SchedulerInput) => Promise<void>;
  onApproval: (
    proposalId: string,
    proposalVersion: number,
    decision: "approve" | "reject",
  ) => Promise<void>;
  onCommit: (proposalId: string) => Promise<void>;
}) {
  const plan = roadmap.roadmap!;
  const constraints = roadmap.constraints!;
  const [days, setDays] = useState<string[]>([]);
  const [startTime, setStartTime] = useState("18:00");
  const [endTime, setEndTime] = useState("20:00");
  const [scheduleStartDate, setScheduleStartDate] = useState(constraints.start_date);
  const [weeks, setWeeks] = useState(1);
  const [sessionMinutes, setSessionMinutes] = useState(60);
  const record = schedule;
  const proposal = record?.proposal;
  const executionFinished = !!record && record.execution_status !== "not_started";
  const validWindow = startTime < endTime;
  const toggleDay = (day: string) =>
    setDays((current) =>
      current.includes(day) ? current.filter((item) => item !== day) : [...current, day],
    );

  const propose = (event: FormEvent) => {
    event.preventDefault();
    const input: SchedulerInput = {
      roadmap_version: roadmap.version,
      schedule_start_date: scheduleStartDate,
      selected_roadmap_weeks: weeks,
      time_zone: constraints.time_zone,
      availability: days.map((day_of_week) => ({
        day_of_week,
        start_time: startTime,
        end_time: endTime,
      })),
      preferred_session_minutes: sessionMinutes,
    };
    void run("Preparing a study schedule for your review…", () => onPropose(input));
  };

  return (
    <section className="schedule-panel">
      <div className="section-label">
        <h2>Schedule study sessions</h2>
        <span>Google Calendar</span>
      </div>
      <p>
        Choose the times you can study. The app does not check your existing
        calendar for conflicts.
      </p>
      {(!executionFinished || !record) && (
        <form className="constraints" onSubmit={propose}>
          <div className="form-grid">
            <label>
              Start scheduling on
              <input
                type="date"
                required
                min={constraints.start_date}
                max={constraints.target_completion_date}
                value={scheduleStartDate}
                onChange={(event) => setScheduleStartDate(event.target.value)}
              />
            </label>
            <label>
              Number of roadmap weeks
              <select
                value={weeks}
                onChange={(event) => setWeeks(Number(event.target.value))}
              >
                {plan.weeks.map((week) => (
                  <option key={week.week_number} value={week.week_number}>
                    {week.week_number}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Preferred session length
              <select
                value={sessionMinutes}
                onChange={(event) => setSessionMinutes(Number(event.target.value))}
              >
                {[30, 45, 60, 90, 120].map((minutes) => (
                  <option key={minutes} value={minutes}>
                    {minutes} minutes
                  </option>
                ))}
              </select>
            </label>
            <label>
              Available from
              <input
                type="time"
                required
                value={startTime}
                onChange={(event) => setStartTime(event.target.value)}
              />
            </label>
            <label>
              Available until
              <input
                type="time"
                required
                value={endTime}
                onChange={(event) => setEndTime(event.target.value)}
              />
            </label>
          </div>
          <fieldset className="schedule-days">
            <legend>Days you’re available</legend>
            {weekdays.map((day) => (
              <label key={day}>
                <input
                  type="checkbox"
                  checked={days.includes(day)}
                  onChange={() => toggleDay(day)}
                />
                {day.slice(0, 1).toUpperCase() + day.slice(1)}
              </label>
            ))}
          </fieldset>
          {!validWindow && (
            <p className="validation" role="alert">
              The available-until time must be later than the available-from time.
            </p>
          )}
          {days.length === 0 && <p className="muted">Choose at least one day.</p>}
          <button disabled={days.length === 0 || !validWindow}>
            {proposal ? "Create a new proposal" : "Suggest a schedule"}
          </button>
        </form>
      )}
      {proposal && (
        <div className="schedule-review">
          <div className="section-label">
            <h3>Proposal {proposal.proposal_version}</h3>
            {proposal.status === "ready_for_confirmation" && (
              <span>{proposal.total_hours} hours · {proposal.events.length} events</span>
            )}
          </div>
          {proposal.status === "needs_user_input" ? (
            <div className="notice">
              <h3>More information needed</h3>
              <ul>
                {proposal.missing_information.map((item) => <li key={item}>{item}</li>)}
              </ul>
            </div>
          ) : (
            <>
              <p>{proposal.frequency_summary.description}</p>
              <ol className="schedule-events">
                {proposal.events.map((event, index) => (
                  <li key={`${event.start_at}-${index}`}>
                    <strong>{event.title}</strong>
                    <span>
                      {new Intl.DateTimeFormat(undefined, {
                        weekday: "short",
                        month: "short",
                        day: "numeric",
                        hour: "numeric",
                        minute: "2-digit",
                        timeZone: proposal.time_zone,
                      }).format(new Date(event.start_at))}
                      {" – "}
                      {new Intl.DateTimeFormat(undefined, {
                        hour: "numeric",
                        minute: "2-digit",
                        timeZone: proposal.time_zone,
                      }).format(new Date(event.end_at))}
                    </span>
                    <small>{event.details}</small>
                  </li>
                ))}
              </ol>
              {proposal.uncovered_work.length > 0 && (
                <div className="notice">
                  <strong>Some roadmap work is not scheduled.</strong>
                  {proposal.uncovered_work.map((item) => (
                    <p key={`${item.task_ids.join(",")}-${item.reason}`}>
                      {item.remaining_hours} h remaining: {item.reason}
                    </p>
                  ))}
                </div>
              )}
              <p className="muted">
                These events will go to your primary calendar without attendees.
                Review every date and time; existing Calendar conflicts have not been checked.
              </p>
              {record?.approval_status === "pending" && (
                <div className="actions">
                  <button onClick={() => void run("Approving this exact proposal…", () =>
                    onApproval(record.proposal_id, proposal.proposal_version, "approve"))}>
                    Approve this schedule
                  </button>
                  <button className="secondary" onClick={() => void run("Rejecting the proposal…", () =>
                    onApproval(record.proposal_id, proposal.proposal_version, "reject"))}>
                    Reject
                  </button>
                </div>
              )}
              {record?.approval_status === "approved" && record.execution_status === "not_started" && (
                <div className="notice">
                  <p>You approved these exact {proposal.events.length} events.</p>
                  <button onClick={() => void run(`Creating ${proposal.events.length} approved events…`, () =>
                    onCommit(record.proposal_id))}>
                    Create events in Google Calendar
                  </button>
                </div>
              )}
            </>
          )}
          {record?.approval_status === "rejected" && <p>This proposal was rejected; no events were sent.</p>}
          {record && record.execution_status !== "not_started" && (
            <div className="schedule-results" role="status">
              <h3>
                {record.execution_status === "complete"
                  ? "All approved events were created"
                  : record.execution_status === "unknown"
                    ? "Google’s result is uncertain"
                    : record.execution_status === "running"
                      ? "Creating approved events"
                      : "Some approved events were not created"}
              </h3>
              {record.execution_status === "unknown" && (
                <p>
                  Check Google Calendar before taking any further action. The app will not retry this proposal, and events after the uncertain result were not attempted.
                </p>
              )}
              <ul>
                {record.execution_results.map((result) => (
                  <li key={result.event_index}>
                    Event {result.event_index + 1}: {result.status}
                    {result.event_url && <> · <a href={result.event_url} target="_blank" rel="noreferrer">Open event</a></>}
                    {result.message && ` · ${result.message}`}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
