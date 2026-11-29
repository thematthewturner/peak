import type { TimedItem, TimedModule, TimedResponse } from "../types.ts";
import { acknowledgeSave, type BufferState, type SaveBody } from "./buffer.ts";
import { FIVE_ALERT_MS, FIVE_MINUTES, remainingSeconds, serverOffset } from "./clock.ts";

export const DESMOS = { min: 300, max: 720, initial: 400, step: 24 } as const;
export type Letter = "A" | "B" | "C" | "D";
export type Popover = "menu" | "legend";
type Nudge = "idle" | "shown" | "done";

export type RunnerState = BufferState & {
  items: string[];
  itemById: Record<string, TimedItem>;
  paced: boolean;
  nudgeAfterSeconds: number;
  nudges: Record<string, Nudge>;
  current: number;
  popover: Popover | null;
  finish: boolean;
  reference: boolean;
  desmos: { open: boolean; width: number };
  eliminator: boolean;
  timerHidden: boolean;
  five: "off" | "alert" | "ack";
  fiveAlertUntil: number | null;
  deadlineAt: string;
  offset: number;
  remaining: number;
  sampledAt: number;
  visible: boolean;
};

type Action =
  | { type: "TICK"; now: number }
  | { type: "VISIBILITY"; now: number; visible: boolean }
  | { type: "SELECT" | "TOGGLE_STRIKE"; letter: Letter }
  | { type: "SET_ENTRY"; entry: string }
  | { type: "GO"; index: number }
  | { type: "SET_DESMOS_WIDTH"; width: number; max: number }
  | { type: "TOGGLE_POPOVER"; name: Popover }
  | { type: "SAVE_SUCCESS"; body: SaveBody; savedSeq: number }
  | {
    type: "TOGGLE_ELIMINATOR" | "TOGGLE_FLAG" | "NEXT" | "BACK" | "NEXT_FLAGGED" |
      "TOGGLE_TIMER" | "ACK_FIVE" | "DISMISS_NUDGE" | "NUDGE_MOVE_ON" |
      "TOGGLE_DESMOS" | "TOGGLE_REFERENCE" | "CLOSE_POPOVER" | "CLOSE_FINISH" | "ESCAPE";
  };

// Stamp interactions with the same client clock as TICK to settle time up to that event.
// Dispatch VISIBILITY at each visibility change to stop and restart the per-item clock.
export type RunnerAction = Action & { now?: number };

export function hasAnswer(response: TimedResponse): boolean {
  return Boolean(response.answer?.trim());
}

function nudgeThreshold(paced: boolean, item: TimedItem, fallback: number): number {
  return paced ? item.cap_s ?? fallback : fallback;
}

export function createInitialState(
  module: TimedModule,
  clientNow: number,
  { visible = true, draft, serverSampleAt = clientNow }:
    { visible?: boolean; draft?: BufferState; serverSampleAt?: number } = {},
): RunnerState {
  const offset = serverOffset(module.server_now, serverSampleAt);
  const remaining = Math.max(0, remainingSeconds(module.deadline_at, clientNow, offset));
  const alert = remaining > 0 && remaining <= FIVE_MINUTES;
  const items = module.items.map(item => item.id);
  const source = draft?.responses ?? module.responses;
  const responses = Object.fromEntries(items.map(id => [id, source[id] ?? {
    answer: null, flagged: false, eliminated: [], elapsed_ms: 0, changes: 0,
  }]));
  const nudges = Object.fromEntries(module.items.map((item): [string, Nudge] => {
    const threshold = nudgeThreshold(module.kind === "paced", item, module.pace.nudge_s);
    // A resumed question that has already passed its threshold has had its nudge.
    return [item.id, responses[item.id].elapsed_ms >= threshold * 1000 ? "done" : "idle"];
  }));
  return {
    items,
    itemById: Object.fromEntries(module.items.map(item => [item.id, item])),
    paced: module.kind === "paced",
    nudgeAfterSeconds: module.pace.nudge_s,
    nudges,
    responses,
    dirty: new Set(items.filter(id => draft?.dirty.has(id))),
    savedSeq: draft?.savedSeq ?? module.saved_seq,
    current: 0,
    popover: null,
    finish: false,
    reference: false,
    desmos: { open: false, width: DESMOS.initial },
    eliminator: false,
    timerHidden: false,
    five: alert ? "alert" : "off",
    fiveAlertUntil: alert ? clientNow + FIVE_ALERT_MS : null,
    deadlineAt: module.deadline_at,
    offset,
    remaining,
    sampledAt: clientNow,
    visible,
  };
}

