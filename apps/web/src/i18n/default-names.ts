type Translate = (source: string, vars?: Record<string, string | number>) => string;

/** Names the editor gives new tracks; stored in English in the project, shown in the UI language. */
const DEFAULT_TRACK_NAMES = new Set(["Titles", "B-roll", "Main", "Dialogue", "Music", "Captions"]);
const DEFAULT_SEQUENCE = /^Sequence (\d+)$/;

/**
 * Show a default track or sequence name in the UI language. Names the user typed are returned as they are,
 * and the stored name never changes, so projects stay identical whatever language opened them.
 */
export function displayDefaultName(name: string, t: Translate): string {
  const sequence = DEFAULT_SEQUENCE.exec(name);
  if (sequence) return t("Sequence {number}", { number: sequence[1] });
  return DEFAULT_TRACK_NAMES.has(name) ? t(name) : name;
}
