/**
 * Search matching for ComboBox. Uzbek Latin writes oʻ and gʻ with U+02BB and the tutuq belgisi with U+02BC, but people
 * type every look-alike, so all apostrophe variants fold to one; case and runs of spaces fold too.
 */
const ANY_APOSTROPHE = /['`´‘’ʹʻʼ]/g;

/** Matching key: NFC, one apostrophe for every variant, lower case, single spaces. Never display the result. */
function foldForSearch(text: string): string {
  return text.normalize('NFC').replace(ANY_APOSTROPHE, "'").toLowerCase().replace(/\s+/gu, ' ').trim();
}

/** Whether `text` contains `query` once both are folded: "Fargʻona" matches "farg'o" and "FARG‘O". Empty matches all. */
export function matchesSearch(text: string, query: string): boolean {
  return foldForSearch(text).includes(foldForSearch(query));
}
