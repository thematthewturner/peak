import assert from "node:assert/strict";
import { test } from "node:test";
import type { TimedItem, TimedModule, TimedResponse } from "../types.ts";
import { mergeDrafts } from "./buffer.ts";
import { FIVE_ALERT_MS } from "./clock.ts";
import { createInitialState, hasAnswer, nextFlagged, nudgeCopy, reducer } from "./store.ts";

const loadAt = Date.parse("2026-11-28T18:00:00Z");
const serverNow = "2026-11-28T18:00:30Z";

function question(id: string, fields: Partial<TimedItem> = {}): TimedItem {
  return {
    id, format: "mc", skill_id: null, difficulty: null, passage: null, stem: null,
    figures: [], choices: { A: "1", B: "2", C: "3", D: "4" }, seen_before: false, cap_s: null, version: 1,
    ...fields,
  };
}

function moduleView(fields: Partial<TimedModule> = {}): TimedModule {
  return {
    id: "module", section: "math", kind: "module", label: "Math · Module 1 of 2",
    seconds_total: 900, started_at: serverNow, server_now: serverNow, deadline_at: "2026-11-28T18:15:30Z",
    per_item_cap_s: null, pace: { target_s: 95, nudge_s: 60 }, submitted: false, review: null,
    items: [question("z"), question("a", { format: "numeric", choices: null }), question("m")],
    responses: {}, saved_seq: 0, ...fields,
  };
}

const response = (fields: Partial<TimedResponse> = {}): TimedResponse =>
  ({ answer: null, eliminated: [], flagged: false, elapsed_ms: 0, changes: 0, ...fields });

test("counts answer replacements and leaves earlier reducer states intact", () => {
  const initial = createInitialState(moduleView(), loadAt);
  const first = reducer(initial, { type: "SELECT", letter: "A" });
  assert.equal(first.responses.z.changes, 0);
  assert.strictEqual(reducer(first, { type: "SELECT", letter: "A" }), first);
  const second = reducer(first, { type: "SELECT", letter: "B" });
  assert.equal(second.responses.z.changes, 1);
  const cleared = reducer(second, { type: "TOGGLE_STRIKE", letter: "B" });
  assert.equal(cleared.responses.z.answer, null);
  assert.equal(cleared.responses.z.changes, 1);
  const reselected = reducer(cleared, { type: "SELECT", letter: "B" });
  assert.deepEqual(reselected.responses.z, response({ answer: "B", changes: 1 }));
  assert.deepEqual(initial.responses.z, response());
  assert.deepEqual([...initial.dirty], []);
  assert.deepEqual([...reselected.dirty], ["z"]);
});

test("stores numeric entry and counts edits between nonblank answers", () => {
  let state = reducer(createInitialState(moduleView(), loadAt), { type: "GO", index: 1 });
  state = reducer(state, { type: "SET_ENTRY", entry: "1/" });
  assert.deepEqual(state.responses.a, response({ answer: "1/" }));
  state = reducer(state, { type: "SET_ENTRY", entry: "1/2" });
  assert.equal(state.responses.a.changes, 1);
  assert.strictEqual(reducer(state, { type: "SELECT", letter: "A" }), state);
  assert.strictEqual(reducer(state, { type: "TOGGLE_STRIKE", letter: "D" }), state);
  state = reducer(state, { type: "SET_ENTRY", entry: "" });
  assert.deepEqual(state.responses.a, response({ changes: 1 }));
  state = reducer(state, { type: "SET_ENTRY", entry: "  " });
  assert.equal(state.responses.a.answer, "  ");
  assert.equal(hasAnswer(state.responses.a), false);
  state = reducer(state, { type: "SET_ENTRY", entry: "0".repeat(50) });
  assert.equal(state.responses.a.answer, "0".repeat(40));
});

