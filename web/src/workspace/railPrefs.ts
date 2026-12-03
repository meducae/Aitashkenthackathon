/**
 * The rail's fold, kept per browser. Its own module so the sign-in exit (landing's LoginPage) can read the same key
 * without importing the workspace shell: '1' folded (3.5rem), anything else open (15rem).
 */
export const RAIL_COLLAPSED_KEY = 'xray.rail.collapsed'
