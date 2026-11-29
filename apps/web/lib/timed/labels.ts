import type { Kind, TimedModule } from "../types";

export const TIMED_SECTIONS = {
  math: "Math",
  rw: "Reading & Writing",
} satisfies Record<TimedModule["section"], string>;

export const TIMED_KIND_NAMES = {
  paced: "paced set",
  micro: "timed micro-set",
  module: "full module",
  hard_m2: "Hard Module 2",
} satisfies Record<Kind, string>;
