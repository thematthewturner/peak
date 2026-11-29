"use client";
import { useId, useState } from "react";
import { Html } from "@/components/Solved";
import { defaultPath, orderedSolutions, PATH_LABEL, type Solution, type SolutionPath } from "@/lib/solutions";

/** Two ways to solve it (PRD F13): Algebra and Desmos tabs, opening on the one tagged "faster here".
 *  Shown only after the key is revealed; the steps are server-built, sanitizer-checked HTML. */
export default function SolutionTabs({ solutions }: { solutions: Solution[] }) {
  const list = orderedSolutions(solutions);
  const [open, setOpen] = useState<SolutionPath | null>(() => defaultPath(list));
  const id = useId();
  if (!list.length) return null;
  const current = list.find((s) => s.path === open) ?? list[0];

  function onKey(e: React.KeyboardEvent) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const i = list.findIndex((s) => s.path === current.path);
    const next = list[(i + (e.key === "ArrowRight" ? 1 : list.length - 1)) % list.length];
    setOpen(next.path);
    document.getElementById(`${id}-${next.path}`)?.focus();
  }

  return (
    <div className="solutions">
      <span className="kind">Two ways to solve it</span>
      <div className="seg" role="tablist" aria-label="Solution method" onKeyDown={onKey}>
        {list.map((s) => (
          <button key={s.path} id={`${id}-${s.path}`} role="tab" aria-selected={s.path === current.path}
            aria-controls={`${id}-panel`} tabIndex={s.path === current.path ? 0 : -1}
            onClick={() => setOpen(s.path)}>
            {PATH_LABEL[s.path]}{s.faster && <span className="faster-tag">faster here</span>}
          </button>
        ))}
      </div>
      <ol className="card" id={`${id}-panel`} role="tabpanel" aria-labelledby={`${id}-${current.path}`}>
        {current.steps.map((step, i) => <li key={i}><Html html={step} /></li>)}
      </ol>
    </div>
  );
}
