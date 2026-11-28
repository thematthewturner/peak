import type { RefObject } from "react";
import { hasAnswer, type RunnerState } from "@/lib/timed/store";
import { Icon } from "./art";
import { useFocusLayer } from "./useFocusLayer";

export default function FinishDialog({ state, expired, busy, retrying, opener, onClose, onGo, onSubmit }: {
  state: RunnerState;
  expired: boolean;
  busy: boolean;
  retrying: boolean;
  opener: RefObject<HTMLElement | null>;
  onClose: () => void;
  onGo: (index: number) => void;
  onSubmit: () => void;
}) {
  const layer = useFocusLayer(opener, "tr-next", "#tr-finish-title");
  const blanks = state.items.flatMap((id, index) => hasAnswer(state.responses[id]) ? [] : [index]);
  const locked = expired || busy;
  return (
    <section {...layer} className="tr-popover tr-finish" role="dialog" aria-modal="true"
      aria-labelledby="tr-finish-title" tabIndex={-1}>
      <header className="tr-pop__head">
        <h2 className="tr-pop__title" id="tr-finish-title" tabIndex={-1}>Finish module</h2>
        {!expired && <button className="tr-icon-btn" type="button" aria-disabled={busy}
          aria-label="Close finish step" onClick={onClose}><Icon name="close" /></button>}
      </header>
      {expired ? (
        <div className="tr-finish__body"><p role="status">{retrying ? "Couldn’t submit yet. Retrying…" : "Time is up. Submitting your answers…"}</p></div>
      ) : (
        <>
          <div className="tr-finish__body">
            {blanks.length > 0 ? <>
              <p>{blanks.length === 1 ? "One question is blank." : `${blanks.length} questions are blank.`} There’s no penalty for a wrong answer, so a guess costs nothing.</p>
              <ul className="tr-finish__blanks" aria-label="Blank questions">
                {blanks.map(index => <li key={index}>
                  <a href="#tr-question-heading" aria-disabled={locked} onClick={event => {
                    event.preventDefault();
                    if (!locked) onGo(index);
                  }}>Question {index + 1}</a>
                </li>)}
              </ul>
            </> : <p>All questions are answered. Ready to submit?</p>}
            <p className="tr-entry-error" role="status" hidden={!retrying}>Couldn’t submit yet. Try again.</p>
          </div>
          <footer className="tr-pop__foot tr-finish__actions">
            <button className="tr-btn tr-btn--secondary" type="button" aria-disabled={busy} onClick={onClose}>Keep working</button>
            <button className="tr-btn tr-btn--primary" type="button" aria-disabled={busy} onClick={onSubmit}>
              {busy ? "Submitting…" : "Submit module"}
            </button>
          </footer>
        </>
      )}
    </section>
  );
}
