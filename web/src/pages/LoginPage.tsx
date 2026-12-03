import { useCallback, useEffect, useId, useRef, useState, type FormEvent, type TransitionEvent } from 'react'
import { Navigate, useLocation, useNavigate, useSearchParams } from 'react-router'
import { problemMessage } from '../api/client'
import { useAuth } from '../app/auth'
import { cameFromIntro, FROM_INTRO, FROM_SIGN_IN } from '../app/introHandover'
import { preloadWorkspace } from '../app/workspaceLoader'
import { footer, PRODUCT_NAME } from '../content'
import { prefersReducedMotion } from '../design-system/motion'
import { homeFor } from '../workspace/nav'
import { EmblemRest } from './EmblemRest'
import styles from './LoginPage.module.css'

const EMBLEM_SOURCE = 'https://commons.wikimedia.org/wiki/File:Emblem_of_Uzbekistan.svg'

/** If no transition ends (a hidden tab, a browser without them), the page goes on after this anyway. */
export const LEAVE_FALLBACK_MS = 1200

/** The workspace rail's fold choice (WorkspaceLayout's RAIL_COLLAPSED_KEY): the stage narrows to the rail it will meet. */
export const RAIL_COLLAPSED_KEY = 'xray.rail.collapsed'

/** Where an account with no workspace destination is sent (homeFor): this page, so there is nowhere to enter. */
const SIGN_IN_PATH = '/kirish'
const isSignIn = (to: string) => to.split(/[?#]/)[0] === SIGN_IN_PATH

function railFolded(): boolean {
  try {
    return localStorage.getItem(RAIL_COLLAPSED_KEY) === '1'
  } catch {
    return false
  }
}

function safeNext(raw: string | null): string | null {
  // Only same-origin paths: never redirect to another site after login.
  if (!raw) return null
  try {
    const decoded = decodeURIComponent(raw)
    return decoded.startsWith('/') && !decoded.startsWith('//') ? decoded : null
  } catch {
    return null
  }
}

export function LoginPage() {
  const { user, signIn, can } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  // Came here from the intro: carry the hand-over on to the workspace (decision 60).
  const handover = cameFromIntro(useLocation().state) ? FROM_INTRO : undefined
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  // Signed in and on the way to the workspace: where to, and whether the rail there is folded.
  const [leaving, setLeaving] = useState<{ to: string; folded: boolean } | null>(null)
  const left = useRef(false)
  const errorId = useId()
  // The entry into the workspace (decision 60): from the intro when the visitor came that way, else from this sign-in.
  const entry = handover ?? FROM_SIGN_IN

  const enter = useCallback(
    (to: string) => {
      if (left.current) return
      left.current = true
      navigate(to, { replace: true, state: entry })
    },
    [navigate, entry],
  )

  useEffect(() => {
    document.title = `Kirish · ${PRODUCT_NAME}`
    document.documentElement.dataset.surface = 'workspace'
    return () => {
      delete document.documentElement.dataset.surface
    }
  }, [])

  useEffect(() => {
    if (!leaving) return
    if (prefersReducedMotion()) {
      enter(leaving.to)
      return
    }
    const timer = window.setTimeout(() => enter(leaving.to), LEAVE_FALLBACK_MS)
    return () => window.clearTimeout(timer)
  }, [leaving, enter])

  // Already signed in when the page opened. Not while a sign-in here is in flight or leaving: that one leaves through
  // the entrance below.
  const home = safeNext(params.get('next')) ?? homeFor(can)
  if (user && !pending && !leaving && !isSignIn(home)) return <Navigate to={home} replace state={handover} />

  async function submit(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setError(null)
    void preloadWorkspace() // alongside the sign-in, so the workspace is ready when the exit ends
    try {
      const signedIn = await signIn(username.trim(), password)
      const perms = new Set(signedIn.permissions)
      const to = safeNext(params.get('next')) ?? homeFor((p) => perms.has(p))
      if (isSignIn(to)) setError('Bu hisobga ish maydonida ochiq bo‘lim yo‘q.')
      else setLeaving({ to, folded: railFolded() }) // under reduced motion it goes on at once (the effect above)
    } catch (e) {
      setError(problemMessage(e))
      setPassword('')
    } finally {
      setPending(false)
    }
  }

  // The card's own fade ends the exit (every width has it); the stage's narrowing ends with it.
  const onTransitionEnd = (event: TransitionEvent<HTMLElement>) => {
    if (leaving && event.target === event.currentTarget && event.propertyName === 'opacity') enter(leaving.to)
  }

  return (
    <div
      className={styles.page}
      data-density="compact"
      data-leaving={leaving ? true : undefined}
      data-rail={leaving?.folded ? 'folded' : undefined}
    >
      {/* The intro's emblem at rest (decision 55): national context beside the form, never a state or UZEX mark. */}
      <aside className={styles.emblem} aria-label="Davlat gerbi">
        <EmblemRest className={styles.emblemStage} />
        <p className={styles.credit}>
          {footer.emblemCredit}{' '}
          <a href={EMBLEM_SOURCE} rel="noreferrer" target="_blank">
            Manba
          </a>
        </p>
      </aside>
      <main className={styles.card} aria-labelledby="login-title" onTransitionEnd={onTransitionEnd}>
        <p className={styles.product}>{PRODUCT_NAME}</p>
        <h1 id="login-title" className={styles.title}>
          Ish maydoniga kirish
        </h1>
        <p className={styles.lede}>Faqat vakolatli tahlilchi va xodimlar uchun. Har bir kirish audit jurnaliga yoziladi.</p>
        <form onSubmit={submit} className={styles.form} noValidate>
          <label className={styles.field}>
            <span>Foydalanuvchi nomi</span>
            <input
              name="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              minLength={3}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? errorId : undefined}
            />
          </label>
          <label className={styles.field}>
            <span>Parol</span>
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? errorId : undefined}
            />
          </label>
          {error && (
            <p id={errorId} className={styles.error} role="alert">
              {error}
            </p>
          )}
          <button type="submit" className={styles.submit} disabled={pending || !!leaving || !username || !password}>
            {pending ? 'Tekshirilmoqda…' : 'Kirish'}
          </button>
        </form>
        <p className={styles.note}>{footer.disclaimer}</p>
      </main>
    </div>
  )
}
