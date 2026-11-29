import { useEffect, useRef, useState, type PointerEvent } from "react";
import { DESMOS } from "@/lib/timed/store";
import { Icon } from "./art";

const API_KEY = process.env.NEXT_PUBLIC_DESMOS_API_KEY;
const SAT_CALCULATOR = "https://www.desmos.com/testing/cb-digital-sat/graphing";
const SAT_OPTIONS = { images: false, folders: false, notes: false, defaultLogModeRegressions: true };

type DesmosApi = {
  GraphingCalculator: (element: HTMLElement, options: typeof SAT_OPTIONS & { invertedColors: boolean }) => {
    destroy: () => void;
    updateSettings: (settings: { invertedColors: boolean }) => void;
  };
};

let script: Promise<DesmosApi> | undefined;
function loadDesmos(key: string): Promise<DesmosApi> {
  script ??= new Promise((resolve, reject) => {
    const element = document.createElement("script");
    element.async = true;
    element.src = `https://www.desmos.com/api/v1.11/calculator.js?apiKey=${encodeURIComponent(key)}`;
    element.onload = () => {
      const { Desmos } = window as Window & { Desmos?: DesmosApi };
      if (Desmos) resolve(Desmos);
      else reject(new Error("Desmos did not load"));
    };
    element.onerror = () => reject(new Error("Desmos did not load"));
    document.head.append(element);
  });
  return script;
}

export default function DesmosPanel({ width, maxWidth, onResize, onClose, onDrag }: {
  width: number;
  maxWidth: number;
  onResize: (width: number) => void;
  onClose: () => void;
  onDrag: (dragging: boolean) => void;
}) {
  const mount = useRef<HTMLDivElement>(null);
  const drag = useRef<{ pointer: number; left: number } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!API_KEY) return;
    const target = mount.current;
    let cancelled = false;
    let cleanUp: (() => void) | undefined;
    void loadDesmos(API_KEY).then(({ GraphingCalculator }) => {
      if (cancelled || !target) return;
      const scheme = window.matchMedia("(prefers-color-scheme: dark)");
      const calculator = GraphingCalculator(target, { ...SAT_OPTIONS, invertedColors: scheme.matches });
      const syncTheme = () => calculator.updateSettings({ invertedColors: scheme.matches });
      scheme.addEventListener("change", syncTheme);
      cleanUp = () => {
        scheme.removeEventListener("change", syncTheme);
        calculator.destroy();
      };
    }).catch(() => { if (!cancelled) setFailed(true); });
    return () => {
      cancelled = true;
      cleanUp?.();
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
          <button className="tr-icon-btn" type="button" aria-label="Collapse calculator" title="Collapse (⇧D)"
            onClick={onClose}><Icon name="collapse" /></button>
        </div>
        <div className="tr-desmos__embed">
          {API_KEY && !failed ? <div className="tr-desmos__mount" data-capture-keys ref={mount} />
            : <div className="tr-desmos__fallback">
              <p>The SAT graphing calculator opens in a new tab.</p>
              <button className="tr-btn tr-btn--primary" type="button"
                onClick={() => window.open(SAT_CALCULATOR, "_blank", "noopener")}>Open Desmos</button>
            </div>}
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
