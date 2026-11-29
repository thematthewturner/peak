"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import CommandPalette, { SearchIcon } from "@/components/CommandPalette";
import { timedRunHref } from "@/components/timed/useTimedSaver";
import type { Api } from "@/lib/api";
import { daysToSat } from "@/lib/format";
import { PLACES } from "@/lib/places";
import type { Ladder, Me, Ticket, TimedModule } from "@/lib/types";

const ICON: Record<string, React.ReactNode> = {
  today: <path d="M2 15h16M5 15a5 5 0 0 1 10 0M10 4v2M3.8 7.8l1.4 1.4M16.2 7.8l-1.4 1.4" />,
  practice: <path d="M3 16.5 13.5 6l1.9 1.9L4.9 18.4H3v-1.9ZM12 4.5l1.6-1.6a1.3 1.3 0 0 1 1.9 0l1.6 1.6a1.3 1.3 0 0 1 0 1.9L15.5 8" />,
  fixes: <path d="M2.5 17 8 7l3 5 2.5-3.5L17.5 17h-15ZM8 7V3l3 1.3L8 5.6" />,
  cards: <><rect x="3" y="5.5" width="11" height="11" rx="2" /><path d="M6.5 3.5h8a2 2 0 0 1 2 2v8" /></>,
  progress: <path d="M2.5 16.5h15M3.5 13l4-4 3 2.5 6-6.5" />,
  timed: <><circle cx="10" cy="11" r="6.5" /><path d="M10 7.8V11l2.2 1.4M8.2 2.6h3.6" /></>,
};

type ReviewCounts = { fixes?: number; cards?: number };

export default function Shell({ me, api, children, onKey, onStartToday }: {
  me: Me | null; api: Api; children: React.ReactNode | ((counts: ReviewCounts) => React.ReactNode);
  onKey?: (e: KeyboardEvent) => void; onStartToday?: () => void;
}) {
  const path = (usePathname() || "/").replace(/\/$/, "");
  const router = useRouter();
  const [counts, setCounts] = useState<ReviewCounts>({});
  const [paletteOpen, setPaletteOpen] = useState(false);
  const previousFocus = useRef<HTMLElement | null>(null);
  const startingTimed = useRef(false);
  const canOpenPalette = !path.startsWith("/timed/run");

  useEffect(() => {
    if (!me) return;
    api<Ticket[]>("/tickets").then((t) => setCounts((c) => ({ ...c, fixes: t.filter((x) => !["CONFIRMED", "MAINTAIN"].includes(x.state)).length }))).catch(() => {});
    api<unknown[]>("/cards/due").then((c) => setCounts((x) => ({ ...x, cards: c.length }))).catch(() => {});
  }, [api, me, path]);

  const openPalette = useCallback(() => {
    previousFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setPaletteOpen(true);
  }, [setPaletteOpen]);
  useLayoutEffect(() => {
    if (!paletteOpen && previousFocus.current) {
      previousFocus.current.focus({ preventScroll: true });
      previousFocus.current = null;
    }
  }, [paletteOpen]);

  // Keep the newest page handler in a ref so a key pressed after a commit reaches it immediately.
  const keyRef = useRef(onKey);
  useLayoutEffect(() => { keyRef.current = onKey; });
  useLayoutEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
        if (canOpenPalette) {
          e.preventDefault();
          if (!paletteOpen && !e.repeat) openPalette();
        }
        return;
      }
      if (e.metaKey && /^[1-6]$/.test(e.key)) {
        e.preventDefault();
        if (paletteOpen) setPaletteOpen(false);
        router.push(PLACES[Number(e.key) - 1].href);
        return;
      }
      if (paletteOpen) return;
      const target = e.target;
      if (target instanceof Element && target.closest(".skip-link, .side-search")) return;
      if (target instanceof HTMLElement && (target.tagName === "INPUT" || target.tagName === "SELECT" || target.tagName === "TEXTAREA")) {
        if (e.key !== "Enter") return;
      }
      keyRef.current?.(e);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [canOpenPalette, openPalette, paletteOpen, router]);

  async function startToday() {
    // On Today, use the same callback as the primary button, including any custom settings.
    if (onStartToday) return onStartToday();
    const active = await api<{ id: string } | null>("/sessions/active").catch(() => null);
    router.push(active ? `/session/?id=${active.id}` : "/session/?minutes=45");
  }

  async function startTimed() {
    if (startingTimed.current) return;
    startingTimed.current = true;
    try {
      const active = await api<TimedModule | null>("/timed/modules/active");
      if (active && !active.submitted) {
        router.push(timedRunHref(active.id));
        return;
      }
      const ladder = await api<Ladder>("/timed/ladder");
      // Math is the first recommendation in the Timed picker.
      const started = await api<TimedModule>("/timed/modules", "POST", { section: "math", kind: ladder.math.recommended });
      router.push(timedRunHref(started.id));
    } catch {
      router.push("/timed/");
    } finally {
      startingTimed.current = false;
    }
  }

  async function signOut() {
    await api("/logout", "POST").catch(() => {});
    location.replace("/");
  }

  const days = daysToSat();
  const showPalette = canOpenPalette && paletteOpen;
  return (
    <div className="app">
      <a className="skip-link" href="#main" inert={showPalette}>Skip to content</a>
      <aside className="side" inert={showPalette}>
        <div className="brand"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M2 16.5 8 6l3.5 6 2-3 4.5 7.5H2Z" /></svg><span className="side-label">Peak</span></div>
        {canOpenPalette && (
          <button className="btn secondary side-search" type="button" aria-label="Search and commands" aria-haspopup="dialog"
            aria-keyshortcuts="Meta+K Control+K" onClick={event => { event.currentTarget.focus(); openPalette(); }}>
            <SearchIcon /><span className="side-label">Search</span><kbd className="kbd" aria-hidden="true">⌘K</kbd>
          </button>
        )}
        <nav className="nav" aria-label="Peak">
          {PLACES.map(({ key, label, href }, index) => (
            <Link key={key} href={href} aria-keyshortcuts={`Meta+${index + 1}`} aria-current={path === `/${key}` || (key === "timed" && path.startsWith("/timed/")) ? "page" : undefined}>
              <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">{ICON[key]}</svg>
              <span className="side-label">{label}</span>
              {key === "fixes" && counts.fixes ? <span className="chip count">{counts.fixes}</span> : null}
              {key === "cards" && counts.cards ? <span className="chip count">{counts.cards}</span> : null}
              <kbd className="kbd nav-key" aria-hidden="true">⌘{index + 1}</kbd>
            </Link>
          ))}
        </nav>
        <div className="side-foot">
          <span>June 5 SAT</span>
          <b>{days} days</b>
          {me?.role === "parent" && <button className="btn quiet" type="button" onClick={signOut}>Sign out</button>}
        </div>
      </aside>
      <main className="main" id="main" tabIndex={-1} inert={showPalette}>
        {typeof children === "function" ? children(counts) : children}
      </main>
      {showPalette && <CommandPalette close={() => setPaletteOpen(false)} navigate={href => router.push(href)}
        startToday={startToday} startTimed={startTimed} />}
    </div>
  );
}
