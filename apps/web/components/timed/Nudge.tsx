import { nudgeCopy, type RunnerState } from "@/lib/timed/store";

export default function Nudge({ state, moveOn, stay }: {
  state: RunnerState;
  moveOn: () => void;
  stay: () => void;
}) {
  const shown = state.nudges[state.items[state.current]] === "shown";
  const copy = shown ? nudgeCopy(state) : null;
  return (
    <>
      <span className="tr-sr-only" role="status">{copy ? `${copy.lead} ${copy.body}` : ""}</span>
      {copy && <section className="tr-nudge" aria-labelledby="tr-nudge-title">
        <h2 className="tr-eyebrow" id="tr-nudge-title">Pacing</h2>
        <p className="tr-nudge__text"><strong>{copy.lead}</strong> {copy.body}</p>
        <div className="tr-nudge__actions">
          <button className="tr-btn tr-btn--secondary tr-btn--sm" type="button" onClick={moveOn}>{copy.action}</button>
          <button className="tr-btn tr-btn--text tr-btn--sm" type="button" onClick={stay}>{copy.stay}</button>
        </div>
      </section>}
    </>
  );
}
