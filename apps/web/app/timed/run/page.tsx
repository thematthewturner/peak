"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import Runner from "@/components/timed/Runner";
import { timedModulePath, timedReviewHref } from "@/components/timed/useTimedSaver";
import { useSession } from "@/lib/me";
import { indexedDbDrafts, mergeDrafts } from "@/lib/timed/buffer";
import { createInitialState, type RunnerState } from "@/lib/timed/store";
import type { TimedModule } from "@/lib/types";

type Loaded = { module: TimedModule; initialState: RunnerState };

function LoadRunner({ id }: { id: string }) {
  const { api, me } = useSession();
  const router = useRouter();
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!me) return;
    let cancelled = false;
    async function load() {
      try {
        const timedModule = await api<TimedModule>(timedModulePath(id));
        const serverSampleAt = Date.now();
        if (cancelled) return;
        if (timedModule.submitted) {
          void indexedDbDrafts.delete(id);
          router.replace(timedReviewHref(id));
          return;
        }
        const local = await indexedDbDrafts.get(id);
        if (!cancelled) setLoaded({
          module: timedModule,
          initialState: createInitialState(timedModule, Date.now(), {
            draft: mergeDrafts(timedModule, local), serverSampleAt, visible: !document.hidden,
          }),
        });
      } catch (error) {
        if (!cancelled) setError(error instanceof Error ? error.message : "Couldn’t load the module.");
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [api, attempt, id, me, router]);

  if (loaded) return <Runner {...loaded} api={api} />;
  if (!error) return <RunnerNotice>Loading module…</RunnerNotice>;
  return (
    <RunnerNotice>
      <p role="alert">{error}</p>
      <button className="tr-btn tr-btn--secondary" type="button" onClick={() => {
        setError("");
        setAttempt(value => value + 1);
      }}>Try again</button>
    </RunnerNotice>
  );
}

function RunnerNotice({ children }: { children: React.ReactNode }) {
  return <main className="timed-runner"><div className="tr-load">{children}</div></main>;
}

function TimedRun() {
  const id = useSearchParams().get("id");
  return id ? <LoadRunner key={id} id={id} /> : <RunnerNotice>No module was specified.</RunnerNotice>;
}

export default function Page() {
  return <Suspense fallback={<RunnerNotice>Loading module…</RunnerNotice>}><TimedRun /></Suspense>;
}
