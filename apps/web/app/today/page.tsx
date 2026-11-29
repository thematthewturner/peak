"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import Topo from "@/components/Topo";
import { capitalize, daysToSat, DOMAIN, greeting } from "@/lib/format";
import { useSession } from "@/lib/me";
import { TIMED_KIND_NAMES, TIMED_SECTIONS } from "@/lib/timed/labels";
import type { Ladder, Preview, SkillMap, Stats } from "@/lib/types";

const LENGTHS = [15, 25, 45, 60];

function phase(days: number, hasBluebook: boolean): { name: string; line: string } {
  const weeks = Math.ceil(days / 7);
  if (!hasBluebook) return { name: "Diagnose", line: "Take Bluebook practice test 1 under real conditions. It shows where the points are." };
  if (weeks > 12) return { name: "Build", line: "Long runway: fix priority skills, mostly easy and medium questions, mixed sets." };
  if (weeks > 8) return { name: "Build", line: "Fix priority skills. Worked examples for new math, rules from memory." };
  if (weeks > 4) return { name: "Integrate", line: "Bluebook test every two weeks with a full review. Practice at test pace." };
  if (weeks > 1) return { name: "Simulate", line: "Bluebook at the real start time. Module 1 accuracy. Lock in sleep." };
  return { name: "Taper", line: "No new material. Light mixed sets and your sure-but-wrong log." };
}

