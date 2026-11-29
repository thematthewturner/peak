export type FuzzyMatch = { score: number; indices: number[] };

export function fuzzyMatch(query: string, candidate: string): FuzzyMatch | null {
  const needle = query.toLowerCase().replace(/\s+/g, "");
  const text = candidate.toLowerCase();
  if (!needle) return { score: 0, indices: [] };

  let best: FuzzyMatch | null = null;
  // A later word can give a tighter match than the first occurrence.
  for (let start = text.indexOf(needle[0]); start !== -1; start = text.indexOf(needle[0], start + 1)) {
    let score = start === 0 ? 12 : -start;
    const indices: number[] = [];
    let previous = start - 1;
    for (let i = 0; i < needle.length; i++) {
      const index = text.indexOf(needle[i], previous + 1);
      if (index === -1) break;

      if (index === 0 || /[\s\p{P}]/u.test(text[index - 1])) score += 7;
      if (i > 0) score += index === previous + 1 ? 5 : -(index - previous - 1);
      indices.push(index);
      previous = index;
    }
    if (indices.length === needle.length && (!best || score > best.score)) best = { score, indices };
  }
  return best;
}
