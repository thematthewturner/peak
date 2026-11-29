import type { Letter, Popover, RunnerAction } from "./store.ts";

type KeyEvent = Pick<KeyboardEvent, "key" | "code" | "metaKey" | "ctrlKey" | "altKey" | "shiftKey">;
type KeyBinding = {
  group: "Answer" | "Move" | "Tools" | "Help";
  keys: readonly string[];
  label: string;
  spoken?: string;
  repeat?: boolean;
  inPopover?: boolean;
  match: (event: KeyEvent) => boolean;
  action: (event: KeyEvent) => RunnerAction;
};

const noMods = (event: KeyEvent) => !event.metaKey && !event.ctrlKey && !event.altKey && !event.shiftKey;
const plain = (key: string) => (event: KeyEvent) => noMods(event) && event.key.toLowerCase() === key;

export const KEYMAP: readonly KeyBinding[] = [
  {
    group: "Answer", keys: ["A–D"], spoken: "A to D", label: "Choose an answer",
    match: event => noMods(event) && /^[abcd]$/i.test(event.key),
    action: event => ({ type: "SELECT", letter: event.key.toUpperCase() as Letter }),
  },
  {
    group: "Answer", keys: ["⌥", "A–D"], spoken: "Option plus A to D", label: "Cross out, or bring back",
    match: event => event.altKey && !event.metaKey && !event.ctrlKey && !event.shiftKey && /^Key[ABCD]$/.test(event.code),
    action: event => ({ type: "TOGGLE_STRIKE", letter: event.code.slice(3) as Letter }),
  },
  {
    group: "Answer", keys: ["E"], label: "Eliminator mode",
    match: plain("e"), action: () => ({ type: "TOGGLE_ELIMINATOR" }),
  },
  {
    group: "Answer", keys: ["F"], label: "Flag for review",
    match: plain("f"), action: () => ({ type: "TOGGLE_FLAG" }),
  },
  {
    group: "Move", keys: ["←"], spoken: "Left arrow", label: "Back", repeat: true,
    match: event => noMods(event) && event.key === "ArrowLeft", action: () => ({ type: "BACK" }),
  },
  {
    group: "Move", keys: ["→"], spoken: "Right arrow", label: "Next", repeat: true,
    match: event => noMods(event) && event.key === "ArrowRight", action: () => ({ type: "NEXT" }),
  },
  {
    group: "Move", keys: ["M"], label: "Question menu", inPopover: true,
    match: plain("m"), action: () => ({ type: "TOGGLE_POPOVER", name: "menu" }),
  },
  {
    group: "Tools", keys: ["⇧", "D"], spoken: "Shift D", label: "Desmos calculator",
    match: event => event.shiftKey && !event.metaKey && !event.ctrlKey && !event.altKey && event.key.toLowerCase() === "d",
    action: () => ({ type: "TOGGLE_DESMOS" }),
  },
  {
    group: "Tools", keys: ["R"], label: "Reference sheet",
    match: plain("r"), action: () => ({ type: "TOGGLE_REFERENCE" }),
  },
  {
    group: "Tools", keys: ["T"], label: "Hide or show the timer",
    match: plain("t"), action: () => ({ type: "TOGGLE_TIMER" }),
  },
  {
    group: "Help", keys: ["?"], spoken: "Question mark", label: "This list", inPopover: true,
    match: event => event.key === "?" && !event.metaKey && !event.ctrlKey,
    action: () => ({ type: "TOGGLE_POPOVER", name: "legend" }),
  },
  {
    group: "Help", keys: ["Esc"], spoken: "Escape", label: "Close what’s on top", inPopover: true,
    match: event => event.key === "Escape", action: () => ({ type: "ESCAPE" }),
  },
];

const CAPTURES_KEYS = 'textarea, select, [contenteditable]:not([contenteditable="false"]), [data-capture-keys], input:not([type="radio"])';
const NAV_KEY = /^(Arrow|Home$|End$)/;

export function handleKeyDown(
  event: KeyboardEvent,
  popover: Popover | null,
  dispatch: (action: RunnerAction) => void,
  accept: (action: RunnerAction) => boolean = () => true,
): void {
  if (event.defaultPrevented || event.isComposing) return;
  const binding = KEYMAP.find(candidate => candidate.match(event));
  if (!binding || (popover && !binding.inPopover)) return;
  const action = binding.action(event);
  const target = event.target;
  if (typeof Element !== "undefined" && target instanceof Element) {
    const numericShortcut = target.closest("[data-timed-entry]") &&
      (action.type === "ESCAPE" || action.type === "TOGGLE_STRIKE");
    if (!numericShortcut && target.closest(CAPTURES_KEYS)) return;
    if (NAV_KEY.test(event.key) && target.closest('[role="separator"], .qgrid, .tr-qgrid, [data-timed-scroll]')) return;
  }
  if (!accept(action)) return;
  event.preventDefault();
  if (!event.repeat || binding.repeat) dispatch(action);
}