test("elimination mode and strikes on other choices never cross out D", () => {
  let state = reducer(createInitialState(moduleView(), loadAt), { type: "TOGGLE_ELIMINATOR" });
  for (const letter of ["A", "B", "C"] as const) {
    state = reducer(state, { type: "TOGGLE_STRIKE", letter });
  }
  state = reducer(state, { type: "TICK", now: loadAt + 60_000 });
  assert.deepEqual(state.responses.z.eliminated, ["A", "B", "C"]);
  state = reducer(state, { type: "TOGGLE_STRIKE", letter: "D" });
  assert.deepEqual(state.responses.z.eliminated, ["A", "B", "C", "D"]);
  state = reducer(state, { type: "TOGGLE_STRIKE", letter: "D" });
  assert.deepEqual(state.responses.z.eliminated, ["A", "B", "C"]);
});

test("Escape closes the popover, five-minute alert and reference one at a time", () => {
  let state = createInitialState(moduleView({ deadline_at: "2026-11-28T18:05:31Z" }), loadAt);
  state = reducer(state, { type: "TOGGLE_TIMER" });
  state = reducer(state, { type: "TICK", now: loadAt + 1_000 });
  assert.equal(state.remaining, 300);
  assert.equal(state.timerHidden, false);
  assert.equal(state.five, "alert");
  state = reducer(state, { type: "TOGGLE_DESMOS" });
  state = reducer(state, { type: "TOGGLE_REFERENCE" });
  state = reducer(state, { type: "TOGGLE_POPOVER", name: "legend" });
  state = reducer(state, { type: "ESCAPE", now: loadAt + 1_000 + FIVE_ALERT_MS });
  assert.equal(state.popover, null);
  assert.equal(state.five, "alert");
  assert.equal(state.reference, true);
  state = reducer(state, { type: "ESCAPE" });
  assert.equal(state.five, "ack");
  assert.equal(state.reference, true);
  state = reducer(state, { type: "ESCAPE" });
  assert.equal(state.reference, false);
  assert.equal(state.desmos.open, true);
  assert.strictEqual(reducer(state, { type: "ESCAPE" }), state);
});

test("the five-minute alert folds away once after its display interval", () => {
  let state = createInitialState(moduleView({ deadline_at: "2026-11-28T18:05:30Z" }), loadAt);
  assert.equal(state.five, "alert");
  state = reducer(state, { type: "TICK", now: loadAt + FIVE_ALERT_MS - 1 });
  assert.equal(state.five, "alert");
  state = reducer(state, { type: "TICK", now: loadAt + FIVE_ALERT_MS });
  assert.equal(state.five, "ack");
  state = reducer(state, { type: "TOGGLE_TIMER", now: loadAt + FIVE_ALERT_MS + 1 });
  state = reducer(state, { type: "TICK", now: loadAt + FIVE_ALERT_MS + 1_000 });
  assert.equal(state.five, "ack");
  assert.equal(state.timerHidden, true);
});

test("nudge uses each item's threshold and offers the reference actions", () => {
  const mod = moduleView({
    kind: "paced", items: [question("z", { cap_s: 45 }), question("a"), question("m")],
  });
  const initial = createInitialState(mod, loadAt);
  const early = reducer(initial, { type: "TICK", now: loadAt + 44_999 });
  assert.equal(early.nudges.z, "idle");
  const shown = reducer(early, { type: "TICK", now: loadAt + 45_000 });
  assert.equal(shown.nudges.z, "shown");
  assert.equal(nudgeCopy(shown)?.action, "Flag and go to 2");
  assert.equal(nudgeCopy(shown)?.stay, "I’m close");

  const dismissed = reducer(shown, { type: "DISMISS_NUDGE" });
  assert.equal(dismissed.current, 0);
  assert.equal(dismissed.responses.z.flagged, false);
  assert.equal(reducer(dismissed, { type: "TICK", now: loadAt + 46_000 }).nudges.z, "done");

  const moved = reducer(shown, { type: "NUDGE_MOVE_ON" });
  assert.equal(moved.current, 1);
  assert.equal(moved.responses.z.flagged, true);
  assert.equal(moved.responses.z.answer, null);
  assert.equal(moved.nudges.z, "done");
  const wentBack = reducer(reducer(shown, { type: "NEXT" }), { type: "BACK" });
  assert.equal(wentBack.nudges.z, "done");
  assert.equal(reducer(moved, { type: "TICK", now: loadAt + 104_999 }).nudges.a, "idle");
  assert.equal(reducer(moved, { type: "TICK", now: loadAt + 105_000 }).nudges.a, "shown");
});

