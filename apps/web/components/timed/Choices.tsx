import { Html } from "@/components/Solved";
import type { Letter, RunnerAction } from "@/lib/timed/store";
import type { TimedResponse } from "@/lib/types";
import { Icon } from "./art";

const LETTERS = ["A", "B", "C", "D"] as const;

export function QuestionTools({ number, flagged, seenBefore, eliminator, multipleChoice, act }: {
  number: number;
  flagged: boolean;
  seenBefore: boolean;
  eliminator: boolean;
  multipleChoice: boolean;
  act: (action: RunnerAction) => void;
}) {
  return (
    <div className="tr-qbar">
      <h1 className="tr-qnum" id="tr-question-heading"><span className="tr-sr-only">Question </span>{number}</h1>
      <button className="tr-pill-btn tr-flag" type="button" aria-pressed={flagged} aria-keyshortcuts="F"
        onClick={() => act({ type: "TOGGLE_FLAG" })}>
        <Icon name="flag" />Flag for review<kbd className="tr-k" aria-hidden="true">F</kbd>
      </button>
      {seenBefore && <span className="tr-stem__note tr-seen">Seen before</span>}
      <span className="tr-qbar__spacer" />
      {multipleChoice && <button className="tr-pill-btn tr-elim" id="tr-elim" type="button"
        aria-pressed={eliminator} aria-keyshortcuts="E" onClick={() => act({ type: "TOGGLE_ELIMINATOR" })}>
        <span className="tr-abc" aria-hidden="true">ABC</span>Eliminate<kbd className="tr-k" aria-hidden="true">E</kbd>
      </button>}
    </div>
  );
}

export default function Choices({ choices, response, eliminator, select, strike }: {
  choices: Record<string, string> | null;
  response: TimedResponse;
  eliminator: boolean;
  select: (letter: Letter) => void;
  strike: (letter: Letter) => void;
}) {
  return (
    <fieldset className="tr-choices">
      <legend className="tr-sr-only">Answer choices</legend>
      {LETTERS.filter(letter => choices?.[letter] !== undefined).map(letter => {
        const crossedOut = eliminator && response.eliminated.includes(letter);
        const id = `tr-answer-${letter}`;
        return (
          <div className="tr-choice-row" key={letter}>
            <div className="tr-choice" data-selected={response.answer === letter || undefined} data-struck={crossedOut || undefined}>
              <input id={id} className="tr-sr-only" type="radio" name="timed-answer" value={letter}
                checked={response.answer === letter} aria-labelledby={`${id}-letter ${id}-text`}
                aria-keyshortcuts={letter} onChange={() => select(letter)} />
              <span className="tr-choice__letter" id={`${id}-letter`}>{letter}</span>
              <div className="tr-choice__text tr-content" id={`${id}-text`}>
                <Html html={choices?.[letter]} />
                {crossedOut && <span className="tr-sr-only">Crossed out</span>}
              </div>
              <label className="tr-choice__hit" htmlFor={id} />
            </div>
            {eliminator && <button className="tr-strike" type="button" data-struck={crossedOut || undefined}
              aria-keyshortcuts={`Alt+${letter}`} aria-label={crossedOut ? `Undo cross-out of choice ${letter}` : `Cross out choice ${letter}`}
              onClick={() => strike(letter)}>
              <span className="tr-strike__glyph" aria-hidden="true">{letter}</span><span className="tr-strike__undo" aria-hidden="true">Undo</span>
            </button>}
          </div>
        );
      })}
    </fieldset>
  );
}
