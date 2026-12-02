import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, ApiError, exportRoadmapPdf } from "./api";
import { emptyUsage } from "./types";
import type {
  Career,
  Gap,
  Roadmap,
  Constraints,
  Correction,
  Choice,
  UsageSummary,
  SchedulerInput,
  ScheduleRecord,
} from "./types";
import {
  normalize,
  postingError,
  correctionsReady,
  hasLearning,
  currentGap,
} from "./logic";
import { Direction, Skills, Plan } from "./Stages";
export type Run = (message: string, work: () => Promise<void>) => Promise<void>;
const emptyCareer: Career = {
  version: 0,
  analysis: null,
  confirmed_summary: null,
  analysis_in_progress: false,
  usage: emptyUsage,
};
export default function App() {
  const [stage, setStage] = useState(0),
    [session, setSession] = useState<string | null>(null),
    [career, setCareer] = useState<Career>(emptyCareer),
    [gap, setGap] = useState<Gap | null>(null),
    [roadmap, setRoadmap] = useState<Roadmap | null>(null);
  const [schedule, setSchedule] = useState<ScheduleRecord | null>(null);
  const [postings, setPostings] = useState<string[]>([]),
    [count, setCount] = useState<number | null>(0),
    [resumeReady, setResumeReady] = useState(false),
    [busy, setBusy] = useState("Checking your notebook…"),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [lost, setLost] = useState(false);
  const [usage, setUsage] = useState<UsageSummary>(emptyUsage);
  const clearDownstream = () => {
    setGap(null);
    setRoadmap(null);
    setSchedule(null);
    setResumeReady(false);
  };
  useEffect(() => {
    let active = true;
    const saved = sessionStorage.getItem("career-session");
    if (!saved) {
      setBusy("");
      return;
    }
    (async () => {
      try {
        await api.check(saved);
        const c = await api.career(saved);
        const scheduled = await api.schedule(saved);
        if (active) {
          setSession(saved);
          setCareer(c);
          setUsage(scheduled.usage ?? c.usage ?? emptyUsage);
          setSchedule(scheduled.proposal);
          setCount(null);
          setNotice(
            "Notebook reconnected. Saved posting and résumé text cannot be retrieved. Upload your résumé again before comparing skills; dependent results will be regenerated.",
          );
        }
      } catch (e) {
        if (active) {
          if (e instanceof ApiError && e.status === 404) {
            sessionStorage.removeItem("career-session");
            setLost(true);
            setUsage(emptyUsage);
            setNotice(
              "Your previous session has ended. Start again with job postings.",
            );
          } else
            setError(e instanceof Error ? e.message : "Could not reconnect.");
        }
      } finally {
        if (active) setBusy("");
      }
    })();
    return () => {
      active = false;
    };
  }, []);
  const ensureSession = async () => {
    if (session) return session;
    const s = await api.create();
    setSession(s.session_id);
    setUsage(emptyUsage);
    sessionStorage.setItem("career-session", s.session_id);
    setLost(false);
    return s.session_id;
  };
  const recover = async () => {
    if (!session) return;
    const c = await api.career(session);
    setCareer(c);
    setUsage(c.usage ?? emptyUsage);
    clearDownstream();
    setStage(0);
    setNotice(
      "Current direction reloaded. Reconfirm it if needed, then upload your résumé and run the later steps again.",
    );
  };
  const run: Run = async (message, work) => {
    setError("");
    setBusy(message);
    try {
      await work();
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) {
        sessionStorage.removeItem("career-session");
        setSession(null);
        setCareer(emptyCareer);
        clearDownstream();
        setCount(0);
        setPostings([]);
        setUsage(emptyUsage);
        setStage(0);
        setLost(true);
        setError(
          "This session has ended, possibly because the backend restarted. Your unsent form inputs are still here; start again by adding postings.",
        );
      } else if (e instanceof ApiError && e.status === 409) {
        setError(
          e.message + " Current state was reloaded; review it before retrying.",
        );
        try {
          await recover();
        } catch {
          setError(
            e.message +
              " Could not reload state. Check the backend connection.",
          );
        }
      } else {
        setError(
          (e instanceof Error ? e.message : "Something went wrong.") +
            (e instanceof ApiError && [502, 504].includes(e.status)
              ? " Your form inputs are preserved. Retry when you are ready."
              : ""),
        );
      }
    } finally {
      setBusy("");
    }
  };
  const confirmed = !!career.confirmed_summary,
    ready = confirmed && correctionsReady(gap);
  const reset = () => {
    if (
      !window.confirm(
        "Start a new notebook? This deletes the current session and its saved results.",
      )
    )
      return;
    void run("Starting a new notebook…", async () => {
      if (session)
        try {
          await api.reset(session);
        } catch (e) {
          if (!(e instanceof ApiError) || e.status !== 404) throw e;
        }
      sessionStorage.removeItem("career-session");
      window.location.reload();
    });
  };
  return (
    <>
      <a className="skip" href="#workspace">
        Skip to workspace
      </a>
      <div className="app-shell">
        <aside className="rail">
          <a className="brand" href="#workspace">
            AI Career
            <br /> Guide<span>A career field notebook</span>
          </a>
          <nav aria-label="Notebook stages">
            {["Direction", "Skills", "Plan"].map((name, i) => {
              const available =
                i === 0 || (i === 1 && confirmed) || (i === 2 && ready);
              const status =
                i === 0
                  ? confirmed
                    ? "Confirmed"
                    : "In progress"
                  : i === 1
                    ? ready
                      ? "Reviewed"
                      : confirmed
                        ? "Ready"
                        : "Confirm direction first"
                    : ready
                      ? "Ready"
                      : "Review skills first";
              return (
                <button
                  key={name}
                  className={"stage-link " + (stage === i ? "active" : "")}
                  aria-label={`0${i + 1} ${name}. ${status}`}
                  aria-current={stage === i ? "step" : undefined}
                  aria-disabled={!available}
                  disabled={!!busy || !available}
                  title={!available ? status : undefined}
                  onClick={() => {
                    setStage(i);
                    setError("");
                  }}
                >
                  <span className="stage-index">0{i + 1}</span>
                  <span>
                    {name}
                    <small>{status}</small>
                  </span>
                </button>
              );
            })}
          </nav>
          <div className="rail-foot">
            <p>
              Temporary notebook
              <br />
              <span>Saved for this server session.</span>
            </p>
            <button className="text-button" disabled={!!busy} onClick={reset}>
              Start a new notebook
            </button>
          </div>
        </aside>
        <main id="workspace" tabIndex={-1}>
          <header className="topline">
            <span>Your next role, considered.</span>
            <span>Notebook / 0{stage + 1}</span>
          </header>
          {notice && (
            <div className="notice" role="status">
              {notice}
              <button className="text-button" onClick={() => setNotice("")}>
                Dismiss
              </button>
            </div>
          )}
          {error && (
            <div className="error" role="alert">
              <strong>
                {lost ? "Session ended" : "Something needs attention"}
              </strong>
              <p>{error}</p>
            </div>
          )}
          {busy && (
            <div className="loading" role="status">
              <span className="spinner" />
              {busy}
            </div>
          )}
          <fieldset className="workspace-fields" disabled={!!busy}>
            <div hidden={stage !== 0}>
              <Direction
                career={career}
                postings={postings}
                count={count}
                run={run}
                onAdd={async (text) => {
                  const message = postingError(text, postings, count);
                  if (message) throw new Error(message);
                  const s = await ensureSession();
                  const result = await api.posting(s, normalize(text));
                  setPostings((p) => [...p, normalize(text)]);
                  setCount(result.saved_count);
                  const c = await api.career(s);
                  setCareer(c);
                  setUsage(c.usage ?? emptyUsage);
                  clearDownstream();
                }}
                onAnalyze={async (answers) => {
                  const s = await ensureSession();
                  clearDownstream();
                  setCareer((c) => ({
                    ...c,
                    analysis: null,
                    confirmed_summary: null,
                  }));
                  const c = await api.analyze(s, career.version, answers);
                  setCareer(c);
                  setUsage(c.usage ?? emptyUsage);
                }}
                onConfirm={async () => {
                  const s = await ensureSession();
                  const confirmation = await api.confirm(s, career.version);
                  setCareer((c) => ({ ...c, confirmed_summary: confirmation }));
                  setStage(1);
                }}
                onContinue={() => setStage(1)}
              />
            </div>
            <div hidden={stage !== 1}>
              <Skills
                gap={gap}
                resumeReady={resumeReady}
                run={run}
                onResume={async (body) => {
                  if (!session)
                    throw new Error("Confirm your direction first.");
                  setGap(null);
                  setRoadmap(null);
                  setResumeReady(false);
                  const g = await api.resume(session, body);
                  setUsage(g.usage ?? emptyUsage);
                  setResumeReady(true);
                }}
                onAnalyze={async () => {
                  if (!session) return;
                  setGap(null);
                  setRoadmap(null);
                  const g = await api.compare(
                    session,
                    career.confirmed_summary!.version,
                  );
                  setGap(currentGap(g, career.confirmed_summary!.version));
                  setUsage(g.usage ?? emptyUsage);
                }}
                onSave={async (corrections) => {
                  if (!session || !gap) return;
                  setRoadmap(null);
                  const g = await api.correct(session, gap.version, corrections);
                  setGap(g);
                  setUsage(g.usage ?? emptyUsage);
                }}
                onContinue={() => setStage(2)}
              />
            </div>
            <div hidden={stage !== 2}>
              <Plan
                gap={gap}
                roadmap={roadmap}
                schedule={schedule}
                run={run}
                onGenerate={async (constraints) => {
                  if (!session || !gap) return;
                  setRoadmap(null);
                  setSchedule(null);
                  const saved = await api.constraints(session, constraints);
                  setUsage(saved.usage ?? emptyUsage);
                  const result = await api.plan(session, gap.version);
                  setRoadmap(result);
                  const scheduled = await api.schedule(session);
                  setSchedule(scheduled.proposal);
                  setUsage(scheduled.usage ?? result.usage ?? emptyUsage);
                }}
                onPropose={async (input: SchedulerInput) => {
                  if (!session) throw new Error("Start a notebook before scheduling.");
                  const saved = await api.proposeSchedule(session, input);
                  setSchedule(saved.proposal);
                  setUsage(saved.usage ?? emptyUsage);
                }}
                onApproval={async (proposalId, proposalVersion, decision) => {
                  if (!session) throw new Error("Start a notebook before scheduling.");
                  const saved = await api.approveSchedule(
                    session,
                    proposalId,
                    proposalVersion,
                    decision,
                  );
                  setSchedule(saved.proposal);
                  setUsage(saved.usage ?? emptyUsage);
                }}
                onCommit={async (proposalId) => {
                  if (!session) throw new Error("Start a notebook before scheduling.");
                  const saved = await api.commitSchedule(session, proposalId);
                  setSchedule(saved.proposal);
                  setUsage(saved.usage ?? emptyUsage);
                }}
                onDownload={async () => {
                  if (!session || !roadmap)
                    throw new Error("Generate a roadmap first.");
                  const file = await exportRoadmapPdf(session, roadmap.version);
                  const url = URL.createObjectURL(file);
                  const link = document.createElement("a");
                  link.href = url;
                  link.download = `ai-career-guide-roadmap-v${roadmap.version}.pdf`;
                  document.body.appendChild(link);
                  link.click();
                  link.remove();
                  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
                }}
                onBack={() => setStage(1)}
              />
            </div>
          </fieldset>
          <footer className="workspace-footer">
            A plan shaped by your interests, evidence, and available time.
            {usage.calls > 0 && (
              <details className="usage-summary">
                <summary>
                  Model usage · {usage.calls} calls ·{" "}
                  {usage.cost_usd === null
                    ? "pricing unavailable"
                    : `$${usage.cost_usd.toFixed(6)}`}
                </summary>
                <p>
                  {usage.input_tokens.toLocaleString()} input tokens ·{" "}
                  {usage.output_tokens.toLocaleString()} output tokens
                </p>
                <ul>
                  {usage.by_stage.map((item) => (
                    <li key={`${item.stage}-${item.model}`}>
                      {item.stage.replaceAll("_", " ")} ({item.model}):{" "}
                      {item.calls} calls, {item.input_tokens.toLocaleString()} in /{" "}
                      {item.output_tokens.toLocaleString()} out, {" "}
                      {item.cost_usd === null
                        ? "pricing unavailable"
                        : `$${item.cost_usd.toFixed(6)}`}
                    </li>
                  ))}
                </ul>
                <small>Cost uses model-reported token usage and the bundled rate table.</small>
              </details>
            )}
          </footer>
        </main>
      </div>
    </>
  );
}
export type { FormEvent, Constraints, Correction, Choice };
