import assert from "node:assert/strict";
import { test } from "node:test";
import {
  acknowledgeSave, buildSaveBody, createSaveBuffer, mergeDrafts,
  type BufferState, type DraftStorage, type Responses, type SaveBody,
} from "./buffer.ts";

const answer = (value: string) => ({
  answer: value, flagged: false, elapsed_ms: 0, eliminated: [], changes: 0,
});
const server = { saved_seq: 0, responses: { a: answer("A"), b: answer("B") } };

function memoryStorage(): DraftStorage {
  const saved = new Map<string, Responses>();
  return {
    async get(id) { return saved.get(id); },
    async put(id, responses) { saved.set(id, responses); },
    async delete(id) { saved.delete(id); },
  };
}

test("restores local unsent items over server drafts and sends only those items", () => {
  const local = { a: answer("C"), c: answer("D") };
  const state = mergeDrafts(server, local);
  assert.deepEqual(state.responses, { ...local, b: server.responses.b });
  assert.deepEqual(buildSaveBody(state), { seq: 1, responses: local });
  assert.equal(buildSaveBody(mergeDrafts(server)), null);
});

test("an acknowledgement advances sequence and clears only the sent response versions", () => {
  const state = mergeDrafts(server, { a: answer("C"), b: answer("D") });
  const body = buildSaveBody(state)!;
  const edited = { ...state, responses: { ...state.responses, a: answer("B") } };
  const acknowledged = acknowledgeSave(edited, body, 1);
  assert.deepEqual(buildSaveBody(acknowledged), { seq: 2, responses: { a: answer("B") } });
  assert.strictEqual(acknowledgeSave(acknowledged, body, 1), acknowledged);
  const secondBody = buildSaveBody(acknowledged)!;
  assert.strictEqual(acknowledgeSave(acknowledged, secondBody, 1), acknowledged);
  const clean = acknowledgeSave(acknowledged, secondBody, 2);
  assert.equal(buildSaveBody(clean), null);
  assert.strictEqual(acknowledgeSave(clean, body, 1), clean);
  assert.deepEqual([...state.dirty], ["a", "b"]);
});

test("a higher sequence keeps ignored drafts pending at the new sequence", async () => {
  const storage = memoryStorage();
  let state = mergeDrafts(server, { a: answer("D") });
  const buffer = createSaveBuffer("module", async body => {
    assert.equal(body.seq, 1);
    return { saved_seq: 7 };
  }, storage);
  const result = await buffer.flush(() => state, (body, seq) => {
    state = acknowledgeSave(state, body, seq);
  });
  assert.equal(result, false);
  assert.deepEqual(buildSaveBody(state), { seq: 8, responses: { a: answer("D") } });
  assert.deepEqual(await storage.get("module"), { a: answer("D") });
});

test("failed saves keep sequence and dirty drafts, then retry the same body after a lost reply", async () => {
  const storage = memoryStorage();
  const calls: SaveBody[] = [];
  let serverSeq = 0;
  let serverDrafts = server.responses;
  const buffer = createSaveBuffer("module", async body => {
    calls.push(body);
    if (body.seq > serverSeq) {
      serverSeq = body.seq;
      serverDrafts = { ...serverDrafts, ...body.responses };
    }
    if (calls.length === 1) throw new Error("Connection lost after commit");
    return { saved_seq: serverSeq };
  }, storage);
  const local = { a: answer("C") };
  let state = mergeDrafts(server, local);
  const flush = () => buffer.flush(() => state, (body, seq) => {
    state = acknowledgeSave(state, body, seq);
  });

  assert.equal(await flush(), false);
  assert.equal(state.savedSeq, 0);
  assert.deepEqual([...state.dirty], ["a"]);
  assert.deepEqual(await storage.get("module"), local);
  assert.deepEqual(await buffer.restore(server), state);

  state = { ...state, responses: { ...state.responses, a: answer("D") } };
  assert.equal(await flush(), true);
  assert.deepEqual(calls[1], calls[0]);
  assert.deepEqual(await storage.get("module"), { a: answer("D") });
  assert.deepEqual(buildSaveBody(state), { seq: 2, responses: { a: answer("D") } });

  assert.equal(await flush(), true);
  assert.equal(state.savedSeq, 2);
  assert.equal(state.dirty.size, 0);
  assert.deepEqual(serverDrafts, { a: answer("D"), b: answer("B") });
  assert.equal(await storage.get("module"), undefined);
});

test("concurrent flush calls share one PUT and retain edits made during it", async () => {
  const storage = memoryStorage();
  let state = mergeDrafts(server, { a: answer("D") });
  const started = Promise.withResolvers<void>();
  const reply = Promise.withResolvers<{ saved_seq: number }>();
  const buffer = createSaveBuffer("module", body => {
    assert.equal(body.seq, 1);
    started.resolve();
    return reply.promise;
  }, storage);
  const flush = () => buffer.flush(() => state, (body, seq) => {
    state = acknowledgeSave(state, body, seq);
  });
  const first = flush();
  await started.promise;
  assert.strictEqual(flush(), first);
  state = { ...state, responses: { ...state.responses, a: answer("B") } };
  await buffer.persist(state);
  reply.resolve({ saved_seq: 1 });
  assert.equal(await first, true);
  assert.deepEqual(buildSaveBody(state), { seq: 2, responses: { a: answer("B") } });
  assert.deepEqual(await storage.get("module"), { a: answer("B") });
});

test("a storage failure still permits a server save", async () => {
  const blocked = async () => { throw new Error("Storage unavailable"); };
  const buffer = createSaveBuffer(
    "module", async body => ({ saved_seq: body.seq }),
    { get: blocked, put: blocked, delete: blocked },
  );
  let state: BufferState = await buffer.restore(server);
  assert.deepEqual(state, mergeDrafts(server));
  state = { ...state, dirty: new Set(["a"]) };
  const result = await buffer.flush(() => state, (body, seq) => {
    state = acknowledgeSave(state, body, seq);
  });
  assert.equal(result, true);
  assert.equal(state.savedSeq, 1);
  assert.equal(state.dirty.size, 0);
});
