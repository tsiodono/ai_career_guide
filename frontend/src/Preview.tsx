import { Direction, Skills, Plan } from "./Stages";
import {
  careerFixture,
  gapFixture,
  roadmapFixture,
  infeasibleFixture,
} from "./fixtures";
export default function Preview() {
  const mode = new URLSearchParams(location.search).get("preview");
  const noop = async () => {};
  const run = async (_s: string, fn: () => Promise<void>) => {
    await fn();
  };
  return (
    <main style={{ margin: "auto" }}>
      <div className="notice">
        <strong>Development preview — synthetic example data</strong>
        <p>
          No session is connected and no changes are sent to the backend. Open
          the root URL for the working app.
        </p>
      </div>
      {mode === "skills" ? (
        <Skills
          gap={gapFixture}
          resumeReady
          run={run}
          onResume={noop}
          onAnalyze={noop}
          onSave={noop}
          onContinue={() => {}}
        />
      ) : mode === "plan" || mode === "infeasible" ? (
        <Plan
          gap={gapFixture}
          roadmap={mode === "plan" ? roadmapFixture : infeasibleFixture}
          schedule={null}
          run={run}
          onGenerate={noop}
          onPropose={noop}
          onApproval={noop}
          onCommit={noop}
          onBack={() => {}}
        />
      ) : (
        <Direction
          career={careerFixture}
          postings={[
            "Application Developer\nBuild Python applications and collaborate using Git.",
          ]}
          count={1}
          run={run}
          onAdd={noop}
          onAnalyze={noop}
          onConfirm={noop}
          onContinue={() => {}}
        />
      )}
    </main>
  );
}
