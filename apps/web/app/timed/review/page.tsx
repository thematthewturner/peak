"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import QuestionCard from "@/components/QuestionCard";
import Shell from "@/components/Shell";
import SolutionTabs from "@/components/SolutionTabs";
import { Html } from "@/components/Solved";
import { Icon } from "@/components/timed/art";
import { timedModulePath, timedRunHref } from "@/components/timed/useTimedSaver";
import type { Api } from "@/lib/api";
import { capitalize, DOMAIN } from "@/lib/format";
import { useSession } from "@/lib/me";
import type { ModuleReview, Taxonomy, TimedModule } from "@/lib/types";

type ReviewedModule = TimedModule & { review: ModuleReview };

// Long skill names are clipped in the IDs included with the review.
const LONG_SKILL_LABELS: Record<string, string> = {
  "nonlinear-equations-in-one-variable-and-systems-": "Nonlinear equations and systems",
  "ratios-rates-proportional-relationships-and-unit": "Ratios, rates, proportions, and units",
  "one-variable-data-distributions-and-measures-of-": "One-variable data",
  "inference-from-sample-statistics-and-margin-of-e": "Inference and margin of error",
};

function PacingStrip({ rows, pace, items }: {
  rows: ModuleReview["items"]; pace: TimedModule["pace"]; items: Map<string, TimedModule["items"][number]>;
}) {
  if (!rows.some(row => !row.redacted)) return null;
  const bars = rows.map(row => {
    const target = items.get(row.item_id)?.cap_s || pace.target_s;
    return { row, target, ratio: row.redacted ? 0 : row.elapsed_ms / (1000 * Math.max(1, target)) };
  });
  const scale = Math.max(1.25, ...bars.map(bar => bar.ratio));

  return (
    <figure className="timed-pacing">
      <div className="timed-pacing-bars" aria-hidden="true">
        <span className="timed-target-line" style={{ bottom: `${100 / scale}%` }} />
        {bars.map(({ row, target, ratio }) => (
          <span className="timed-pacing-slot" key={row.attempt_id}
            title={row.redacted ? `Question ${row.n} · Hidden` : `Question ${row.n} · ${(row.elapsed_ms / 1000).toFixed(1)} s / ${target} s target`}>
            <span data-over={ratio > 1 || undefined} style={{ height: `${100 * ratio / scale}%` }} />
          </span>
        ))}
      </div>
      <figcaption className="row spread hint">
        <span>Questions in order</span>
        <span className="timed-target-key">Dashed line marks the target</span>
      </figcaption>
    </figure>
  );
}

