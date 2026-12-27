/*
  How well an exercise fits what you've typed, forgiving typos and knowing that
  "pecs", "db" and "triceps cable" mean muscles and equipment.

  The same rules as match_score() in gym_tracker/exercise_library.py, which the
  server uses when there's no JavaScript. tests/test_search.py checks they agree.
*/
(function (root, make) {
  "use strict";
  if (typeof module === "object" && module.exports) module.exports = make();
  else root.ExerciseSearch = make();
})(typeof self === "undefined" ? this : self, () => {
  "use strict";

  // Same rule as name_key() in Python.
  const key = (text) => ((text || "").toLowerCase().match(/[a-z0-9]+/g) || []).join(" ");
  const split = (text) => (text ? text.split(" ") : []);

  function words(query, skip) {
    const all = split(key(query));
    const useful = all.filter((word) => !skip.has(word));
    return useful.length ? useful : all;
  }

  function typo(word, other) {
    const allowed = word.length < 4 ? 0 : word.length < 8 ? 1 : 2;
    if (!allowed || Math.abs(word.length - other.length) > allowed) return false;
    let before = [];
    let previous = Array.from({ length: other.length + 1 }, (_, index) => index);
    for (let i = 1; i <= word.length; i += 1) {
      const current = [i];
      for (let j = 1; j <= other.length; j += 1) {
        const change = word[i - 1] === other[j - 1] ? 0 : 1;
        let cost = Math.min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + change);
        if (i > 1 && j > 1 && word[i - 1] === other[j - 2] && word[i - 2] === other[j - 1]) cost = Math.min(cost, before[j - 2] + 1);
        current.push(cost);
      }
      before = previous;
      previous = current;
    }
    return previous[other.length] <= allowed;
  }

  function wordScore(word, item) {
    const starts = (other) => other.startsWith(word);
    const slip = (other) => typo(word, other);
    if (item.name.includes(word)) return 10;
    if (item.name.some(starts)) return 8;
    if (item.tags.includes(word)) return 7;
    if (item.aliases.includes(word)) return 6;
    const long = word.length >= 3;
    if (item.more.includes(word) || (long && item.tags.some(starts))) return 5;
    if (item.aliases.some(starts) || (long && item.more.some(starts))) return 4;
    if (long && (item.name.some((other) => other.includes(word)) || item.aliases.some((other) => other.includes(word)))) return 3;
    if (item.name.some(slip) || item.aliases.some(slip)) return 2;
    return item.tags.some(slip) || item.more.some(slip) ? 1 : 0;
  }

  /**
   * Gets an exercise ready to search: its names with | between them, main one first, and its
   * tags, the words for what it's for and done with, then | and the ones for what else it trains.
   */
  function prepare(names, tags) {
    const keys = names.split("|").map(key);
    const [first, more] = tags.split("|").map(split);
    return { keys, name: split(keys[0]), aliases: split(keys.slice(1).filter(Boolean).join(" ")), tags: first, more: more || [] };
  }

  /** 0 if any word doesn't fit, otherwise higher for a better match. */
  function score(item, query, skip) {
    const typed = key(query);
    const parts = words(query, skip);
    if (!parts.length) return 0;
    let total = 0;
    for (const word of parts) {
      const points = wordScore(word, item);
      if (!points) return 0;
      total += points;
    }
    const bonus = item.keys.includes(typed) ? 20 : item.keys.some((each) => each.startsWith(typed)) ? 10 : 0;
    return Math.floor((total * 10) / parts.length) + bonus;
  }

  return { key, words, prepare, score };
});
