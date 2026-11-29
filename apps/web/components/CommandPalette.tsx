"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { fuzzyMatch, type FuzzyMatch } from "@/lib/fuzzy";
import { PLACES } from "@/lib/places";

type Command = {
  id: string;
  label: string;
  aliases?: readonly string[];
  shortcut?: string;
  run: () => void;
};

type Result = { command: Command; match: FuzzyMatch | null; alias?: string };

function filterCommands(commands: Command[], query: string): Result[] {
  if (!query.trim()) return commands.map(command => ({ command, match: null }));

  const results: Result[] = [];
  for (const command of commands) {
    let match = fuzzyMatch(query, command.label);
    let alias: string | undefined;
    for (const word of command.aliases ?? []) {
      const alternate = fuzzyMatch(query, word);
      if (alternate && (!match || alternate.score > match.score)) {
        match = alternate;
        alias = word;
      }
    }
    if (match) results.push({ command, match, alias });
  }
  return results.sort((a, b) => (b.match?.score ?? 0) - (a.match?.score ?? 0));
}

function highlighted(label: string, match: FuzzyMatch | null) {
  if (!match?.indices.length) return label;
  const indices = new Set(match.indices);
  return label.split("").map((char, index) => indices.has(index) ? <mark key={index}>{char}</mark> : char);
}

export function SearchIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
      <circle cx="8.5" cy="8.5" r="4.75" /><path d="m12 12 4 4" strokeLinecap="round" />
    </svg>
  );
}

export default function CommandPalette({ close, navigate, startToday, startTimed }: {
  close: () => void;
  navigate: (href: string) => void;
  startToday: () => void;
  startTimed: () => void;
}) {
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [announcement, setAnnouncement] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();

  const places: Command[] = PLACES.map((place, index) => ({
    ...place, id: place.key, shortcut: `⌘${index + 1}`, run: () => navigate(place.href),
  }));
  const actions: Command[] = [
    { id: "session", label: "Start today's session", run: startToday },
    { id: "start-timed", label: "Start the recommended timed set", run: startTimed },
    { id: "review-cards", label: "Review due cards", run: () => navigate("/cards/") },
  ];
  const results = filterCommands([...places, ...actions], query);
  const active = results[activeIndex];
  const activeId = active ? `${listId}-${active.command.id}` : undefined;
  const count = results.length;

  useLayoutEffect(() => { input.current?.focus(); }, []);
  useLayoutEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView({ block: "nearest" });
  }, [activeId]);
  useEffect(() => { setAnnouncement(`${count} ${count === 1 ? "result" : "results"}`); }, [count]);

  function run(command: Command) {
    close();
    command.run();
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.nativeEvent.isComposing) return;
    switch (event.key) {
      case "Escape":
        event.preventDefault();
        close();
        break;
      case "Tab":
        event.preventDefault();
        input.current?.focus();
        break;
      case "ArrowUp":
      case "ArrowDown":
        event.preventDefault();
        if (count) {
          const step = event.key === "ArrowDown" ? 1 : -1;
          setActiveIndex(index => (index + step + count) % count);
        }
        break;
      case "Home":
      case "End":
        event.preventDefault();
        if (count) setActiveIndex(event.key === "Home" ? 0 : count - 1);
        break;
      case "Enter":
        event.preventDefault();
        if (active) run(active.command);
        break;
      default:
        return;
    }
    event.stopPropagation();
  }

  function option({ command, match, alias }: Result) {
    return (
      <div className="palette-option" id={`${listId}-${command.id}`} key={command.id} role="option"
        aria-label={command.label} aria-selected={command.id === active?.command.id}
        onMouseDown={event => event.preventDefault()} onClick={() => run(command)}>
        <span>{highlighted(command.label, alias ? null : match)}</span>
        {alias && <span className="palette-alias" aria-hidden="true">{highlighted(alias, match)}</span>}
        {command.shortcut && <kbd className="kbd" aria-hidden="true">{command.shortcut}</kbd>}
      </div>
    );
  }

  return (
    <div className="palette-backdrop" onClick={event => { if (event.target === event.currentTarget) close(); }}>
      <div className="card palette" role="dialog" aria-modal="true" aria-label="Search and commands" onKeyDown={onKeyDown}>
        <div className="palette-search">
          <SearchIcon />
          <input ref={input} value={query} onChange={event => { setQuery(event.target.value); setActiveIndex(0); }}
            role="combobox" aria-label="Search places and actions" aria-autocomplete="list" aria-expanded="true"
            aria-controls={listId} aria-activedescendant={activeId} placeholder="Search places and actions…"
            autoComplete="off" spellCheck={false} />
        </div>
        <div className="palette-list" id={listId} role="listbox" aria-label="Places and actions" tabIndex={-1}>
          {query.trim() ? results.map(option) : (
            <>
              <div role="group" aria-label="Places">
                <p className="palette-group" aria-hidden="true">Places</p>
                {results.slice(0, places.length).map(option)}
              </div>
              <div role="group" aria-label="Actions">
                <p className="palette-group" aria-hidden="true">Actions</p>
                {results.slice(places.length).map(option)}
              </div>
            </>
          )}
        </div>
        {!count && <p className="palette-empty">Nothing like that. Try Today or Timed.</p>}
        <p className="sr-only" aria-live="polite" aria-atomic="true">{announcement}</p>
        <div className="palette-footer">
          <span><kbd className="kbd">↑↓</kbd> to move</span>
          <span><kbd className="kbd">Return</kbd> to open</span>
          <span><kbd className="kbd">Esc</kbd> to close</span>
        </div>
      </div>
    </div>
  );
}