function LoadReview({ id, api, ready }: { id: string; api: Api; ready: boolean }) {
  const router = useRouter();
  const [module, setModule] = useState<ReviewedModule | null>(null);
  const [tax, setTax] = useState<Taxonomy | null>(null);
  const [error, setError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [retryId, setRetryId] = useState<string | null>(null);
  const retryPanel = useRef<HTMLDivElement>(null);
  const keyRef = useRef<((event: KeyboardEvent) => void) | null>(null);

  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    void api<TimedModule>(timedModulePath(id)).then(value => {
      if (cancelled) return;
      if (!value.submitted) router.replace(timedRunHref(id));
      else if (value.review) setModule({ ...value, review: value.review });
      else setError("This review isn’t available yet. Try again.");
    }).catch(() => { if (!cancelled) setError("The module review couldn’t load. Try again."); });
    return () => { cancelled = true; };
  }, [api, id, loadAttempt, ready, router]);

  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    void api<Taxonomy>("/taxonomy").then(value => { if (!cancelled) setTax(value); }).catch(() => {});
    return () => { cancelled = true; };
  }, [api, ready]);

  useEffect(() => {
    const panel = retryPanel.current;
    if (retryId && panel && !panel.contains(document.activeElement)) panel.focus();
  }, [retryId]);

  async function revealRetry(attemptId: string) {
    const fresh = await api<TimedModule>(timedModulePath(id));
    const updated = fresh.review?.items.find(row => row.attempt_id === attemptId);
    if (!fresh.review || !updated?.revealed) throw new Error("The explanation isn’t available yet. Try again.");
    setModule({ ...fresh, review: fresh.review });
    return { key: updated.key, rationale: updated.rationale, solutions: updated.solutions };
  }

  function closeRetry(attemptId: string) {
    setRetryId(null);
    document.getElementById(`review-${attemptId}`)?.focus();
  }

  if (!module) return error ? (
    <>
      <p className="err" role="alert">{error}</p>
      <button className="go" type="button" onClick={() => { setError(""); setLoadAttempt(n => n + 1); }}>Try again</button>
    </>
  ) : <p className="sub" role="status">Loading review…</p>;

  const { review } = module;
  const { pacing, stamina } = review;
  const items = new Map(module.items.map(item => [item.id, item]));

  return (
    <>
      <section className="panel timed-summary" data-promoted={stamina.promoted || undefined} aria-label={module.label}>
        <h2 className="timed-heading">{module.label}</h2>
        <dl className="stats timed-stat-tiles">
          <div className="stat"><dt>Correct</dt><dd>{review.correct} / {review.total}</dd></div>
          <div className="stat"><dt>Time used</dt><dd>{Math.floor(review.seconds_used / 60)}m {review.seconds_used % 60}s</dd></div>
          <div className="stat"><dt>Answered</dt><dd>{review.answered}</dd></div>
          <div className="stat"><dt>Blank</dt><dd>{pacing.blanks}</dd></div>
        </dl>
        <p className="timed-stamina">{stamina.message}</p>
        {review.route_hint && (
          <p className="row"><span className="pill">Estimate</span>{capitalize(review.route_hint.label.replace(/^Estimate:\s*/i, ""))}</p>
        )}
      </section>

      <section className="panel" aria-labelledby="review-pacing">
        <h2 className="timed-heading" id="review-pacing">Pacing</h2>
        <PacingStrip rows={review.items} pace={module.pace} items={items} />
        <dl className="timed-pacing-stats">
          <div><dt>Median</dt><dd>{pacing.p50_s} s</dd></div>
          <div><dt>90th percentile</dt><dd>{pacing.p90_s} s</dd></div>
          <div><dt>Over the {module.pace.nudge_s} s nudge</dt><dd>{pacing.over_nudge}</dd></div>
          <div><dt>Last quarter per question</dt><dd>{pacing.last_quarter_s_per_item} s</dd></div>
        </dl>
      </section>

      <section className="panel" aria-labelledby="review-domains">
        <h2 className="timed-heading" id="review-domains">Correct by domain</h2>
        <ul className="timed-domains" role="list">
          {Object.entries(review.by_domain).map(([domain, { correct, total }]) => (
            <li key={domain}>
              <span>{DOMAIN[domain] ?? domain}</span>
              <span className="hint timed-domain-count">{correct} / {total}</span>
              <div className="meter-track" aria-hidden="true"><span style={{ width: `${total ? 100 * correct / total : 0}%` }} /></div>
            </li>
          ))}
        </ul>
      </section>

      <section className="panel timed-question-panel" aria-labelledby="review-questions">
        <h2 className="timed-heading" id="review-questions">Questions</h2>
        <ol className="timed-questions" role="list">
          {review.items.map(row => {
            const item = items.get(row.item_id);
            const retrying = retryId === row.attempt_id && item;
            const headingId = `review-${row.attempt_id}`;
            if (row.redacted) return (
              <li className="timed-question" key={row.attempt_id}>
                <h3 className="timed-question-heading" id={headingId}>
                  <span className="timed-question-number" aria-label={`Question ${row.n}`}>{row.n}</span> {DOMAIN[row.domain] ?? row.domain}
                </h3>
                <p className="hint timed-question-note">Hidden for now. This question is waiting on its cold retry from another module.</p>
              </li>
            );
            const domain = DOMAIN[row.domain] ?? row.domain;
            const skill = row.skill_id?.split(".").at(-1);
            const skillLabel = skill ? LONG_SKILL_LABELS[skill] ?? capitalize(skill.replace(/[-_]+/g, " ")) : null;
            const mark = row.correct ? "correct" : row.answer === null ? "blank" : "miss";
            return (
              <li className="timed-question" key={row.attempt_id}>
                <div className="timed-question-top">
                  <h3 className="timed-question-heading" id={headingId} tabIndex={-1}>
                    <span className="timed-question-number"><span className="sr-only">Question </span>{row.n}</span>
                    <span>{skillLabel ?? domain}{skillLabel && <span className="hint timed-question-domain">{domain}</span>}</span>
                  </h3>
                  <div className="row timed-markers">
                    <span className={`pill timed-mark ${mark}`}>
                      <span aria-hidden="true">{mark === "correct" ? "✓" : mark === "blank" ? "–" : "×"}</span>
                      {mark === "correct" ? "Correct" : mark === "blank" ? "Blank" : "Missed"}
                    </span>
                    {row.flagged && <span className="pill timed-flag"><Icon name="flag" /> Flagged</span>}
                  </div>
                </div>
                <div className="timed-question-facts">
                  <div className="row timed-markers hint">
                    <span>Your answer <b>{row.answer ?? "Blank"}</b></span>
                    {!retrying && row.revealed && !!row.key?.length && <span>Correct answer <b>{row.key.join(" or ")}</b></span>}
                    <span className={row.over_pace ? "timed-over" : undefined}>
                      {(row.elapsed_ms / 1000).toFixed(1)} s{row.over_pace && " · Over pace"}
                    </span>
                    {row.desmos_used && <span>Desmos used</span>}
                    {row.seen_before && <span>Seen before</span>}
                  </div>
                  {row.entry_error && <p className="hint">{row.entry_error}</p>}
                </div>
                {retrying ? (
                  <div className="timed-retry" ref={retryPanel} tabIndex={-1} role="group" aria-labelledby={headingId}
                    onKeyDown={event => {
                      if (event.defaultPrevented || event.nativeEvent.isComposing) return;
                      if (event.key === "Enter" && (event.target as HTMLElement).closest("button, a, summary")) return;
                      keyRef.current?.(event.nativeEvent);
                    }}>
                    <QuestionCard api={api} item={retrying} tax={tax} section={module.section} onKeyRef={keyRef}
                      onDone={() => closeRetry(row.attempt_id)} coldRetry={{
                        attemptId: row.attempt_id, answer: row.answer, reveal: () => revealRetry(row.attempt_id),
                      }} />
                    <button className="ghost" type="button" onClick={() => closeRetry(row.attempt_id)}>Close question</button>
                  </div>
                ) : row.revealed ? (
                  <details className="timed-solution">
                    <summary>Answer and explanation</summary>
                    {row.key?.length ? <p>Correct answer <b>{row.key.join(" or ")}</b></p> : null}
                    {row.rationale ? <Html html={row.rationale} /> : !row.solutions && <p className="hint timed-solution-empty">No explanation available.</p>}
                    {row.solutions && <SolutionTabs solutions={row.solutions} />}
                  </details>
                ) : !row.correct && item ? (
                  <button className="btn secondary timed-retry-btn" type="button" onClick={() => setRetryId(row.attempt_id)}>Retry it cold</button>
                ) : <p className="hint timed-question-note">Answer review is unavailable for this question.</p>}
              </li>
            );
          })}
        </ol>
      </section>
    </>
  );
}

function ReviewRoute({ api, ready }: { api: Api; ready: boolean }) {
  const id = useSearchParams().get("id");
  return id ? <LoadReview key={id} api={api} id={id} ready={ready} /> : <p>No module was specified.</p>;
}

export default function Page() {
  const { api, me } = useSession();
  return (
    <Shell api={api} me={me}>
      <div className="view timed-view">
        <header className="page-head">
          <div className="row spread">
            <h1 className="title">Module review</h1>
            <Link className="btn quiet" href="/timed/">Back to timed practice</Link>
          </div>
        </header>
        <Suspense fallback={<p className="sub" role="status">Loading review…</p>}>
          <ReviewRoute api={api} ready={!!me} />
        </Suspense>
      </div>
    </Shell>
  );
}
