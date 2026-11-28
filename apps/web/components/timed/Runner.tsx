"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useReducer, useRef, useState, type CSSProperties } from "react";
import { Html } from "@/components/Solved";
import type { Api } from "@/lib/api";
import type { SaveBody } from "@/lib/timed/buffer";
import { remainingSeconds } from "@/lib/timed/clock";
import { handleKeyDown } from "@/lib/timed/keys";
import { DESMOS, hasAnswer, reducer, type RunnerAction, type RunnerState } from "@/lib/timed/store";
import type { TimedModule } from "@/lib/types";
import BottomBar from "./BottomBar";
import Choices, { QuestionTools } from "./Choices";
import DesmosPanel from "./DesmosPanel";
import FinishDialog from "./FinishDialog";
import Nudge from "./Nudge";
import NumericEntry from "./NumericEntry";
import QuestionMenu from "./QuestionMenu";
import ReferenceSheet from "./ReferenceSheet";
import ShortcutsSheet from "./ShortcutsSheet";
import Timer from "./Timer";
import { Contour, Icon } from "./art";
import { timedModulePath, timedReviewHref, useTimedSaver } from "./useTimedSaver";

type SubmitStatus = "idle" | "saving" | "retrying";
const FLUSH_MS = 5000;
const RETRY_MS = 3000;

function submissionKey(id: string): string {
  const storageKey = `peak-timed-submit:${id}`;
  const fallback = `timed-${id}`;
  try {
    const key = localStorage.getItem(storageKey) ?? fallback;
    localStorage.setItem(storageKey, key);
    return key;
  } catch {
    return fallback;
  }
}

