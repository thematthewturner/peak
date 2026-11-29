import { FIVE_MINUTES, formatClock } from "@/lib/timed/clock";
import { Icon } from "./art";

export default function Timer({ remaining, hidden, alert, toggle, acknowledge }: {
  remaining: number;
  hidden: boolean;
  alert: boolean;
  toggle: () => void;
  acknowledge: () => void;
}) {
  return (
    <div className="tr-timer" data-low={remaining <= FIVE_MINUTES || undefined}>
      <Icon name="clock" className="tr-timer__clock" />
      <div className="tr-timer__readout" role="timer" aria-live="off">
        <span className="tr-sr-only">Time remaining: </span>
        {hidden ? <span className="tr-timer__hidden">Hidden</span>
          : <span className="tr-timer__digits">{formatClock(remaining)}</span>}
      </div>
      {alert && <p className="tr-timer__msg" aria-hidden="true">
        <strong>5 minutes left.</strong><span className="tr-timer__msg-extra">Leave no blanks; guesses are free.</span>
      </p>}
      <button className="tr-timer__btn" type="button"
        aria-label={alert ? undefined : hidden ? "Show timer" : "Hide timer"}
        aria-keyshortcuts={alert ? undefined : "T"} onClick={alert ? acknowledge : toggle}>
        {alert ? "OK" : hidden ? "Show" : "Hide"}
      </button>
      <span className="tr-sr-only" role="status" aria-live="polite" aria-atomic="true">
        {alert ? "5 minutes left. Leave no blanks; guesses are free." : remaining === 0 ? "Time is up." : ""}
      </span>
    </div>
  );
}
