import assert from "node:assert/strict";
import { test } from "node:test";
import { handleKeyDown, KEYMAP } from "./keys.ts";
import type { Popover, RunnerAction } from "./store.ts";

type KeyEvent = Parameters<(typeof KEYMAP)[number]["match"]>[0];

function key(key: string, modifiers: Partial<KeyEvent> = {}): KeyEvent {
  return { key, code: "", altKey: false, shiftKey: false, ctrlKey: false, metaKey: false, ...modifiers };
}

function matchingAction(event: KeyEvent) {
  const matches = KEYMAP.filter(binding => binding.match(event));
  assert.ok(matches.length <= 1);
  return matches[0]?.action(event);
}

test("D selects, Shift+D opens Desmos and Option+D strikes by physical key", () => {
  assert.deepEqual(matchingAction(key("d")), { type: "SELECT", letter: "D" });
  assert.deepEqual(matchingAction(key("D", { shiftKey: true })), { type: "TOGGLE_DESMOS" });
  for (const letter of ["A", "B", "C", "D"]) {
    assert.deepEqual(matchingAction(key("Dead", { altKey: true, code: `Key${letter}` })), {
      type: "TOGGLE_STRIKE", letter,
    });
  }
  assert.equal(matchingAction(key("d", { altKey: true, code: "KeyF" })), undefined);
  assert.equal(matchingAction(key("d", { metaKey: true })), undefined);
});

test("reference, shortcuts and Escape use the prototype's modifier rules", () => {
  assert.deepEqual(matchingAction(key("r")), { type: "TOGGLE_REFERENCE" });
  assert.equal(matchingAction(key("R", { shiftKey: true })), undefined);
  assert.deepEqual(matchingAction(key("?", { shiftKey: true })), { type: "TOGGLE_POPOVER", name: "legend" });
  assert.equal(matchingAction(key("?", { ctrlKey: true })), undefined);
  assert.deepEqual(matchingAction(key("Escape", { shiftKey: true })), { type: "ESCAPE" });
  for (const digit of ["5", "9"]) assert.equal(matchingAction(key(digit)), undefined);
});

test("only navigation repeats and only layer shortcuts run inside a popover", () => {
  function run(keyName: string, popover: Popover | null, repeat: boolean) {
    let prevented = false;
    const actions: RunnerAction[] = [];
    const event = {
      ...key(keyName), repeat, defaultPrevented: false, isComposing: false, target: null,
      preventDefault() { prevented = true; },
    } as KeyboardEvent;
    handleKeyDown(event, popover, action => actions.push(action));
    return { actions, prevented };
  }
  assert.deepEqual(run("ArrowRight", null, true), { actions: [{ type: "NEXT" }], prevented: true });
  assert.deepEqual(run("f", null, true), { actions: [], prevented: true });
  assert.deepEqual(run("ArrowRight", "menu", false), { actions: [], prevented: false });
  assert.deepEqual(run("Escape", "menu", false), { actions: [{ type: "ESCAPE" }], prevented: true });
});