export default function Runner({ module, initialState, api }: {
  module: TimedModule;
  initialState: RunnerState;
  api: Api;
}) {
  const router = useRouter();
  const [state, dispatch] = useReducer(
    (state: RunnerState, transition: (state: RunnerState) => RunnerState) => transition(state),
    initialState,
  );
  const latest = useRef(initialState);
  const mounted = useRef(false);
  const completed = useRef(false);
  const submitFlight = useRef<Promise<boolean> | null>(null);
  const submitKey = useRef<string | null>(null);
  const modalOpener = useRef<HTMLElement | null>(null);
  const referenceOpener = useRef<HTMLElement | null>(null);
  const keyHandler = useRef<(event: KeyboardEvent) => void>(() => {});
  const question = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [submission, setSubmission] = useState<SubmitStatus>("idle");
  const [maxWidth, setMaxWidth] = useState<number>(DESMOS.max);
  const [dragging, setDragging] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const desmosUsed = useRef(new Set<string>());

  useLayoutEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  // The reducer result also feeds the saver immediately, before React commits the render.
  // Sharing the snapshot keeps response identity intact when a PUT acknowledges older edits.
  const commit = useCallback((action: RunnerAction) => {
    const previous = latest.current;
    const next = reducer(previous, action);
    if (next !== previous) {
      latest.current = next;
      dispatch(current => current === previous ? next : reducer(current, action));
    }
    return next;
  }, []);
  const read = useCallback(() => latest.current, []);
  const onSaved = useCallback((body: SaveBody, savedSeq: number) => {
    if (mounted.current) commit({ type: "SAVE_SUCCESS", body, savedSeq });
  }, [commit]);
  const onSubmitted = useCallback(() => {
    if (!mounted.current || completed.current) return;
    completed.current = true;
    router.replace(timedReviewHref(module.id));
  }, [module.id, router]);
  const { flush, persist, notSaved } = useTimedSaver(module.id, api, read, onSaved, onSubmitted);

  const send = useCallback((action: RunnerAction) => {
    const previous = read();
    const next = commit({ ...action, now: action.now ?? Date.now() });
    if (previous.responses !== next.responses) void persist(next);
    return next;
  }, [commit, persist, read]);

  const checkpoint = useCallback(async () => {
    if (completed.current || submitFlight.current) return;
    // A navigation can join a save already in flight. Give its newer draft a turn, too.
    const saved = await flush();
    if (saved && mounted.current && !completed.current && !submitFlight.current && read().dirty.size) await flush();
  }, [flush, read]);

  useEffect(() => {
    const ticks = window.setInterval(() => {
      if (!completed.current) send({ type: "TICK", now: Date.now() });
    }, 1000);
    const autosave = window.setInterval(() => {
      if (!completed.current && !submitFlight.current) void flush();
    }, FLUSH_MS);
    function onVisibilityChange() {
      if (completed.current) return;
      const visible = !document.hidden;
      send({ type: "VISIBILITY", visible: visible && !submitFlight.current, now: Date.now() });
      if (!visible) void checkpoint();
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.clearInterval(ticks);
      window.clearInterval(autosave);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [checkpoint, flush, send]);

  const submit = useCallback(() => {
    if (completed.current) return Promise.resolve(true);
    if (submitFlight.current) return submitFlight.current;

    const attempt = async () => {
      setSubmission("saving");
      send({ type: "VISIBILITY", visible: false, now: Date.now() });
      try {
        // A prior PUT might have been in flight when Finish was confirmed.
        // Freeze edits and drain any remaining versions before POSTing.
        while (mounted.current && !completed.current && read().dirty.size) {
          const previousSeq = read().savedSeq;
          if (!await flush() && !completed.current && read().savedSeq === previousSeq) throw new Error("Draft save failed");
        }
        if (!mounted.current || completed.current) return true;

        submitKey.current ??= submissionKey(module.id);
        await api(`${timedModulePath(module.id)}/submit`, "POST", { idempotency_key: submitKey.current });
        if (mounted.current) {
          void persist({ ...read(), dirty: new Set() });
          onSubmitted();
        }
        return true;
      } catch {
        if (mounted.current && !completed.current) {
          send({ type: "VISIBILITY", visible: !document.hidden, now: Date.now() });
          setSubmission("retrying");
        }
        return false;
      }
    };
    submitFlight.current = attempt().finally(() => { submitFlight.current = null; });
    return submitFlight.current;
  }, [api, flush, module.id, onSubmitted, persist, read, send]);

  const expired = state.remaining === 0;
  useEffect(() => {
    if (!expired) return;
    let stopped = false;
    let timeout = 0;
    async function trySubmit() {
      const saved = await submit();
      if (!saved && !stopped) timeout = window.setTimeout(trySubmit, RETRY_MS);
    }
    void trySubmit();
    return () => {
      stopped = true;
      window.clearTimeout(timeout);
    };
  }, [expired, submit]);

  const math = module.section === "math";
  const currentId = state.items[state.current];
  const item = state.itemById[currentId];
  const response = state.responses[currentId];
  const modal = expired || state.finish || state.popover !== null;
  const finishOpen = expired || state.finish;
  const total = state.items.length;
  const cap = state.paced ? item?.cap_s : null;
  const answered = state.items.filter(id => hasAnswer(state.responses[id])).length;
  const flagged = state.items.filter(id => state.responses[id].flagged).length;
  const split = module.section === "rw" && Boolean(item?.passage);

  useLayoutEffect(() => {
    if (question.current) question.current.scrollTop = 0;
  }, [currentId]);

  useLayoutEffect(() => {
    const container = stage.current;
    if (!container) return;
    const resize = () => {
      const available = Math.max(DESMOS.min, Math.min(DESMOS.max, container.clientWidth - 440));
      setMaxWidth(available);
      if (read().desmos.width > available) commit({ type: "SET_DESMOS_WIDTH", width: available, max: available });
    };
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, [commit, read]);

  function act(action: RunnerAction, opener?: HTMLElement) {
    if (completed.current || submitFlight.current) return;
    const previous = read();
    const now = Date.now();
    if (remainingSeconds(previous.deadlineAt, now, previous.offset) <= 0) {
      send({ type: "TICK", now });
      return;
    }
    if (action.type === "BACK" && previous.current === 0) return;
    const focused = document.activeElement;
    const active = focused instanceof HTMLElement && focused !== document.body ? focused : null;
    const next = send({ ...action, now });
    if ((next.popover && next.popover !== previous.popover) || (next.finish && !previous.finish)) {
      modalOpener.current = opener ?? (active?.closest(".tr-popover") ? null : active);
    }
    if (next.reference && !previous.reference) referenceOpener.current = opener ?? active;

    const nextId = next.items[next.current];
    if (next.desmos.open && !previous.desmos.open && nextId && !desmosUsed.current.has(nextId)) {
      desmosUsed.current.add(nextId);
      void api(`${timedModulePath(module.id)}/desmos`, "POST", { item_id: nextId }).catch(() => {});
    }
    if (!next.desmos.open && previous.desmos.open) setDragging(false);

    if (action.type === "GO" || action.type === "NEXT" || action.type === "BACK" || action.type === "NUDGE_MOVE_ON") {
      void checkpoint();
    }

    const selected = next.responses[nextId];
    if (next.current !== previous.current) {
      setAnnouncement(`Question ${next.current + 1} of ${total}.${selected.flagged ? " Flagged." : ""}${hasAnswer(selected) ? ` Your answer is ${selected.answer}.` : ""}`);
    } else if (action.type === "SELECT" && selected?.answer !== previous.responses[nextId]?.answer) {
      setAnnouncement(`Answer ${action.letter} selected.`);
    } else if (action.type === "TOGGLE_STRIKE" && next.itemById[nextId]?.choices?.[action.letter] !== undefined) {
      setAnnouncement(`Choice ${action.letter} ${selected.eliminated.includes(action.letter) ? "crossed out" : "restored"}.`);
    }

    if (!next.finish && !next.popover && !previous.finish && !previous.popover && active) {
      const lostFocus = next.current !== previous.current || action.type === "DISMISS_NUDGE"
        || action.type === "TOGGLE_ELIMINATOR" || next.desmos.open !== previous.desmos.open;
      if (lostFocus) requestAnimationFrame(() => {
        if (document.activeElement !== document.body || active.isConnected && active.getClientRects().length) return;
        const fallback = active.closest(".tr-desmos, .tr-resizer") ? document.getElementById("tr-desmos-toggle")
          : active.closest(".tr-strike") ? document.getElementById("tr-elim") : question.current;
        fallback?.focus({ preventScroll: true });
      });
    }
  }

  useLayoutEffect(() => {
    keyHandler.current = event => {
      const current = read();
      if (current.finish || current.remaining === 0) {
        if (event.key === "Escape" && !event.defaultPrevented) {
          event.preventDefault();
          act({ type: "ESCAPE" });
        }
        return;
      }
      const currentItem = current.itemById[current.items[current.current]];
      handleKeyDown(event, current.popover, act, action => {
        if (action.type === "TOGGLE_DESMOS") return math;
        if (action.type === "SELECT" || action.type === "TOGGLE_ELIMINATOR") return currentItem?.format === "mc";
        return true;
      });
    };
  });
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => keyHandler.current(event);
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const go = (index: number) => act({ type: "GO", index });
  const closePopover = () => act({ type: "CLOSE_POPOVER" });
  const closeFinish = () => act({ type: "CLOSE_FINISH" });
  const toggleDesmos = () => act({ type: "TOGGLE_DESMOS" });

  return (
    <div className={`timed-runner tr-app${dragging ? " tr-is-resizing" : ""}`}
      style={{ "--desmos-w": `${state.desmos.width}px` } as CSSProperties} data-ref-open={state.reference || undefined}>
      <header className="tr-topbar" inert={modal}>
        <div className="tr-lead">
          <Icon name="mark" className="tr-mark" />
          <div className="tr-titles">
            <p className="tr-titles__module" title={module.label}>{module.label}</p>
            {item && <div className="tr-question-meta">
              <button className="tr-qtrigger" id="tr-qmenu-trigger" type="button" aria-haspopup="dialog"
                aria-expanded={state.popover === "menu"} aria-controls={state.popover === "menu" ? "tr-qmenu" : undefined}
                aria-keyshortcuts="M" onClick={event => act({ type: "TOGGLE_POPOVER", name: "menu" }, event.currentTarget)}>
                Question <span>{state.current + 1}</span> of {total}
                <Icon name="chevronDown" /><kbd className="tr-k" aria-hidden="true">M</kbd>
              </button>
              {cap != null && <span className="tr-cap" aria-label={`Question cap ${cap} seconds`}>{cap} s cap</span>}
            </div>}
          </div>
        </div>
        <Timer remaining={state.remaining} hidden={state.timerHidden} alert={state.five === "alert"}
          toggle={() => act({ type: "TOGGLE_TIMER" })} acknowledge={() => act({ type: "ACK_FIVE" })} />
        <div className="tr-tools">
          {math && <button className="tr-tool" id="tr-desmos-toggle" type="button" aria-pressed={state.desmos.open}
            aria-controls={state.desmos.open ? "tr-desmos" : undefined} aria-keyshortcuts="Shift+D" onClick={toggleDesmos}>
            <Icon name="graph" /><span className="tr-tool__label">Desmos</span><kbd className="tr-k" aria-hidden="true">⇧D</kbd>
          </button>}
          <button className="tr-tool" id="tr-ref-toggle" type="button" aria-haspopup="dialog" aria-expanded={state.reference}
            aria-controls={state.reference ? "tr-refsheet" : undefined} aria-keyshortcuts="R"
            onClick={event => act({ type: "TOGGLE_REFERENCE" }, event.currentTarget)}>
            <Icon name="reference" /><span className="tr-tool__label">Reference</span><kbd className="tr-k" aria-hidden="true">R</kbd>
          </button>
        </div>
      </header>

      <div className="tr-stage" ref={stage} inert={modal}>
        <Contour />
        {math && state.desmos.open && <DesmosPanel width={state.desmos.width} maxWidth={maxWidth}
          onResize={width => commit({ type: "SET_DESMOS_WIDTH", width, max: maxWidth })}
          onClose={toggleDesmos} onDrag={setDragging} />}
        <main className="tr-question" ref={question} tabIndex={-1} aria-labelledby={item ? "tr-question-heading" : undefined}>
          <div className="tr-question__frame">
            <div className="tr-question__inner" data-split={split || undefined}>
              {item ? <>
                <QuestionTools number={state.current + 1} flagged={response.flagged} seenBefore={item.seen_before}
                  eliminator={state.eliminator} multipleChoice={item.format === "mc"} act={act} />
                <div className="tr-question-layout">
                  {split && <Html html={item.passage} className="tr-passage tr-content" />}
                  <div className="tr-question-column">
                    <div className="tr-stem">
                      {!split && <Html html={item.passage} className="tr-passage tr-content" />}
                      <Html html={item.stem} className="tr-stem__text tr-content" />
                      {item.figures.map((figure, index) => figure.trimStart().startsWith("<")
                        ? <Html key={index} html={figure} className="tr-figure tr-content" />
                        // Figure sources are bank assets with their own dimensions.
                        // eslint-disable-next-line @next/next/no-img-element
                        : <div key={index} className="tr-figure"><img src={figure} alt={`Figure ${index + 1}`} /></div>)}
                    </div>
                    {item.format === "mc"
                      ? <Choices key={item.id} choices={item.choices} response={response} eliminator={state.eliminator}
                        select={letter => act({ type: "SELECT", letter })} strike={letter => act({ type: "TOGGLE_STRIKE", letter })} />
                      : <NumericEntry key={item.id} value={response.answer ?? ""}
                        onChange={entry => act({ type: "SET_ENTRY", entry })} />}
                    <Nudge state={state} moveOn={() => act({ type: "NUDGE_MOVE_ON" })} stay={() => act({ type: "DISMISS_NUDGE" })} />
                  </div>
                </div>
              </> : <p>No questions are available in this module.</p>}
            </div>
          </div>
        </main>
      </div>

      <BottomBar state={state} answered={answered} flagged={flagged} notSaved={notSaved} inert={modal}
        onMenu={opener => act({ type: "TOGGLE_POPOVER", name: "menu" }, opener)}
        onShortcuts={opener => act({ type: "TOGGLE_POPOVER", name: "legend" }, opener)}
        onBack={() => act({ type: "BACK" })} onNext={opener => act({ type: "NEXT" }, opener)} />

      {state.reference && <ReferenceSheet opener={referenceOpener} inert={modal} onClose={() => act({ type: "TOGGLE_REFERENCE" })} />}
      {modal && <div className={`tr-layer-backdrop${finishOpen ? " tr-layer-backdrop--dim" : ""}`} aria-hidden="true"
        onClick={finishOpen ? undefined : closePopover} />}
      {finishOpen ? <FinishDialog state={state} expired={expired} busy={submission === "saving"} retrying={submission === "retrying"}
        opener={modalOpener} onClose={closeFinish} onGo={go} onSubmit={() => { void submit(); }} />
        : state.popover === "menu" ? <QuestionMenu state={state} label={module.label} answered={answered} flagged={flagged}
          opener={modalOpener} onClose={closePopover} onGo={go} />
          : state.popover === "legend" ? <ShortcutsSheet math={math} opener={modalOpener} onClose={closePopover} /> : null}
      <p className="tr-sr-only" aria-live="polite" aria-atomic="true">{announcement}</p>
    </div>
  );
}
