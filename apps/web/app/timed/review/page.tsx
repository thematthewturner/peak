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

function Readout({ values }: { values: [label: string, value: string | number][] }) {
  return (
    <dl className="timed-readout">
      {values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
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
  const longest = Math.max(1, ...review.items.map(row => row.elapsed_ms));
  const items = new Map(module.items.map(item => [item.id, item]));

  return (
    <>
      <section className={stamina.promoted ? "banner timed-stack" : "timed-panel"} aria-label={module.label}>
        <h2 className="timed-heading">{module.label}</h2>
        <p>{stamina.message}</p>
        <Readout values={[
          ["Answered", `${review.answered} of ${review.total}`],
          ["Correct", `${review.correct} of ${review.total}`],
          ["Seconds used", review.seconds_used],
        ]} />
        {review.route_hint && (
          <p className="row"><span className="pill">Estimate</span>{capitalize(review.route_hint.label.replace(/^Estimate:\s*/i, ""))}</p>
        )}
      </section>

      <section className="timed-panel" aria-labelledby="review-domains">
        <h2 className="timed-heading" id="review-domains">Correct by domain</h2>
        <Readout values={Object.entries(review.by_domain).map(([domain, { correct, total }]) => [DOMAIN[domain] ?? domain, `${correct} of ${total}`])} />
      </section>

      <section className="timed-panel" aria-labelledby="review-pacing">
        <h2 className="timed-heading" id="review-pacing">Pacing</h2>
        <Readout values={[
          ["Median (p50)", `${pacing.p50_s} s`],
          ["90th percentile (p90)", `${pacing.p90_s} s`],
          [`Over the ${module.pace.nudge_s} s nudge`, pacing.over_nudge],
          ["Blanks", pacing.blanks],
          ["Last quarter per question", `${pacing.last_quarter_s_per_item} s`],
        ]} />
      </section>

      <section className="timed-stack" aria-labelledby="review-questions">
        <h2 className="timed-heading" id="review-questions">Questions</h2>
        <ol className="timed-questions">
          {review.items.map(row => {
            const item = items.get(row.item_id);
            const retrying = retryId === row.attempt_id && item;
            const headingId = `review-${row.attempt_id}`;
            if (row.redacted) return (
              <li className="timed-panel" key={row.attempt_id}>
                <h3 className="timed-question-heading" id={headingId}>
                  <span className="timed-question-number" aria-label={`Question ${row.n}`}>{row.n}</span> {DOMAIN[row.domain] ?? row.domain}
                </h3>
                <p className="hint">Hidden for now. This question is waiting on its cold retry from another module.</p>
              </li>
            );
            return (
              <li className="timed-panel" key={row.attempt_id}>
                <div className="row spread">
                  <h3 className="timed-question-heading" id={headingId} tabIndex={-1}>
                    <span className="timed-question-number" aria-label={`Question ${row.n}`}>{row.n}</span> {DOMAIN[row.domain] ?? row.domain}
                  </h3>
                  <span className={`pill ${row.correct ? "timed-correct" : "warn"}`}>{row.correct ? "Correct" : "Missed"}</span>
                </div>
                <div className="row timed-markers">
                  <span>Your answer <b>{row.answer ?? "Blank"}</b></span>
                  {row.flagged && <span className="pill timed-flag"><Icon name="flag" /> Flagged</span>}
                  {row.over_pace && <span className="pill warn">Over pace</span>}
                  {row.desmos_used && <span className="pill">Desmos used</span>}
                  {row.seen_before && <span className="pill">Seen before</span>}
                </div>
                {row.entry_error && <p className="hint">{row.entry_error}</p>}
                <div className="timed-elapsed">
                  <div className="timed-time-bar" aria-hidden="true"><span style={{ width: `${100 * row.elapsed_ms / longest}%` }} /></div>
                  <span className="hint">{(row.elapsed_ms / 1000).toFixed(1)} s</span>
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
                    <Html html={row.rationale} />
                    {row.solutions && <SolutionTabs solutions={row.solutions} />}
                  </details>
                ) : !row.correct && item ? (
                  <button className="go" type="button" onClick={() => setRetryId(row.attempt_id)}>Retry it cold</button>
                ) : <p className="hint">Answer review is unavailable for this question.</p>}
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
        <header className="row spread">
          <h1 className="title">Module review</h1>
          <Link href="/timed/">Back to timed practice</Link>
        </header>
        <Suspense fallback={<p className="sub" role="status">Loading review…</p>}>
          <ReviewRoute api={api} ready={!!me} />
        </Suspense>
      </div>
    </Shell>
  );
}
