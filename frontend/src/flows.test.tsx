// @vitest-environment jsdom
import { afterEach, describe, it, expect, vi } from "vitest";
import {
  render,
  screen,
  fireEvent,
  cleanup,
  waitFor,
} from "@testing-library/react";
import { Direction, Skills, Plan } from "./Stages";
import App from "./App";
import {
  careerFixture,
  gapFixture,
  roadmapFixture,
  infeasibleFixture,
} from "./fixtures";
import { api, ApiError, request, exportRoadmapPdf } from "./api";
import { postingError, currentGap, validCorrections } from "./logic";
const noop = async () => {};
const scheduleProps = {
  schedule: null,
  onPropose: noop,
  onApproval: noop,
  onCommit: noop,
};
const run = async (_s: string, work: () => Promise<void>) => {
  await work();
};
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});
describe("Notebook workflow", () => {
  it("submits server-issued question IDs with custom clarification answers", async () => {
    const analyze = vi.fn().mockResolvedValue(undefined);
    render(
      <Direction
        career={careerFixture}
        postings={["Python role"]}
        count={1}
        run={run}
        onAdd={noop}
        onAnalyze={analyze}
        onConfirm={noop}
        onContinue={() => {}}
      />,
    );
    fireEvent.change(screen.getByLabelText("Your answer"), {
      target: { value: "I want to build APIs" },
    });
    fireEvent.click(screen.getByText("Update my direction"));
    await waitFor(() =>
      expect(analyze).toHaveBeenCalledWith([
        { question_id: "q1", answer: "I want to build APIs" },
      ]),
    );
  });
  it("keeps a partial learning scope and clears it for already_has", async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    render(
      <Skills
        gap={gapFixture}
        resumeReady
        run={run}
        onResume={noop}
        onAnalyze={noop}
        onSave={save}
        onContinue={() => {}}
      />,
    );
    expect(
      (screen.getByLabelText("What remains to learn?") as HTMLTextAreaElement)
        .value,
    ).toContain("merge conflicts");
    fireEvent.click(screen.getByLabelText("I already know this"));
    expect(screen.queryByLabelText("What remains to learn?")).toBeNull();
    fireEvent.click(screen.getByText("Save my learning needs"));
    await waitFor(() =>
      expect(save).toHaveBeenCalledWith([
        {
          requirement_id: "git",
          answer: "already_has",
          remaining_learning_need: null,
        },
      ]),
    );
  });
  it("shows infeasible explanations and supported constraint edits without pretend answers", () => {
    render(
      <Plan
        {...scheduleProps}
        gap={gapFixture}
        roadmap={infeasibleFixture}
        run={run}
        onGenerate={noop}
        onBack={() => {}}
      />,
    );
    expect(screen.getByText("This plan needs an adjustment")).toBeTruthy();
    expect(screen.getByLabelText("Target completion date")).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Extend the target date" }),
    ).toBeNull();
  });
  it("renders actual task hours and deliverables", () => {
    render(
      <Plan
        {...scheduleProps}
        gap={gapFixture}
        roadmap={roadmapFixture}
        run={run}
        onGenerate={noop}
        onBack={() => {}}
      />,
    );
    expect(screen.getByText("4 / 5 h")).toBeTruthy();
    expect(screen.getAllByText("What you’ll produce")).toHaveLength(3);
  });
  it("handles a missing stored session without silently creating another", async () => {
    sessionStorage.setItem("career-session", "expired");
    vi.spyOn(api, "check").mockRejectedValue(
      new ApiError(404, "Session not found"),
    );
    const create = vi.spyOn(api, "create");
    render(<App />);
    await screen.findByText(
      "Your previous session has ended. Start again with job postings.",
    );
    expect(sessionStorage.getItem("career-session")).toBeNull();
    expect(create).not.toHaveBeenCalled();
  });
  it("sends the session header and exposes stale-state conflicts", async () => {
    const fetcher = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Reload current version" }), {
        status: 409,
      }),
    );
    vi.stubGlobal("fetch", fetcher);
    await expect(
      request("/sessions/current/roadmap", "s1", "POST", { gap_version: 1 }),
    ).rejects.toMatchObject({ status: 409 });
    expect(fetcher.mock.calls[0][1].headers["X-Session-ID"]).toBe("s1");
  });
  it("rejects known input limits and mismatched career/gap versions", () => {
    expect(postingError("x", [], 5)).toContain("Five");
    expect(postingError("x".repeat(50001), [], 0)).toContain("50,000");
    expect(currentGap(gapFixture, 9)).toBeNull();
    expect(
      validCorrections([
        {
          requirement_id: "x",
          answer: "partial",
          remaining_learning_need: "  ",
        },
      ]),
    ).toBe(false);
  });
});

