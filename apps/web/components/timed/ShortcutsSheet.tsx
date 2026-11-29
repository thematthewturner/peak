import type { RefObject } from "react";
import { KEYMAP } from "@/lib/timed/keys";
import { Icon } from "./art";
import { useFocusLayer } from "./useFocusLayer";

export default function ShortcutsSheet({ math, opener, onClose }: {
  math: boolean;
  opener: RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  const layer = useFocusLayer(opener, "tr-shortcuts-trigger", "button");
  // Desmos (⇧D) and the reference sheet (R) are Math-only, as on test day.
  const bindings = math ? KEYMAP : KEYMAP.filter(binding => !binding.keys.includes("⇧") && !binding.keys.includes("R"));
  const groups = [...new Set(bindings.map(binding => binding.group))];
  return (
    <section {...layer} className="tr-popover tr-legend" id="tr-legend" role="dialog" aria-modal="true"
      aria-labelledby="tr-legend-title" tabIndex={-1}>
      <header className="tr-pop__head">
        <h2 className="tr-pop__title" id="tr-legend-title">Keyboard</h2>
        <button className="tr-icon-btn" type="button" aria-label="Close keyboard list" onClick={onClose}><Icon name="close" /></button>
      </header>
      <div className="tr-legend__cols">
        {groups.map(group => <section className="tr-legend__group" key={group}>
          <h3>{group}</h3>
          <dl>{bindings.filter(binding => binding.group === group).map(binding => (
            <div className="tr-legend__row" key={binding.label}>
              <dt aria-label={binding.spoken ?? binding.keys.join(" ")}>
                {binding.keys.map(key => <kbd aria-hidden="true" key={key}>{key}</kbd>)}
              </dt>
              <dd>{binding.label}</dd>
            </div>
          ))}</dl>
        </section>)}
      </div>
      <p className="tr-legend__note">{math && "Plain D picks choice D, so Desmos lives on ⇧D. "}In the question menu, arrows move and Enter jumps.</p>
    </section>
  );
}
