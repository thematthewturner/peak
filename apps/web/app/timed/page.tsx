"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { timedRunHref } from "@/components/timed/useTimedSaver";
import { capitalize } from "@/lib/format";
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
    <section className="banner row spread">
      <div>
        <h2 className="timed-heading">{label}</h2>
        <p className="sub timed-clock" role="timer">{formatClock(left)} left</p>
      </div>
      <Link className="go timed-action" href={timedRunHref(module.id)}>Resume</Link>
    </section>
  );
}

function SectionLadder({ section, stage, busy, start }: {
  section: Section; stage: Stage; busy: boolean; start: (section: Section, kind: Kind) => void;
}) {
  const descriptions: Record<Kind, string> = {
    paced: "10 questions with a time cap on each.",
    micro: "10 to 15 mixed questions at module pace.",
    module: section === "math" ? "The full 35-minute Math module." : "The full 32-minute Reading & Writing module.",
    hard_m2: "Harder questions, hardest first, to practice staying composed.",
  };
  return (
    <section className="timed-panel" aria-labelledby={`${section}-ladder`}>
      <h2 className="timed-heading" id={`${section}-ladder`}>{TIMED_SECTIONS[section]}</h2>
      <ol className="timed-stages" aria-label="Stamina ladder">
        {STAGES.map((name, index) => (
          <li key={name} aria-current={stage.stage === index + 1 ? "step" : undefined}>
            {stage.stage === index + 1 ? <>{stage.name} <span className="hint">· Current stage</span></> : name}
          </li>
        ))}
      </ol>
      <div className="timed-stack">
        <p>{stage.detail}</p>
        <p className="sub">
          {stage.sessions_at_stage} {stage.sessions_at_stage === 1 ? "session" : "sessions"} at this stage
          {stage.recent_accuracy !== null ? ` · ${ACCURACY.format(stage.recent_accuracy)} on recent first tries`
            : stage.stage < 6 ? " · No recent first tries yet" : null}
        </p>
        <p className="sub">{stage.promote_rule}</p>
        {stage.stage === 6 && (
          <div className="row">
            <a href="https://bluebook.collegeboard.org" target="_blank" rel="noreferrer">Open Bluebook</a>
            <Link href="/progress/#bm-source">Log a score in Progress</Link>
          </div>
        )}
        <p><b>Recommended timed set</b> · {capitalize(TIMED_KIND_NAMES[stage.recommended])}</p>
      </div>
      <ul className="timed-starts">
        {KINDS.map(kind => (
          <li key={kind}>
            <button className={kind === stage.recommended ? "go" : "timed-secondary"} type="button" disabled={busy}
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
        <h1 className="title">Timed practice</h1>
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