describe("Application integration", () => {
  it("requires explicit direction confirmation before résumé upload, then invalidates skills after a posting change", async () => {
    const empty = {
      version: 0,
      analysis: null,
      confirmed_summary: null,
      analysis_in_progress: false,
    };
    const summary = {
      target_role_families: ["Application developer"],
      interest_narrative: "Wants to build APIs and useful tools.",
      interest_themes: ["Building useful tools"],
      preferred_responsibilities: ["Build APIs"],
      uncertain_or_excluded_directions: [],
      recurring_job_requirements: [],
    };
    const ready = {
      ...empty,
      version: 1,
      analysis: {
        status: "ready_to_confirm" as const,
        summary,
        questions: [],
        source_document_ids: [],
        uncertainties: [],
      },
    };
    vi.spyOn(api, "create").mockResolvedValue({ session_id: "test-session" });
    vi.spyOn(api, "posting").mockResolvedValue({ saved_count: 1 });
    vi.spyOn(api, "career").mockResolvedValue(empty);
    vi.spyOn(api, "analyze").mockResolvedValue(ready);
    const confirm = vi.spyOn(api, "confirm").mockResolvedValue({
      version: 1,
      summary,
      confirmed_at: "2026-11-28T10:00:00Z",
    });
    render(<App />);
    fireEvent.change(screen.getByLabelText("Job description"), {
      target: { value: "Build useful Python APIs" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add posting" }));
    await waitFor(() =>
      expect(
        (
          screen.getByRole("button", {
            name: "Find my direction",
          }) as HTMLButtonElement
        ).disabled,
      ).toBe(false),
    );
    fireEvent.click(screen.getByRole("button", { name: "Find my direction" }));
    await screen.findByText("Your career brief");
    expect(confirm).not.toHaveBeenCalled();
    fireEvent.click(
      screen.getByRole("button", { name: "Confirm this direction" }),
    );
    await screen.findByRole("heading", { name: "Let your experience speak." });
    expect(confirm).toHaveBeenCalledWith("test-session", 1);
    fireEvent.click(screen.getByRole("button", { name: /01 Direction/ }));
    fireEvent.change(screen.getByLabelText("Job description"), {
      target: { value: "Another role" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add posting" }));
    await waitFor(() =>
      expect(
        (screen.getByRole("button", { name: /02 Skills/ }) as HTMLButtonElement)
          .disabled,
      ).toBe(true),
    );
  });
  it("reloads career state after a 409 without retrying analysis", async () => {
    const empty = {
      version: 0,
      analysis: null,
      confirmed_summary: null,
      analysis_in_progress: false,
    };
    vi.spyOn(api, "create").mockResolvedValue({ session_id: "test-session" });
    vi.spyOn(api, "posting").mockResolvedValue({ saved_count: 1 });
    const reload = vi.spyOn(api, "career").mockResolvedValue(empty);
    const analyze = vi
      .spyOn(api, "analyze")
      .mockRejectedValue(new ApiError(409, "Reload the current version"));
    render(<App />);
    fireEvent.change(screen.getByLabelText("Job description"), {
      target: { value: "Python role" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add posting" }));
    await waitFor(() =>
      expect(
        (
          screen.getByRole("button", {
            name: "Find my direction",
          }) as HTMLButtonElement
        ).disabled,
      ).toBe(false),
    );
    fireEvent.click(screen.getByRole("button", { name: "Find my direction" }));
    await screen.findByText(/Current direction reloaded/);
    expect(analyze).toHaveBeenCalledTimes(1);
    expect(reload).toHaveBeenCalledTimes(2);
  });
});

describe("Roadmap PDF", () => {
  it("offers a real download action only for completed drafts", async () => {
    const download = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(
      <Plan
        {...scheduleProps}
        gap={gapFixture}
        roadmap={roadmapFixture}
        run={run}
        onGenerate={noop}
        onDownload={download}
        onBack={() => {}}
      />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Download roadmap PDF" }),
    );
    await waitFor(() => expect(download).toHaveBeenCalledOnce());
    rerender(
      <Plan
        {...scheduleProps}
        gap={gapFixture}
        roadmap={infeasibleFixture}
        run={run}
        onGenerate={noop}
        onDownload={download}
        onBack={() => {}}
      />,
    );
    expect(
      screen.queryByRole("button", { name: "Download roadmap PDF" }),
    ).toBeNull();
  });
  it("requests the exact roadmap version and session when downloading", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValue(
        new Response("%PDF-example", {
          headers: { "Content-Type": "application/pdf" },
        }),
      );
    vi.stubGlobal("fetch", fetcher);
    const pdf = await exportRoadmapPdf("session1", 7);
    expect(pdf.size).toBeGreaterThan(0);
    expect(fetcher).toHaveBeenCalledWith(
      "/api/sessions/current/roadmap/export/pdf?roadmap_version=7",
      { headers: { "X-Session-ID": "session1" } },
    );
  });
  it("surfaces a stale PDF instead of downloading an error body", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(
            JSON.stringify({ detail: "Generate a current roadmap" }),
            { status: 409 },
          ),
        ),
    );
    await expect(exportRoadmapPdf("session1", 1)).rejects.toMatchObject({
      status: 409,
      message: "Generate a current roadmap",
    });
  });
});
