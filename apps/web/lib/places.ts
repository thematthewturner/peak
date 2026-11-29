export const PLACES = [
  { key: "today", label: "Today", href: "/today/", aliases: ["home"] },
  { key: "practice", label: "Practice", href: "/practice/", aliases: [] },
  { key: "fixes", label: "Fixes", href: "/fixes/", aliases: ["mistakes"] },
  { key: "cards", label: "Cards", href: "/cards/", aliases: ["flashcards"] },
  { key: "progress", label: "Progress", href: "/progress/", aliases: ["stats"] },
  { key: "timed", label: "Timed", href: "/timed/", aliases: ["exam", "test"] },
] as const;
