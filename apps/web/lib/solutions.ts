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