function patchResponse(state: RunnerState, id: string, patch: Partial<TimedResponse>): RunnerState {
  return {
    ...state,
    responses: { ...state.responses, [id]: { ...state.responses[id], ...patch } },
    dirty: state.dirty.has(id) ? state.dirty : new Set([...state.dirty, id]),
  };
}

function setNudge(state: RunnerState, id: string, nudge: Nudge): RunnerState {
  return state.nudges[id] === nudge ? state : { ...state, nudges: { ...state.nudges, [id]: nudge } };
}

function setAnswer(state: RunnerState, id: string, answer: string | null): RunnerState {
  const response = state.responses[id];
  if (response.answer === answer) return state;
  // Count replacements between two entered answers. A first answer or clearing an answer adds no change.
  const changes = response.changes + Number(hasAnswer(response) && Boolean(answer?.trim()));
  const eliminated = answer === null ? response.eliminated : response.eliminated.filter(letter => letter !== answer);
  return patchResponse(state, id, { answer, changes, eliminated });
}

function acknowledgeFive(state: RunnerState): RunnerState {
  return state.five === "alert" ? { ...state, five: "ack", fiveAlertUntil: null } : state;
}

function sampleClock(state: RunnerState, now: number): RunnerState {
  if (now <= state.sampledAt) return state;
  const remaining = Math.max(0, remainingSeconds(state.deadlineAt, now, state.offset));
  let next = { ...state, sampledAt: now, remaining };
  const id = state.items[state.current];
  const deadline = Date.parse(state.deadlineAt) - state.offset;
  const elapsed = Math.max(0, Math.min(now, deadline) - state.sampledAt);
  if (state.visible && id !== undefined && elapsed > 0) {
    const elapsed_ms = state.responses[id].elapsed_ms + elapsed;
    next = patchResponse(next, id, { elapsed_ms });
    const threshold = nudgeThreshold(state.paced, state.itemById[id], state.nudgeAfterSeconds);
    if (remaining > 0 && state.nudges[id] === "idle" && elapsed_ms >= threshold * 1000) {
      next = setNudge(next, id, "shown");
    }
  }
  if (state.five === "off" && remaining > 0 && remaining <= FIVE_MINUTES) {
    return { ...next, five: "alert", fiveAlertUntil: now + FIVE_ALERT_MS, timerHidden: false };
  }
  if (state.fiveAlertUntil !== null && (now >= state.fiveAlertUntil || remaining === 0)) {
    return acknowledgeFive(next);
  }
  return next;
}

export function nextFlagged(state: RunnerState): number | null {
  for (let distance = 1; distance < state.items.length; distance++) {
    const index = (state.current + distance) % state.items.length;
    if (state.responses[state.items[index]].flagged) return index;
  }
  return null;
}

export function nudgeCopy(state: RunnerState) {
  const id = state.items[state.current];
  if (id === undefined) return null;
  const response = state.responses[id];
  const { flagged } = response;
  const answered = hasAnswer(response);
  const item = state.itemById[id];
  const next = state.current + 1 < state.items.length ? state.current + 2 : null;
  const guess = item.format === "mc" ? "Put in your best guess (A–D)" : "Put in your best guess";
  let body;
  if (!answered && !flagged) body = `${guess}, flag it, and move on. It’ll still be here.`;
  else if (!answered) body = `${guess} and move on. The flag will bring you back.`;
  else if (!flagged) body = "Your answer’s in, so flag it and move on. Come back if there’s time.";
  else body = "It’s answered and flagged, so you’re safe to move on.";
  return {
    lead: `About ${nudgeThreshold(state.paced, item, state.nudgeAfterSeconds)} seconds on this one.`,
    body,
    action: next === null ? (flagged ? "Review questions" : "Flag and review")
      : `${flagged ? "Go" : "Flag and go"} to ${next}`,
    stay: "I’m close",
  };
}

