import { useState, type KeyboardEvent, type RefObject } from "react";
import { hasAnswer, nextFlagged, type RunnerState } from "@/lib/timed/store";
import { Icon } from "./art";
import { useFocusLayer } from "./useFocusLayer";

export default function QuestionMenu({ state, label, answered, flagged, opener, onClose, onGo }: {
  state: RunnerState;
  label: string;
  answered: number;
  flagged: number;
  opener: RefObject<HTMLElement | null>;
  onClose: () => void;
  onGo: (index: number) => void;
}) {
  const [focused, setFocused] = useState(state.current);
  const layer = useFocusLayer(opener, "tr-qmenu-trigger", '[aria-current="step"]');
  const next = nextFlagged(state);
  const total = state.items.length;

  function onGridKey(event: KeyboardEvent<HTMLOListElement>) {
    const tile = (event.target as HTMLElement).closest<HTMLButtonElement>("[data-question-index]");
    if (!tile) return;
    const index = Number(tile.dataset.questionIndex);
    const columns = getComputedStyle(event.currentTarget).gridTemplateColumns.split(" ").length;
    const offsets: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: columns, ArrowUp: -columns };
    let destination = event.key === "Home" ? 0 : event.key === "End" ? total - 1 : index + offsets[event.key];
    if (!Number.isFinite(destination)) return;
    event.preventDefault();
    destination = Math.max(0, Math.min(total - 1, destination));
    event.currentTarget.querySelector<HTMLButtonElement>(`[data-question-index="${destination}"]`)?.focus();
  }

  return (
    <section {...layer} className="tr-popover tr-qmenu" id="tr-qmenu" role="dialog" aria-modal="true"
      aria-labelledby="tr-qmenu-title" tabIndex={-1}>
      <header className="tr-pop__head">
        <h2 className="tr-pop__title" id="tr-qmenu-title">Questions <span className="tr-pop__sub">{label}</span></h2>
        <button className="tr-icon-btn" type="button" aria-label="Close question menu" onClick={onClose}><Icon name="close" /></button>
      </header>
      <ul className="tr-qlegend" aria-label="Key">
        <li><span className="tr-mini tr-mini--current" aria-hidden="true" />Current</li>
        <li><span className="tr-mini" aria-hidden="true" />Unanswered</li>
        <li><span className="tr-mini tr-mini--answered" aria-hidden="true" />Answered</li>
        <li><Icon name="flag" className="tr-mini tr-mini--flag" />Flagged for review</li>
      </ul>
      <p className="tr-sr-only" id="tr-qgrid-hint">Arrow keys move between questions. Enter goes there.</p>
      <ol className="tr-qgrid" aria-describedby="tr-qgrid-hint" onKeyDown={onGridKey}>
        {state.items.map((id, index) => {
          const response = state.responses[id];
          const filled = hasAnswer(response);
          const current = index === state.current;
          return (
            <li key={id}><button className="tr-tile" type="button" data-question-index={index} tabIndex={focused === index ? 0 : -1}
              data-answered={filled || undefined} data-flagged={response.flagged || undefined}
              data-current={current || undefined} aria-current={current ? "step" : undefined}
              aria-label={`Question ${index + 1}${current ? ", current" : ""}, ${filled ? "answered" : "unanswered"}${response.flagged ? ", flagged for review" : ""}`}
              onFocus={() => setFocused(index)} onClick={() => onGo(index)}>
              {index + 1}<span className="tr-tile__flag" aria-hidden="true"><Icon name="flag" /></span>
            </button></li>
          );
        })}
      </ol>
      <footer className="tr-pop__foot">
        <p className="tr-qmenu__counts"><strong>{answered}</strong> answered · <strong>{total - answered}</strong> to go · <strong>{flagged}</strong> flagged</p>
        <button className="tr-btn tr-btn--text tr-btn--sm" type="button" aria-disabled={next === null}
          onClick={() => { if (next !== null) onGo(next); }}>
          {next === null ? "No other flags" : `Next flagged: ${next + 1} →`}
        </button>
      </footer>
    </section>
  );
}
