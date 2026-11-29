import type { RefObject } from "react";
import { Icon } from "./art";
import { useFocusLayer } from "./useFocusLayer";

const FRAC = (n: number, d: number) => `<span class="tr-frac"><span>${n}</span><span>${d}</span></span>`;

// Figures are drawn on a 120 × 72 grid in currentColor so they follow the theme.
const FIG = {
  circle: '<circle cx="60" cy="36" r="27"/><path d="M60 36h27"/><circle class="tr-dot" cx="60" cy="36" r="1.7"/><text x="71" y="32">r</text>',
  rectangle: '<rect x="28" y="14" width="64" height="40" rx="1.5"/><text x="58" y="67">ℓ</text><text x="97" y="38">w</text>',
  triangle: '<path d="M18 56H102L74 12Z"/><path class="tr-dash" d="M74 12V56"/><path d="M68 56v-6h6"/><text x="78" y="38">h</text><text x="57" y="68">b</text>',
  pythagorean: '<path d="M30 58H94L30 14Z"/><path d="M30 51h7v7"/><text x="20" y="40">a</text><text x="60" y="69">b</text><text x="66" y="32">c</text>',
  special3060: '<path d="M30 58V16L104 58Z"/><path d="M30 51h7v7"/><text x="19" y="41">x</text><text x="57" y="69">x√3</text><text x="70" y="33">2x</text><text class="tr-ang" x="33" y="31">60°</text><text class="tr-ang" x="78" y="55">30°</text>',
  special45: '<path d="M34 58V14L78 58Z"/><path d="M34 51h7v7"/><text x="23" y="40">s</text><text x="53" y="69">s</text><text x="60" y="33">s√2</text><text class="tr-ang" x="36" y="33">45°</text><text class="tr-ang" x="58" y="55">45°</text>',
  box: '<path d="M22 28H76V60H22Z"/><path d="M22 28L40 14H94L76 28M94 14V46L76 60"/><path class="tr-dash" d="M40 14V46H94M40 46L22 60"/><text x="46" y="70">ℓ</text><text x="88" y="62">w</text><text x="12" y="47">h</text>',
  cylinder: '<ellipse cx="60" cy="16" rx="26" ry="7"/><path d="M34 16V56M86 16V56"/><path d="M34 56A26 7 0 0 0 86 56"/><path class="tr-dash" d="M34 56A26 7 0 0 1 86 56"/><path d="M60 16H86"/><circle class="tr-dot" cx="60" cy="16" r="1.5"/><text x="90" y="17">r</text><text x="24" y="40">h</text>',
  sphere: '<circle cx="60" cy="36" r="27"/><path d="M33 36A27 7 0 0 0 87 36"/><path class="tr-dash" d="M33 36A27 7 0 0 1 87 36"/><path d="M60 36L79 17"/><circle class="tr-dot" cx="60" cy="36" r="1.6"/><text x="62" y="25">r</text>',
  cone: '<path d="M34 56L60 8L86 56"/><path d="M34 56A26 9 0 0 0 86 56"/><path class="tr-dash" d="M34 56A26 9 0 0 1 86 56M60 8V56"/><path d="M60 56H86"/><path d="M60 51h5v5"/><text x="52" y="37">h</text><text x="72" y="54">r</text>',
  pyramid: '<path d="M26 58H78L96 44M26 58L61 10L78 58M61 10L96 44"/><path class="tr-dash" d="M26 58L44 44H96M44 44L61 10M61 10V51"/><text x="48" y="69">ℓ</text><text x="90" y="57">w</text><text x="64" y="38">h</text>',
};

