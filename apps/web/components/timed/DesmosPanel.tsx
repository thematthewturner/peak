import { useEffect, useRef, useState, type PointerEvent } from "react";
import { DESMOS } from "@/lib/timed/store";
import { Icon } from "./art";

// College Board's own Desmos, exactly the calculator she gets on test day. It's Desmos's public page, so it needs
// no API key, shows no trial badge and never expires; it does need the internet, like the real test's calculator.
const SAT_CALCULATOR = "https://www.desmos.com/testing/collegeboard/graphing";

export default function DesmosPanel({ width, maxWidth, onResize, onClose, onDrag }: {
  width: number;
  maxWidth: number;
  onResize: (width: number) => void;
  onClose: () => void;
  onDrag: (dragging: boolean) => void;
}) {
  const drag = useRef<{ pointer: number; left: number } | null>(null);
  const [online, setOnline] = useState(true);
  // Once the calculator has loaded it stays mounted, so a brief network drop never wipes her graph mid-module.
  const [loaded, setLoaded] = useState(false);
  const [frameKey, setFrameKey] = useState(0);
  const reload = () => { setLoaded(false); setFrameKey(k => k + 1); };

  useEffect(() => {
    const sync = () => setOnline(navigator.onLine);
    sync();
    window.addEventListener("online", sync);
    window.addEventListener("offline", sync);
    return () => {
      window.removeEventListener("online", sync);
      window.removeEventListener("offline", sync);
    };
  }, []);

  function startResize(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    const stage = event.currentTarget.parentElement;
    if (!stage) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { pointer: event.pointerId, left: stage.getBoundingClientRect().left };
    onDrag(true);
  }

  return (
    <>
      <aside className="tr-desmos" id="tr-desmos" aria-labelledby="tr-desmos-title">
        <div className="tr-desmos__head">
          <Icon name="graph" />
          <h2 className="tr-desmos__title" id="tr-desmos-title">Desmos graphing calculator</h2>
          <button className="tr-desmos__reload" type="button" onClick={reload}
            title="Reload the calculator if it didn't load (your graph is cleared)">Reload</button>
          <button className="tr-icon-btn" type="button" aria-label="Collapse calculator" title="Collapse (⇧D)"
            onClick={onClose}><Icon name="collapse" /></button>
        </div>
        <div className="tr-desmos__embed">
          {(online || loaded) && <iframe key={frameKey} className="tr-desmos__frame" src={SAT_CALCULATOR}
            title="Desmos graphing calculator, College Board version" allow="clipboard-read; clipboard-write"
            referrerPolicy="no-referrer" onLoad={() => setLoaded(true)} />}
          {!online && (loaded
            ? <p className="tr-desmos__offline" role="status">Offline. Your graph is still here; Desmos reconnects on its own.</p>
            : <div className="tr-desmos__fallback">
              <p>Desmos needs the internet. Reconnect and it opens here, the same calculator as on test day.</p>
            </div>)}
        </div>
      </aside>
      <div className="tr-resizer" role="separator" tabIndex={0} aria-orientation="vertical" aria-controls="tr-desmos"
        aria-label="Resize calculator" aria-valuemin={DESMOS.min} aria-valuemax={maxWidth}
        aria-valuenow={width} aria-valuetext={`${width} pixels wide`}
        onPointerDown={startResize}
        onPointerMove={event => {
          if (drag.current?.pointer === event.pointerId) onResize(event.clientX - drag.current.left);
        }}
        onLostPointerCapture={() => { drag.current = null; onDrag(false); }}
        onDoubleClick={() => onResize(DESMOS.initial)}
        onKeyDown={event => {
          const step = event.shiftKey ? DESMOS.step * 3 : DESMOS.step;
          const widths: Record<string, number> = {
            ArrowLeft: width - step, ArrowRight: width + step, Home: DESMOS.min, End: maxWidth,
          };
          const size = widths[event.key];
          if (size === undefined) return;
          event.preventDefault();
          onResize(size);
        }}>
        <span className="tr-resizer__grip" aria-hidden="true" />
      </div>
    </>
  );
}
