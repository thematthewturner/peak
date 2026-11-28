"use client";

import Shell from "@/components/Shell";
import { useSession } from "@/lib/me";

export default function Page() {
  const { api, me } = useSession();
  return <Shell api={api} me={me}><div className="view"><h1 className="title">Module review</h1></div></Shell>;
}