export default function Today() {
  const { api, me } = useSession();
  const router = useRouter();
  const [minutes, setMinutes] = useState(45);
  const [section, setSection] = useState<string | null>(null);
  const [only, setOnly] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [active, setActive] = useState<{ id: string; left: number; total: number } | null>(null);
  const [skills, setSkills] = useState<SkillMap>({});
  const [stats, setStats] = useState<Stats | null>(null);
  const [ladder, setLadder] = useState<Ladder | null>(null);
  const [change, setChange] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!me) return;
    api<SkillMap>("/skills").then(setSkills).catch(() => {});
    api<Stats>("/stats").then(setStats).catch(() => {});
    api<Ladder>("/timed/ladder").then(setLadder).catch(() => {});
    api<{ id: string; left: number; total: number } | null>("/sessions/active").then(setActive).catch(() => {});
  }, [api, me]);
  useEffect(() => {
    if (!me) return;
    const q = new URLSearchParams({ minutes: String(minutes) });
    if (section) q.set("section", section);
    if (only && preview?.focus_skill) q.set("only_skill", preview.focus_skill);
    api<Preview>(`/sessions/preview?${q}`).then(setPreview).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, me, minutes, section, only]);

  const start = useCallback(() => {
    if (active) { router.push(`/session/?id=${active.id}`); return; }
    if (!preview) return;
    const q = new URLSearchParams({ minutes: String(minutes) });
    if (section) q.set("section", section);
    if (only && preview.focus_skill) q.set("only_skill", preview.focus_skill);
    router.push(`/session/?${q}`);
  }, [active, preview, minutes, section, only, router]);
  const onKey = useCallback((e: KeyboardEvent) => {
    if (e.key === "Enter" && !(e.target instanceof Element && e.target.closest("a"))) { e.preventDefault(); start(); }
  }, [start]);

  const today = new Date();
  const days = daysToSat(today);
  const focus = preview?.focus_skill ? skills[preview.focus_skill] : undefined;
  const timedSection = (section ?? focus?.section ?? preview?.section) === "rw" ? "rw" : "math";
  const timedStage = ladder?.[timedSection];
  const ph = phase(days, (stats?.latest_total ?? null) !== null);
  return (
    <Shell me={me} api={api} onKey={onKey} onStartToday={start}>
      {({ cards, fixes }) => (
        <>
          <Topo />
          <div className="view today">
            <header className="page-head">
              <div className="row spread">
                <p className="hint">{today.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric" })}</p>
                <span className="chip">{days} days to the June 5 SAT</span>
              </div>
              <h1 className="title">{greeting(today)}{me ? `, ${capitalize(me.username)}` : ""}</h1>
            </header>

            {active ? (
              <section className="card focus-card">
                <div className="focus-heading">
                  <p className="hint">Pick up where you left off</p>
                  <h2>{active.left} of {active.total} questions left</h2>
                  <p className="sub">Your answers so far are saved.</p>
                </div>
                <div className="row"><button className="go" onClick={start}>Resume</button><button className="ghost" onClick={() => setActive(null)}>Start a new session instead</button></div>
              </section>
            ) : (
              <section className="card focus-card" aria-live="polite">
                <div className="focus-heading">
                  <div className="row spread">
                    <p className="hint">{preview?.throttled ? "School test soon" : "Today's plan"}</p>
                    {preview && <span className="chip">About {preview.minutes} min</span>}
                  </div>
                  <h2>{preview?.throttled ? "Five minutes of rule cards" : focus?.name ?? (preview ? "Mixed practice" : "Planning your session…")}</h2>
                  {focus && !preview?.throttled && <p className="hint">{DOMAIN[focus.domain]}</p>}
                  {preview?.throttled ? <p className="sub">A school test is coming up, so today is a quick review.</p>
                    : preview?.focus_reason && <p className="sub">{preview.focus_reason}</p>}
                </div>
                {!!preview?.blocks.length && (
                  <ul className="plan" role="list">
                    {preview.blocks.map((block) => (
                      <li className="block" key={block.key}>
                        <span>{block.key === "mixed" && only ? "Practice this skill" : block.title}</span>
                        {block.key !== "cards" && <span className="hint">{block.count} {block.key === "learn" ? "step" : "question"}{block.count === 1 ? "" : "s"}</span>}
                      </li>
                    ))}
                  </ul>
                )}
                <div className="row">
                  <button className="go" onClick={start} disabled={!preview}>Start practice</button>
                  <button className="ghost" onClick={() => setChange((c) => !c)} aria-expanded={change}>Change session</button>
                </div>
                {change && (
                  <div className="change">
                    <div className="seg" role="group" aria-label="Length">{LENGTHS.map((m) => <button key={m} aria-pressed={minutes === m} onClick={() => setMinutes(m)}>{m} min</button>)}</div>
                    <div className="seg" role="group" aria-label="Section">
                      {[[null, "Peak picks"], ["math", "Math"], ["rw", "Reading & Writing"]].map(([k, l]) => <button key={l} aria-pressed={section === k} onClick={() => { setSection(k); setOnly(false); }}>{l}</button>)}
                    </div>
                    <label className="check"><input id="only-skill" type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} />Just this skill, no mixing</label>
                    {only && <p className="hint">Mixing types is the stronger method (score guide 4.2, grade A). Use this when a skill is brand new.</p>}
                  </div>
                )}
                {error && <p className="err" role="alert">{error}</p>}
              </section>
            )}

            <div className="card review-links">
              <Link className="review-link" href="/cards/"><span>Due cards</span>{cards !== undefined && <span className="chip">{cards}</span>}</Link>
              <Link className="review-link" href="/fixes/"><span>Open fixes</span>{fixes !== undefined && <span className="chip">{fixes}</span>}</Link>
            </div>

            {timedStage && (
              <Link className="card timed-recommendation" href="/timed/">
                <span>Timed practice</span>
                <span className="hint">{TIMED_SECTIONS[timedSection]} stage {timedStage.stage} · {timedStage.stage === 6 ? "a full Bluebook test" : `a ${TIMED_KIND_NAMES[timedStage.recommended]}`}</span>
              </Link>
            )}

            <div className="today-context">
              <div className="hint" aria-label={`${stats?.week_sessions ?? 0} of ${stats?.week_target ?? 4} sessions this week`}>
                {stats?.week_sessions ?? 0} of {stats?.week_target ?? 4} sessions this week
              </div>
              <div className="hint"><b>{ph.name}</b> · {ph.line}</div>
              {ph.name === "Diagnose" && <a className="link" href="https://bluebook.collegeboard.org/students/download-bluebook" target="_blank" rel="noreferrer">Get Bluebook</a>}
            </div>
          </div>
        </>
      )}
    </Shell>
  );
}
