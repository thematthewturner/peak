// Dual solution paths for template items (PRD F13): an Algebra and a Desmos path, one tagged "faster here".
export type SolutionPath = "algebra" | "desmos";
export type Solution = { path: SolutionPath; steps: string[]; faster: boolean };

export const PATH_LABEL: Record<SolutionPath, string> = { algebra: "Algebra", desmos: "Desmos" };

/** Algebra first, then Desmos, whatever order the server sent; unknown or empty paths are dropped. */
export function orderedSolutions(solutions: Solution[] | null | undefined): Solution[] {
  const list = (solutions ?? []).filter((s) => s && s.path in PATH_LABEL && s.steps?.length);
  return (["algebra", "desmos"] as SolutionPath[]).flatMap((p) => list.filter((s) => s.path === p).slice(0, 1));
}

/** Open on the faster path, so the first thing she reads is the method worth practicing here. */
export function defaultPath(solutions: Solution[]): SolutionPath | null {
  return (solutions.find((s) => s.faster) ?? solutions[0])?.path ?? null;
}

/** What a key does on a focused solution tab. "activate" (Enter/Space) is handled by the tab itself and must not
 *  reach the page's Return handler, which would advance the question or save the fix. */
export function tabKey(key: string): "activate" | "prev" | "next" | null {
  if (key === "Enter" || key === " ") return "activate";
  if (key === "ArrowLeft") return "prev";
  if (key === "ArrowRight") return "next";
  return null;
}
