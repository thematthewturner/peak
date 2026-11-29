import assert from "node:assert/strict";
import { test } from "node:test";
import { defaultPath, orderedSolutions, tabKey, type Solution } from "./solutions.ts";

const desmos: Solution = { path: "desmos", steps: ["Graph both sides."], faster: true };
const algebra: Solution = { path: "algebra", steps: ["Square both sides.", "Plug back in."], faster: false };

test("algebra comes first whatever the server order", () => {
  assert.deepEqual(orderedSolutions([desmos, algebra]).map((s) => s.path), ["algebra", "desmos"]);
});

test("opens on the faster path", () => {
  assert.equal(defaultPath(orderedSolutions([desmos, algebra])), "desmos");
  assert.equal(defaultPath(orderedSolutions([{ ...algebra, faster: true }, { ...desmos, faster: false }])), "algebra");
});

test("missing, empty or unknown paths are dropped", () => {
  assert.deepEqual(orderedSolutions(undefined), []);
  assert.equal(defaultPath([]), null);
  const odd = [{ path: "calculator", steps: ["x"], faster: true } as unknown as Solution, { ...algebra, steps: [] }];
  assert.deepEqual(orderedSolutions(odd), []);
});

test("Enter and Space stay on the tab; arrows move between tabs", () => {
  assert.equal(tabKey("Enter"), "activate");
  assert.equal(tabKey(" "), "activate");
  assert.equal(tabKey("ArrowLeft"), "prev");
  assert.equal(tabKey("ArrowRight"), "next");
  assert.equal(tabKey("a"), null);
});
