import type {
  Career,
  Gap,
  Roadmap,
  Constraints,
  Correction,
  SchedulerInput,
  ScheduleState,
} from "./types";
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function request<T>(
  path: string,
  session: string | null,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = {};
  if (session) headers["X-Session-ID"] = session;
  if (body && !(body instanceof FormData))
    headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch("/api" + path, {
      method,
      headers,
      body:
        body instanceof FormData
          ? body
          : body === undefined
            ? undefined
            : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(
      0,
      "Cannot reach the backend. Check that the local API is running, then retry.",
    );
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail
              .map(
                (e: { loc?: string[]; msg?: string }) =>
                  `${e.loc?.slice(1).join(" / ")}: ${e.msg}`,
              )
              .join("; ")
          : "The request could not be completed.";
    throw new ApiError(response.status, message);
  }
  return data as T;
}
const base = "/sessions/current";
export const api = {
  create: () => request<{ session_id: string }>("/sessions", null, "POST"),
  check: (s: string) => request(base, s),
  reset: (s: string) => request(base, s, "DELETE"),
  career: (s: string) => request<Career>(base + "/career-analysis", s),
  gap: (s: string) => request<Gap>(base + "/gap-analysis", s),
  roadmap: (s: string) => request<Roadmap>(base + "/roadmap", s),
  schedule: (s: string) => request<ScheduleState>(base + "/schedule", s),
  posting: (s: string, text: string) =>
    request<{ saved_count: number }>(base + "/job-postings", s, "POST", {
      text,
    }),
  analyze: (
    s: string,
    version: number,
    answers: { question_id: string; answer: string }[],
  ) =>
    request<Career>(base + "/career-analysis", s, "POST", { version, answers }),
  confirm: (s: string, version: number) =>
    request<NonNullable<Career["confirmed_summary"]>>(
      base + "/career-analysis/confirm",
      s,
      "POST",
      { version },
    ),
  resume: (s: string, body: { text: string } | FormData) =>
    request<Gap>(
      base + "/resume" + (body instanceof FormData ? "/pdf" : ""),
      s,
      "PUT",
      body,
    ),
  compare: (s: string, career_version: number) =>
    request<Gap>(base + "/gap-analysis", s, "POST", { career_version }),
  correct: (s: string, gap_version: number, corrections: Correction[]) =>
    request<Gap>(base + "/gap-analysis/corrections", s, "PUT", {
      gap_version,
      corrections,
    }),
  constraints: (s: string, body: Constraints) =>
    request<Roadmap>(base + "/planning-constraints", s, "PUT", body),
  plan: (s: string, gap_version: number) =>
    request<Roadmap>(base + "/roadmap", s, "POST", { gap_version }),
  proposeSchedule: (s: string, input: SchedulerInput) =>
    request<ScheduleState>(base + "/schedule/proposal", s, "POST", input),
  approveSchedule: (
    s: string,
    proposal_id: string,
    proposal_version: number,
    decision: "approve" | "reject",
  ) =>
    request<ScheduleState>(base + "/schedule/approval", s, "PUT", {
      proposal_id,
      proposal_version,
      decision,
    }),
  commitSchedule: (s: string, proposal_id: string) =>
    request<ScheduleState>(base + "/schedule/commit", s, "POST", {
      proposal_id,
    }),
};

export async function exportRoadmapPdf(
  session: string,
  version: number,
): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(
      `/api/sessions/current/roadmap/export/pdf?roadmap_version=${version}`,
      {
        headers: { "X-Session-ID": session },
      },
    );
  } catch {
    throw new ApiError(
      0,
      "Cannot reach the backend. Your roadmap is still here; retry the download when connected.",
    );
  }
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      typeof error?.detail === "string"
        ? error.detail
        : "The PDF could not be downloaded. Please retry.",
    );
  }
  if (!response.headers.get("Content-Type")?.includes("application/pdf")) {
    throw new ApiError(
      502,
      "The server did not return a PDF. Please retry the download.",
    );
  }
  return response.blob();
}
