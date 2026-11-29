import type { RunnerState } from "@/lib/timed/store";
import { hasAnswer } from "@/lib/timed/store";
import { Icon } from "./art";

export default function BottomBar({ state, answered, flagged, notSaved, inert, onMenu, onShortcuts, onBack, onNext }: {
  state: RunnerState;
  answered: number;
  flagged: number;
  notSaved: boolean;
  inert: boolean;
  onMenu: (opener: HTMLButtonElement) => void;
  onShortcuts: (opener: HTMLButtonElement) => void;
  onBack: () => void;
  onNext: (opener: HTMLButtonElement) => void;
}) {
  const total = state.items.length;
  return (
    <footer className="tr-bottombar" inert={inert}>
      <div className="tr-bottombar__lead">
        <button className="tr-btn tr-btn--ghost tr-btn--sm" id="tr-shortcuts-trigger" type="button" aria-haspopup="dialog"
          aria-label="Shortcuts" aria-expanded={state.popover === "legend"} aria-controls={state.popover === "legend" ? "tr-legend" : undefined}
          aria-keyshortcuts="?" onClick={event => onShortcuts(event.currentTarget)}>
          <Icon name="keyboard" /><span className="tr-legend-toggle__label">Shortcuts</span><kbd className="tr-k" aria-hidden="true">?</kbd>
        </button>
        <span className="tr-save-status" role="status">{notSaved ? "Not saved yet, will retry" : ""}</span>
      </div>

      <button className="tr-progress" type="button" aria-haspopup="dialog"
        aria-expanded={state.popover === "menu"} aria-controls={state.popover === "menu" ? "tr-qmenu" : undefined}
        aria-label={`Question menu. ${answered} of ${total} answered, ${flagged} flagged.`} onClick={event => onMenu(event.currentTarget)}>
        <span className="tr-progress__track" aria-hidden="true">
          {state.items.map((id, index) => <span className="tr-seg" key={id}
            data-answered={hasAnswer(state.responses[id]) || undefined} data-flagged={state.responses[id].flagged || undefined}
            data-current={index === state.current || undefined} />)}
        </span>
        <span className="tr-progress__caption">{answered} of {total} answered · {flagged} flagged</span>
      </button>

      <nav className="tr-nav" aria-label="Question navigation">
        <button className="tr-btn tr-btn--secondary" type="button" aria-disabled={state.current === 0}
          aria-keyshortcuts="ArrowLeft" onClick={onBack}><Icon name="arrowLeft" />Back</button>
        <button className="tr-btn tr-btn--primary" id="tr-next" type="button" aria-keyshortcuts="ArrowRight"
          aria-haspopup={state.current >= total - 1 ? "dialog" : undefined} onClick={event => onNext(event.currentTarget)}>
          <span>Next</span><Icon name="arrowRight" />
        </button>
      </nav>
    </footer>
  );
}
