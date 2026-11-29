import type { TimedModule, TimedResponse } from "../types.ts";

export type Responses = Record<string, TimedResponse>;
export type BufferState = {
  savedSeq: number;
  dirty: ReadonlySet<string>;
  responses: Responses;
};
export type SaveBody = { seq: number; responses: Responses };
type Save = (body: SaveBody) => Promise<{ saved_seq: number }>;

function unsentResponses({ dirty, responses }: BufferState): Responses {
  return Object.fromEntries(Array.from(dirty, id => [id, responses[id]]));
}

export function buildSaveBody(state: BufferState): SaveBody | null {
  return state.dirty.size ? { seq: state.savedSeq + 1, responses: unsentResponses(state) } : null;
}

export function acknowledgeSave<T extends BufferState>(state: T, body: SaveBody, savedSeq: number): T {
  if (savedSeq < body.seq || savedSeq < state.savedSeq) return state;
  // A higher server sequence means this PUT was ignored. Retry the same drafts at the next sequence.
  if (savedSeq > body.seq) return { ...state, savedSeq };
  if (body.seq === state.savedSeq) return state;
  // The reducer replaces edited responses. Keep any edit made while this snapshot was in flight.
  const dirty = new Set([...state.dirty].filter(id => state.responses[id] !== body.responses[id]));
  return { ...state, savedSeq, dirty };
}

export function mergeDrafts(
  server: Pick<TimedModule, "responses" | "saved_seq">,
  local: Responses = {},
): BufferState {
  return {
    savedSeq: server.saved_seq,
    responses: { ...server.responses, ...local },
    dirty: new Set(Object.keys(local)),
  };
}

export type DraftStorage = {
  get(moduleId: string): Promise<Responses | undefined>;
  put(moduleId: string, responses: Responses): Promise<void>;
  delete(moduleId: string): Promise<void>;
};

const STORE = "drafts";

function openDrafts(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("peak-timed", 1);
    let blocked = false;
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onblocked = () => {
      blocked = true;
      reject(new Error("Timed draft database is blocked"));
    };
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      if (blocked) request.result.close();
      else resolve(request.result);
    };
  });
}

async function withDraftStore<T>(
  mode: IDBTransactionMode,
  operation: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T | undefined> {
  try {
    const db = await openDrafts();
    try {
      return await new Promise<T>((resolve, reject) => {
        const transaction = db.transaction(STORE, mode);
        const request = operation(transaction.objectStore(STORE));
        transaction.oncomplete = () => resolve(request.result);
        transaction.onabort = () => reject(transaction.error);
      });
    } finally {
      db.close();
    }
  } catch {
    // Browsers can disable or block IndexedDB. The runner still saves to the server.
    return undefined;
  }
}

export const indexedDbDrafts: DraftStorage = {
  get: moduleId => withDraftStore<Responses>("readonly", store => store.get(moduleId)),
  async put(moduleId, responses) {
    await withDraftStore("readwrite", store => store.put(responses, moduleId));
  },
  async delete(moduleId) {
    await withDraftStore("readwrite", store => store.delete(moduleId));
  },
};

export function createSaveBuffer(moduleId: string, save: Save, storage: DraftStorage = indexedDbDrafts) {
  let storageWrite = Promise.resolve();
  let inFlight: Promise<boolean> | null = null;
  let retryBody: SaveBody | null = null;

  function persist(state: BufferState): Promise<void> {
    const responses = unsentResponses(state);
    const hasDrafts = state.dirty.size > 0;
    // Keep writes in snapshot order so an older write cannot replace a newer draft.
    storageWrite = storageWrite.then(() => hasDrafts
      ? storage.put(moduleId, responses)
      : storage.delete(moduleId)).catch(() => {});
    return storageWrite;
  }

  async function restore(server: Pick<TimedModule, "responses" | "saved_seq">): Promise<BufferState> {
    let local: Responses | undefined;
    try {
      local = await storage.get(moduleId);
    } catch {
      // Treat unavailable storage as an empty draft.
    }
    return mergeDrafts(server, local);
  }

  async function savePending(
    read: () => BufferState,
    onSaved: (body: SaveBody, savedSeq: number) => void,
  ): Promise<boolean> {
    const state = read();
    // A lost reply can follow a committed PUT. Reuse its exact payload at the same sequence.
    const body = retryBody && retryBody.seq > state.savedSeq ? retryBody : buildSaveBody(state);
    if (!body) return true;
    await persist(state);
    retryBody = body;
    let savedSeq: number;
    try {
      ({ saved_seq: savedSeq } = await save(body));
    } catch {
      return false;
    }
    if (savedSeq < body.seq) return false;
    retryBody = null;
    const written = persist(acknowledgeSave(read(), body, savedSeq));
    onSaved(body, savedSeq);
    await written;
    return savedSeq === body.seq;
  }

  return {
    restore,
    persist,
    // A false result leaves drafts pending so the caller can retry. Saves on this buffer share one flight.
    flush(read: () => BufferState, onSaved: (body: SaveBody, savedSeq: number) => void): Promise<boolean> {
      inFlight ??= savePending(read, onSaved).finally(() => { inFlight = null; });
      return inFlight;
    },
  };
}
