"use client";
import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { CAUSE, DOMAIN, shortDate } from "@/lib/format";
import { useSession } from "@/lib/me";
import type { MicroSkill, SkillMap, Taxonomy, Ticket } from "@/lib/types";

// Each miss climbs five rungs; only a fresh question a week after the repair counts as proof.
const RUNGS = ["Missed", "Repaired", "Retry", "Proof", "Proven"];
const AT: Record<string, number> = { OPEN: 0, REOPENED: 0, REPAIRING: 1, RETRY_DUE: 2, TRANSFER_DUE: 3, CONFIRMED: 4, MAINTAIN: 4 };
const STATE: Record<string, string> = {
  OPEN: "Open", REOPENED: "Reopened", REPAIRING: "Repairing", RETRY_DUE: "Retry", TRANSFER_DUE: "Proof", CONFIRMED: "Proven", MAINTAIN: "Maintained",
};

function nextLine(t: Ticket): string {
  if (t.state === "MAINTAIN") return "Held at the 3-week check";
  if (t.state === "CONFIRMED") return t.next_due ? `3-week check ${shortDate(t.next_due)}` : "Held on a fresh question";
  if (t.state === "RETRY_DUE") return t.next_due ? `Re-attempt ${shortDate(t.next_due)}` : "Re-attempt due";
  if (t.state === "TRANSFER_DUE") return t.next_due ? `1-week proof ${shortDate(t.next_due)} · hidden in a mixed set` : "Proof due";
  return "Needs a repair";
}

export default function Fixes() {
  const { api, me } = useSession();
  const [rows, setRows] = useState<Ticket[] | null>(null);
  const [micro, setMicro] = useState<Record<string, MicroSkill>>({});
  const [skills, setSkills] = useState<SkillMap>({});

  useEffect(() => {
    if (!me) return;
    api<Ticket[]>("/tickets").then(setRows).catch(() => setRows([]));
    api<Taxonomy>("/taxonomy").then((t) => setMicro(Object.fromEntries(t.micro_skills.map((m) => [m.key, m])))).catch(() => {});
    api<SkillMap>("/skills").then(setSkills).catch(() => {});
  }, [api, me]);

  const open = rows?.filter((t) => AT[t.state] < 4) ?? [];
  const proven = rows?.filter((t) => AT[t.state] === 4) ?? [];
  const list = [...open, ...proven];
  return (
    <Shell me={me} api={api}>
      <div className="view fixes-view">
        <header className="page-head">
          <h1 className="title">Fixes</h1>
          <p className="sub">Retry after 2 days, prove it on a fresh question after a week, and check it again at 3 weeks.</p>
        </header>
        {rows && (
          <div className="stats">
            <div className="stat"><b>{open.length}</b><span>In progress</span></div>
            <div className="stat"><b>{proven.length}</b><span>Proven</span></div>
          </div>
        )}
        {rows && rows.length === 0 && <p className="card sub">No fixes yet. Name a miss in Practice and it’ll show up here.</p>}
        {list.length > 0 && <ul className="card fixes-list" role="list">
          {list.map((t) => {
            const at = AT[t.state] ?? 0;
            const name = t.micro_skill ? micro[t.micro_skill]?.label ?? t.micro_skill : CAUSE[t.cause] ?? t.cause;
            const skill = skills[t.skill_id];
            return (
              <li className="fix" key={t.id}>
                <div className="fix-header">
                  <div>
                    <h2>{name}</h2>
                    {skill && <p className="hint">{DOMAIN[skill.domain] ?? ""} · {skill.name}</p>}
                  </div>
                  <div className="row fix-meta">
                    <span className="hint">{nextLine(t)}</span>
                    <span className={`chip fix-state ${at === 0 ? "miss" : at === 4 ? "proven" : "active"}`}>{STATE[t.state]}</span>
                  </div>
                </div>
                <div className="ladder" role="img" aria-label={`Rung ${at + 1} of 5: ${RUNGS[at]}`}>
                  {RUNGS.map((r, i) => {
                    const cls = at === 4 ? (i === 4 ? "summit" : "done") : i < at ? "done" : i === at ? "now" : "";
                    return <span key={r} className={`rung ${cls}`}><i />{r}</span>;
                  })}
                </div>
                {t.reopen_reason && <span className="hint err">Reopened · {t.reopen_reason}</span>}
                {t.rule && <p className="rule-line">&ldquo;{t.rule}&rdquo; <span className="hint">· your rule</span></p>}
                {t.cue && <span className="cue">{t.cue}</span>}
              </li>
            );
          })}
        </ul>}
      </div>
    </Shell>
  );
}
