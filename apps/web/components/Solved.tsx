"use client";
import SolutionTabs from "@/components/SolutionTabs";
import type { Solved as SolvedItem } from "@/lib/types";

/** Items imported before the sanitizer kept classes show a blank as `______</span><span>blank</span>`; hide that word visually. */
export function fixBlanks(html: string): string {
  return html.replace(/(_{3,}<\/span>)<span>blank<\/span>/g, '$1<span class="sr-only">blank</span>');
}

export function Html({ html, className = "" }: { html: string | null | undefined; className?: string }) {
  // Item HTML is sanitized to an allowlist when it is imported; this renders that safe subset.
  return html ? <div className={`html ${className}`} dangerouslySetInnerHTML={{ __html: fixBlanks(html) }} /> : null;
}

export function ItemFigures({ figures, className }: { figures: string[]; className?: string }) {
  return figures.map((figure, index) => figure.trimStart().startsWith("<")
    ? <Html key={index} html={figure} className={className} />
    // Figure sources are bank assets with their own dimensions.
    // eslint-disable-next-line @next/next/no-img-element
    : <div key={index} className={className ? `html ${className}` : "html"}><img src={figure} alt={`Figure ${index + 1}`} /></div>);
}

/** A worked example: the question with its answer marked and the official explanation. */
export default function Solved({ item, compact = false }: { item: SolvedItem; compact?: boolean }) {
  return (
    <div className={`solved ${compact ? "compact" : ""}`}>
      {item.passage && <Html html={item.passage} className="passage" />}
      <Html html={item.stem} className="stem" />
      {item.format === "mc" && item.choices ? (
        <div className="choices">
          {Object.entries(item.choices).map(([L, h]) => (
            <div key={L} className={`choice static ${item.key.includes(L) ? "right" : "dim"}`}><span className="L">{L}</span><Html html={h} /></div>
          ))}
        </div>
      ) : <p className="answer-line">Answer: <b>{item.key.join(" or ")}</b></p>}
      {item.rationale && (
        <div className="card explain"><span className="kind">How it&apos;s solved</span><Html html={item.rationale} /></div>
      )}
      {item.solutions && <SolutionTabs solutions={item.solutions} />}
    </div>
  );
}
