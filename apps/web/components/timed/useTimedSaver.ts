import { useCallback, useState } from "react";
import type { Api } from "@/lib/api";
import { ApiError } from "@/lib/session";
import { createSaveBuffer, type BufferState, type SaveBody } from "@/lib/timed/buffer";

export function timedModulePath(id: string) {
  return `/timed/modules/${encodeURIComponent(id)}`;
}

export function timedRunHref(id: string) {
  return `/timed/run/?id=${encodeURIComponent(id)}`;
}

export function timedReviewHref(id: string) {
  return `/timed/review/?id=${encodeURIComponent(id)}`;
}

export function useTimedSaver(
  id: string,
  api: Api,
  read: () => BufferState,
  onSaved: (body: SaveBody, seq: number) => void,
  onSubmitted: () => void,
) {
  const [notSaved, setNotSaved] = useState(false);
  const [buffer] = useState(() => createSaveBuffer(id, async body => {
    try {
      return await api<{ saved_seq: number }>(`${timedModulePath(id)}/responses`, "PUT", body);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) onSubmitted();
      throw error;
    }
  }));

  const flush = useCallback(async () => {
    const saved = await buffer.flush(read, onSaved);
    setNotSaved(!saved);
    return saved;
  }, [buffer, read, onSaved]);

  return { flush, persist: buffer.persist, notSaved };
}
