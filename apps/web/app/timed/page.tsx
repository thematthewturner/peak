"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { timedRunHref } from "@/components/timed/useTimedSaver";
import { useSession } from "@/lib/me";
import { ApiError } from "@/lib/session";
import { formatClock, remainingSeconds, serverOffset } from "@/lib/timed/clock";
import { TIMED_KIND_NAMES, TIMED_SECTIONS } from "@/lib/timed/labels";
import type { Kind, Ladder, Stage, TimedModule } from "@/lib/types";

type Section = TimedModule["section"];
type Active = { module: TimedModule; sampledAt: number };
type Picker = { active: Active } | { ladder: Ladder };

const STAGES = ["Untimed practice", "Paced questions", "Timed micro-set", "Full module", "Hard Module 2", "Full Bluebook test"];
const KINDS: Kind[] = ["paced", "micro", "module", "hard_m2"];
const ACCURACY = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 1 });

function Resume({ active }: { active: Active }) {
  const { module, sampledAt } = active;
  const [now, setNow] = useState(sampledAt);
  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(interval);
  }, []);
  const left = remainingSeconds(module.deadline_at, now, serverOffset(module.server_now, sampledAt));
  const label = module.kind === "paced" || module.kind === "micro"
    ? `${TIMED_SECTIONS[module.section]} · ${module.label}` : module.label;
  return (
    <section className="card row spread">
      <div>
        <h2 className="timed-heading">{label}</h2>
        <p className="sub timed-clock" role="timer">{formatClock(left)} left</p>
      </div>
      <Link className="go" href={timedRunHref(module.id)}>Resume</Link>
    </section>
  );
}

function SectionLadder({ section, stage, busy, start }: {
  section: Section; stage: Stage; busy: boolean; start: (section: Section, kind: Kind) => void;
}) {
  const { recommended } = stage;
  const descriptions: Record<Kind, string> = {
    paced: "10 questions with a time cap on each.",
    micro: "10 to 15 mixed questions at module pace.",
    module: section === "math" ? "The full 35-minute Math module." : "The full 32-minute Reading & Writing module.",
    hard_m2: "Harder questions, hardest first, to practice staying composed.",
  };
  return (
    <section className="panel timed-ladder" aria-labelledby={`${section}-ladder`}>
      <header className="row spread">
        <h2 className="timed-heading" id={`${section}-ladder`}>{TIMED_SECTIONS[section]}</h2>
        <span className="chip timed-stage-chip">Stage {stage.stage} of {STAGES.length}</span>
      </header>
      <ol className="timed-stages" role="list" aria-label="Stamina ladder">
        {STAGES.map((name, index) => {
          const step = index + 1;
          const current = stage.stage === step;
          return (
            <li key={name} aria-current={current ? "step" : undefined} data-complete={step < stage.stage || undefined}>
              <span className="timed-node" aria-hidden="true">{step}</span>
              <span>{current ? stage.name : name}{step < stage.stage && <span className="sr-only"> (complete)</span>}</span>
            </li>
          );
        })}
      </ol>
      <div className="timed-stage-body">
        <div className="timed-stage-detail">
          <p className="sub">{stage.detail}</p>
          <p className="hint">
            {stage.sessions_at_stage} {stage.sessions_at_stage === 1 ? "session" : "sessions"} at this stage
            {stage.recent_accuracy !== null ? ` · ${ACCURACY.format(stage.recent_accuracy)} on recent first tries`
              : stage.stage < 6 ? " · No recent first tries yet" : null}
          </p>
          <p className="hint">{stage.promote_rule}</p>
          {stage.stage === 6 && (
            <div className="row timed-bluebook">
              <a href="https://bluebook.collegeboard.org" target="_blank" rel="noreferrer">Open Bluebook</a>
              <Link href="/progress/#bm-source">Log a score in Progress</Link>
            </div>
          )}
        </div>
        <div className="timed-start">
          <button className="go" type="button" disabled={busy} aria-describedby={`${section}-${recommended}-detail`}
            onClick={() => start(section, recommended)}>
            Start {TIMED_KIND_NAMES[recommended]} · Recommended
          </button>
          <p className="hint" id={`${section}-${recommended}-detail`}>{descriptions[recommended]}</p>
        </div>
      </div>
      <ul className="timed-starts" role="list">
        {KINDS.filter(kind => kind !== recommended).map(kind => (
          <li className="timed-start" key={kind}>
            <button className="btn secondary" type="button" disabled={busy}
              aria-describedby={`${section}-${kind}-detail`} onClick={() => start(section, kind)}>
              Start {TIMED_KIND_NAMES[kind]}
            </button>
            <p className="hint" id={`${section}-${kind}-detail`}>{descriptions[kind]}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function TimedPicker() {
  const { api, me } = useSession();
  const router = useRouter();
  const [picker, setPicker] = useState<Picker | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);

  const loadPicker = useCallback(async (): Promise<Picker> => {
    const active = await api<TimedModule | null>("/timed/modules/active");
    if (active && !active.submitted) return { active: { module: active, sampledAt: Date.now() } };
    return { ladder: await api<Ladder>("/timed/ladder") };
  }, [api]);

  useEffect(() => {
    if (!me) return;
    let cancelled = false;
    void loadPicker().then(value => { if (!cancelled) setPicker(value); })
      .catch(() => { if (!cancelled) setError("Timed practice couldn’t load. Try again."); });
    return () => { cancelled = true; };
  }, [loadAttempt, loadPicker, me]);

  async function start(section: Section, kind: Kind) {
    setBusy(true);
    setError("");
    try {
      const started = await api<TimedModule>("/timed/modules", "POST", { section, kind });
      router.push(timedRunHref(started.id));
      return;
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setPicker(null);
        try { setPicker(await loadPicker()); }
        catch { setError("Timed practice couldn’t refresh. Try again."); }
      } else if (e instanceof ApiError && e.status === 422) {
        setError("The question bank has no unseen questions for that set right now.");
      } else {
        setError("The set couldn’t start. Try again.");
      }
      setBusy(false);
    }
  }

  return (
    <Shell api={api} me={me}>
      <div className="view timed-view">
        <header className="page-head"><h1 className="title">Timed practice</h1></header>
        {error && <p className="err" role="alert">{error}</p>}
        {!picker && (error
          ? <button className="go" type="button" onClick={() => { setError(""); setLoadAttempt(n => n + 1); }}>Try again</button>
          : <p className="sub" role="status">Loading timed practice…</p>)}
        {picker && ("active" in picker
          ? <Resume key={picker.active.module.id} active={picker.active} />
          : <div className="timed-ladders">
            <SectionLadder section="math" stage={picker.ladder.math} busy={busy} start={start} />
            <SectionLadder section="rw" stage={picker.ladder.rw} busy={busy} start={start} />
          </div>)}
      </div>
    </Shell>
  );
}
