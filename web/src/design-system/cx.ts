/** Joins CSS Module class names, skipping falsy values: cx(styles.root, isActive && styles.active, className). */
export function cx(...names: Array<string | false | null | undefined>): string {
  return names.filter(Boolean).join(' ');
}
