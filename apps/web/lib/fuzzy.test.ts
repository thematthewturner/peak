import assert from "node:assert/strict";
import { test } from "node:test";
import { fuzzyMatch } from "./fuzzy.ts";

test("matches a case-insensitive subsequence and returns display offsets", () => {
  assert.deepEqual(fuzzyMatch("  S Ts ", "Stats")?.indices, [0, 1, 4]);
  assert.deepEqual(fuzzyMatch("td", "Today")?.indices, [0, 2]);
  assert.deepEqual(fuzzyMatch("  ", "Today"), { score: 0, indices: [] });
  assert.equal(fuzzyMatch("dt", "Today"), null);
  assert.equal(fuzzyMatch("tt", "Today"), null);
});

test("ranks prefixes, word starts and consecutive matches higher", () => {
  assert.ok(fuzzyMatch("car", "Cards")!.score > fuzzyMatch("car", "Due cards")!.score);
  assert.ok(fuzzyMatch("car", "My cards")!.score > fuzzyMatch("car", "Discard")!.score);
  assert.ok(fuzzyMatch("rw", "Rwanda")!.score > fuzzyMatch("rw", "Raw")!.score);
});

test("finds a better run later in the candidate", () => {
  assert.deepEqual(fuzzyMatch("act", "scattered action")?.indices, [10, 11, 12]);
});
