const ICONS = {
  mark: '<path d="M2 16 8 6l3.5 5.5 2-3L18 16"/><path d="M6.1 9.3l1.3 1 1.2-1 1 .9"/>',
  clock: '<circle cx="10" cy="11" r="6.5"/><path d="M10 7.8V11l2.2 1.4M8.2 2.6h3.6"/>',
  chevronDown: '<path d="m6 8 4 4 4-4"/>',
  graph: '<path d="M3.5 3v13.5H17"/><path d="M5.5 14.5c1.9-5.6 3.9-8.6 6.1-8.6 1.9 0 2.7 2.3 4.9 2.3"/>',
  reference: '<path d="M4 3.5V16h12.5Z"/><path d="M4 12.4h3.6V16"/>',
  flag: '<path d="M5 17.5V3"/><path class="tr-fill" d="M5 3.6h9.4l-2.1 3.6 2.1 3.6H5"/>',
  arrowLeft: '<path d="M16 10H4.5M9 5.5 4.5 10 9 14.5"/>',
  arrowRight: '<path d="M4 10h11.5M11 5.5l4.5 4.5-4.5 4.5"/>',
  close: '<path d="m5.5 5.5 9 9m0-9-9 9"/>',
  collapse: '<rect x="3" y="4" width="14" height="12" rx="2"/><path d="M8 4v12M13.2 8l-2 2 2 2"/>',
  keyboard: '<rect x="2.5" y="5" width="15" height="10" rx="2"/><path d="M5.5 8h1M9.5 8h1M13.5 8h1M6.5 12h7"/>',
};

export function Icon({ name, className = "" }: { name: keyof typeof ICONS; className?: string }) {
  return (
    <span className={`tr-i ${className}`} aria-hidden="true">
      <svg className="tr-ico" viewBox="0 0 20 20" focusable="false"
        dangerouslySetInnerHTML={{ __html: ICONS[name] }} />
    </span>
  );
}

// Peak’s contour motif from the runner reference.
function buildContour(): string {
  const f = (value: number) => value.toFixed(1);
  const smooth = (pts: [number, number][]) => {
    const n = pts.length;
    let d = `M${f(pts[0][0])} ${f(pts[0][1])}`;
    for (let i = 0; i < n; i++) {
      const [p0, p1, p2, p3] = [pts[(i - 1 + n) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]];
      d += `C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} ${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`;
    }
    return d + 'Z';
  };
  let d = '';
  for (let k = 1; k <= 11; k++) {
    const base = 8 + k * 30, cx = 560 - k * 6, cy = 430 - k * 3;
    const pts: [number, number][] = [];
    for (let i = 0; i < 36; i++) {
      const t = (i / 36) * Math.PI * 2;
      const w = 1 + 0.11 * Math.sin(3 * t + k * 0.2) + 0.06 * Math.sin(5 * t - k * 0.3) + 0.035 * Math.cos(7 * t + k * 0.4);
      pts.push([cx + Math.cos(t) * base * w * 1.3, cy + Math.sin(t) * base * w]);
    }
    d += smooth(pts);
  }
  return d;
}


const contour = buildContour();

export function Contour() {
  return <svg className="tr-contour" viewBox="0 0 640 460" aria-hidden="true" focusable="false"><path d={contour} /></svg>;
}