const REFERENCE: {
  name: string;
  figs: { k: keyof typeof FIG; caption?: string }[];
  formulas: string[];
  spoken: string;
  wide?: boolean;
}[] = [
  { name: 'Circle', figs: [{ k: 'circle' }], formulas: ['<i>A</i> = π<i>r</i><sup>2</sup>', '<i>C</i> = 2π<i>r</i>'],
    spoken: 'Radius r. Area A equals pi r squared. Circumference C equals 2 pi r.' },
  { name: 'Rectangle', figs: [{ k: 'rectangle' }], formulas: ['<i>A</i> = ℓ<i>w</i>'],
    spoken: 'Length l, width w. Area A equals l times w.' },
  { name: 'Triangle', figs: [{ k: 'triangle' }], formulas: [`<i>A</i> = ${FRAC(1, 2)}<i>bh</i>`],
    spoken: 'Base b, height h. Area A equals one half b h.' },
  { name: 'Pythagorean theorem', figs: [{ k: 'pythagorean' }], formulas: ['<i>c</i><sup>2</sup> = <i>a</i><sup>2</sup> + <i>b</i><sup>2</sup>'],
    spoken: 'Right triangle with legs a and b and hypotenuse c. c squared equals a squared plus b squared.' },
  { name: 'Special right triangles', wide: true,
    figs: [{ k: 'special3060', caption: '30°–60°–90°' }, { k: 'special45', caption: '45°–45°–90°' }], formulas: [],
    spoken: '30, 60, 90 triangle: sides x, x root 3, and 2 x. 45, 45, 90 triangle: sides s, s, and s root 2.' },
  { name: 'Rectangular box', figs: [{ k: 'box' }], formulas: ['<i>V</i> = ℓ<i>wh</i>'],
    spoken: 'Volume V equals length times width times height.' },
  { name: 'Cylinder', figs: [{ k: 'cylinder' }], formulas: ['<i>V</i> = π<i>r</i><sup>2</sup><i>h</i>'],
    spoken: 'Volume V equals pi r squared h.' },
  { name: 'Sphere', figs: [{ k: 'sphere' }], formulas: [`<i>V</i> = ${FRAC(4, 3)}π<i>r</i><sup>3</sup>`],
    spoken: 'Volume V equals four thirds pi r cubed.' },
  { name: 'Cone', figs: [{ k: 'cone' }], formulas: [`<i>V</i> = ${FRAC(1, 3)}π<i>r</i><sup>2</sup><i>h</i>`],
    spoken: 'Volume V equals one third pi r squared h.' },
  { name: 'Pyramid', figs: [{ k: 'pyramid' }], formulas: [`<i>V</i> = ${FRAC(1, 3)}ℓ<i>wh</i>`],
    spoken: 'Volume V equals one third l w h.' },
];


export default function ReferenceSheet({ opener, inert, onClose }: {
  opener: RefObject<HTMLElement | null>;
  inert: boolean;
  onClose: () => void;
}) {
  const layer = useFocusLayer(opener, "tr-ref-toggle", ".tr-refsheet__body");
  return (
    <aside {...layer} className="tr-refsheet" id="tr-refsheet" role="dialog" aria-modal="false"
      aria-labelledby="tr-ref-title" tabIndex={-1} inert={inert}>
      <header className="tr-refsheet__head">
        <div>
          <h2 className="tr-refsheet__title" id="tr-ref-title">Reference</h2>
          <p className="tr-pop__sub">The same formulas you get on test day.</p>
        </div>
        <button className="tr-icon-btn" type="button" aria-label="Close reference sheet" onClick={onClose}><Icon name="close" /></button>
      </header>
      <div className="tr-refsheet__body" data-timed-scroll tabIndex={0}>
        <div className="tr-refgrid">
          {REFERENCE.map(card => (
            <section className={card.wide ? "tr-ref tr-ref--wide" : "tr-ref"} key={card.name}>
              <h3 className="tr-ref__name">{card.name}</h3>
              <div className="tr-ref__figs">
                {card.figs.map(figure => <figure key={figure.k} aria-hidden="true">
                  <svg className="tr-fig" viewBox="0 0 120 72" focusable="false"
                    dangerouslySetInnerHTML={{ __html: FIG[figure.k] }} />
                  {figure.caption && <figcaption>{figure.caption}</figcaption>}
                </figure>)}
              </div>
              {card.formulas.map(formula => <p className="tr-ref__formula" key={formula} aria-hidden="true"
                dangerouslySetInnerHTML={{ __html: formula }} />)}
              <p className="tr-sr-only">{card.spoken}</p>
            </section>
          ))}
          <section className="tr-ref">
            <h3 className="tr-ref__name">Angles and arcs</h3>
            <p className="tr-fact"><span className="tr-fact__num">360°</span><span>in a circle<br /><span className="tr-fact__aside">that’s 2π radians</span></span></p>
            <p className="tr-fact"><span className="tr-fact__num">180°</span><span>in a triangle</span></p>
          </section>
        </div>
      </div>
    </aside>
  );
}
