/**
 * Routes of the AI analyst (stage G). Answers are built only from validated blocks over stored analytical results;
 * a turn needs ANTHROPIC_API_KEY on the server (or the development replay), and the page says so when it is missing.
 */
import type { RouteObject } from 'react-router'
import { AnalystRoute } from './pages'

export const ready = true

export const analystRoutes: RouteObject[] = [
  { path: 'ai-analyst', element: <AnalystRoute /> },
  { path: 'ai-analyst/:sessionId', element: <AnalystRoute /> },
]
