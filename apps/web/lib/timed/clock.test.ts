import assert from "node:assert/strict";
import { test } from "node:test";
import { formatClock, remainingSeconds, serverOffset } from "./clock.ts";

test("remaining time follows the server deadline despite fast or slow client clocks", () => {
  const serverNow = "2026-11-28T18:00:00.500Z";
  const deadline = "2026-11-28T18:05:00.500Z";
  for (const clientSkew of [-60_000, 90_000]) {
    const loadAt = Date.parse(serverNow) + clientSkew;
    const offset = serverOffset(serverNow, loadAt);
    assert.equal(offset, -clientSkew);
    assert.equal(remainingSeconds(deadline, loadAt, offset), 300);
    assert.equal(remainingSeconds(deadline, loadAt + 2_750, offset), 297.25);
    assert.equal(remainingSeconds(deadline, loadAt + 301_000, offset), -1);
  }
});

test("clock stays on its last second until the deadline", () => {
  assert.equal(formatClock(300), "5:00");
  assert.equal(formatClock(61), "1:01");
  assert.equal(formatClock(0.25), "0:01");
  assert.equal(formatClock(-0.25), "0:00");
});