test("final Next opens the finish step and the final nudge opens the question menu", () => {
  let state = reducer(createInitialState(moduleView(), loadAt), { type: "GO", index: 9 });
  assert.equal(state.current, 2);
  const reviewed = reducer(state, { type: "NEXT" });
  assert.equal(reviewed.finish, true);
  assert.equal(reviewed.current, 2);
  assert.equal(reducer(reviewed, { type: "ESCAPE" }).finish, false);
  assert.equal(reducer(reviewed, { type: "GO", index: 0 }).finish, false);
  state = reducer(state, { type: "TICK", now: loadAt + 60_000 });
  assert.equal(nudgeCopy(state)?.action, "Flag and review");
  state = reducer(state, { type: "NUDGE_MOVE_ON" });
  assert.equal(state.popover, "menu");
  assert.equal(state.current, 2);
  assert.equal(state.responses.m.flagged, true);
  assert.equal(state.nudges.m, "done");
});

test("next flagged wraps in test order and skips the current question", () => {
  let state = createInitialState(moduleView({
    responses: { m: response({ flagged: true }), z: response({ flagged: true }) },
  }), loadAt);
  assert.deepEqual(state.items, ["z", "a", "m"]);
  assert.equal(nextFlagged(state), 2);
  state = reducer(state, { type: "NEXT_FLAGGED" });
  assert.equal(state.current, 2);
  assert.equal(nextFlagged(state), 0);
  state = reducer(state, { type: "TOGGLE_FLAG" });
  state = reducer(state, { type: "NEXT_FLAGGED" });
  assert.equal(nextFlagged(state), null);
});

test("time resumes from saved values and charges only the current visible item until the deadline", () => {
  const mod = moduleView({
    responses: { z: response({ elapsed_ms: 3_200 }), a: response({ elapsed_ms: 60_000 }) },
    deadline_at: "2026-11-28T18:00:40Z",
    saved_seq: 6,
  });
  let state = createInitialState(mod, loadAt);
  assert.equal(state.responses.z.elapsed_ms, 3_200);
  assert.equal(state.nudges.a, "done");
  assert.equal(state.savedSeq, 6);
  assert.equal(state.dirty.size, 0);
  state = reducer(state, { type: "NEXT", now: loadAt + 250 });
  state = reducer(state, { type: "VISIBILITY", visible: false, now: loadAt + 750 });
  state = reducer(state, { type: "TICK", now: loadAt + 5_000 });
  assert.equal(state.visible, false);
  assert.equal(state.remaining, 5);
  state = reducer(state, { type: "VISIBILITY", visible: true, now: loadAt + 6_000 });
  state = reducer(state, { type: "TICK", now: loadAt + 12_000 });
  assert.equal(state.remaining, 0);
  assert.equal(state.responses.z.elapsed_ms, 3_450);
  assert.equal(state.responses.a.elapsed_ms, 64_500);
  assert.equal(state.responses.m.elapsed_ms, 0);
  assert.deepEqual([...state.dirty], ["z", "a"]);
});

test("restored local responses retain their dirty state and elapsed time", () => {
  const mod = moduleView({ responses: { z: response({ elapsed_ms: 3_200 }) }, saved_seq: 6 });
  const draft = mergeDrafts(mod, { z: response({ answer: "D", elapsed_ms: 4_000 }) });
  const state = createInitialState(mod, loadAt, { draft, visible: false });
  const hidden = reducer(state, { type: "TICK", now: loadAt + 1_000 });
  assert.deepEqual(hidden.responses.z, response({ answer: "D", elapsed_ms: 4_000 }));
  assert.deepEqual([...hidden.dirty], ["z"]);
  assert.equal(hidden.savedSeq, 6);
});

test("waiting for restored drafts does not extend the server deadline", () => {
  const mod = moduleView({ deadline_at: "2026-11-28T18:00:40Z" });
  const state = createInitialState(mod, loadAt + 2_000, { serverSampleAt: loadAt });
  assert.equal(state.remaining, 8);
  assert.equal(state.responses.z.elapsed_ms, 0);
});
