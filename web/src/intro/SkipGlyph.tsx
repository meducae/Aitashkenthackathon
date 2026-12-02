/**
 * The design system's "arrow-right" line glyph, inlined for the intro's skip control (decision 49). Importing <Icon>
 * here would put the whole icon family (about 160 kB) into the public first-load chunk, past its 400 kB budget;
 * __tests__/SkipGlyph.test.tsx keeps this copy identical to the design system's glyph, path for path.
 */
export function SkipGlyph({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" focusable="false" aria-hidden="true">
      <path d="M14.43 5.93L20.5 12L14.43 18.07" strokeWidth="1.5" strokeMiterlimit="10" strokeLinecap="round" strokeLinejoin="round" stroke="currentColor" />
      <path d="M3.5 12H20.33" strokeWidth="1.5" strokeMiterlimit="10" strokeLinecap="round" strokeLinejoin="round" stroke="currentColor" />
    </svg>
  )
}