function go(state: RunnerState, index: number): RunnerState {
  if (state.items.length === 0) return state;
  const current = Math.max(0, Math.min(state.items.length - 1, index));
  let next = state.popover === "menu" || state.finish
    ? { ...state, popover: null, finish: false }
    : state;
  if (current === state.current) return next;
  const id = state.items[state.current];
  if (state.nudges[id] === "shown") next = setNudge(next, id, "done");
  return { ...next, current };
}

export function reducer(state: RunnerState, action: RunnerAction): RunnerState {
  // Escape acts on exactly one layer, even if the five-minute alert is due to fold away.
  if (action.now !== undefined && action.type !== "ESCAPE" && action.type !== "SAVE_SUCCESS") {
    state = sampleClock(state, action.now);
  }
  const id = state.items[state.current];
  const item = state.itemById[id];
  const response = state.responses[id];

  switch (action.type) {
    case "TICK": return state;
    case "VISIBILITY": return state.visible === action.visible ? state : { ...state, visible: action.visible };
    case "SELECT":
      return item?.format === "mc" && item.choices?.[action.letter] !== undefined
        ? setAnswer(state, id, action.letter)
        : state;
    case "SET_ENTRY": {
      if (item?.format !== "numeric") return state;
      const entry = action.entry.slice(0, 40); // The draft endpoint accepts up to 40 characters.
      return setAnswer(state, id, entry || null);
    }
    case "TOGGLE_STRIKE": {
      const { letter } = action;
      if (item?.format !== "mc" || item.choices?.[letter] === undefined) return state;
      // With the eliminator off, an explicit strike turns it on and crosses the choice out.
      const strike = !state.eliminator || !response.eliminated.includes(letter);
      const eliminated = response.eliminated.filter(choice => choice !== letter);
      if (strike) eliminated.push(letter);
      const answer = strike && response.answer === letter ? null : response.answer;
      return patchResponse({ ...state, eliminator: true }, id, { eliminated, answer });
    }
    case "TOGGLE_ELIMINATOR": return { ...state, eliminator: !state.eliminator };
    case "TOGGLE_FLAG": return response ? patchResponse(state, id, { flagged: !response.flagged }) : state;
    case "GO": return go(state, action.index);
    case "NEXT": return state.current + 1 >= state.items.length
      ? { ...state, finish: true, popover: null }
      : go(state, state.current + 1);
    case "BACK": return state.current === 0 ? state : go(state, state.current - 1);
    case "NEXT_FLAGGED": {
      const index = nextFlagged(state);
      return index === null ? state : go(state, index);
    }
    case "TOGGLE_TIMER": return acknowledgeFive({ ...state, timerHidden: !state.timerHidden });
    case "ACK_FIVE": return acknowledgeFive(state);
    case "DISMISS_NUDGE": return response ? setNudge(state, id, "done") : state;
    case "NUDGE_MOVE_ON": {
      if (!response) return state;
      const flagged = response.flagged ? state : patchResponse(state, id, { flagged: true });
      const settled = setNudge(flagged, id, "done");
      return state.current + 1 >= state.items.length
        ? { ...settled, popover: "menu" }
        : go(settled, state.current + 1);
    }
    case "TOGGLE_DESMOS": return { ...state, desmos: { ...state.desmos, open: !state.desmos.open } };
    case "SET_DESMOS_WIDTH": {
      const width = Math.round(Math.max(DESMOS.min, Math.min(action.max, action.width)));
      return width === state.desmos.width ? state : { ...state, desmos: { ...state.desmos, width } };
    }
    case "TOGGLE_REFERENCE": return { ...state, reference: !state.reference };
    case "TOGGLE_POPOVER": return { ...state, popover: state.popover === action.name ? null : action.name };
    case "CLOSE_POPOVER": return state.popover ? { ...state, popover: null } : state;
    case "CLOSE_FINISH": return state.finish ? { ...state, finish: false } : state;
    case "ESCAPE":
      if (state.popover) return { ...state, popover: null };
      if (state.finish) return { ...state, finish: false };
      if (state.five === "alert") return acknowledgeFive(state);
      if (state.reference) return { ...state, reference: false };
      return state;
    case "SAVE_SUCCESS": return acknowledgeSave(state, action.body, action.savedSeq);
  }
}
