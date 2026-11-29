import type { Gap, Correction } from "./types";
export const normalize = (s: string) => s.replace(/\r\n/g, "\n").trim();
export function postingError(
  text: string,
  postings: string[],
  count: number | null,
) {
  if (!normalize(text)) return "Paste a job description first.";
  if (count !== null && count >= 5)
    return "Five postings are saved. Start a new notebook to use different postings.";
  if (
    postings.reduce((n, p) => n + normalize(p).length, normalize(text).length) >
    50000
  )
    return "Keep the combined posting text within 50,000 characters.";
  return "";
}
export function correctionsReady(gap: Gap | null) {
  return (
    !!gap?.analysis &&
    gap.analysis.user_confirmations_required.every((q) =>
      gap.corrections.some((c) => c.requirement_id === q.requirement_id),
    )
  );
}
export function hasLearning(gap: Gap | null) {
  return !!gap?.corrections.some(
    (c) => c.answer === "partial" || c.answer === "learning_needed",
  );
}
export function validCorrections(cs: Correction[]) {
  return cs.every(
    (c) => c.answer !== "partial" || !!c.remaining_learning_need?.trim(),
  );
}
export function currentGap(gap: Gap, careerVersion: number) {
  return gap.analysis?.career_summary_version === careerVersion ? gap : null;
}
