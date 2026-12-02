import { useEffect, useId, useState, type FormEvent } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router'
import { problemMessage } from '../api/client'
import { useAuth } from '../app/auth'
import { PRODUCT_NAME } from '../content'
import { homeFor } from '../workspace/nav'
import styles from './LoginPage.module.css'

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
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)
  const errorId = useId()

  useEffect(() => {
    document.title = `Kirish · ${PRODUCT_NAME}`
    document.documentElement.dataset.surface = 'workspace'
    return () => {
      delete document.documentElement.dataset.surface
    }
  }, [])

  if (user) return <Navigate to={safeNext(params.get('next')) ?? homeFor(can)} replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setError(null)
    try {
      const signedIn = await signIn(username.trim(), password)
      const perms = new Set(signedIn.permissions)
      navigate(safeNext(params.get('next')) ?? homeFor((p) => perms.has(p)), { replace: true })
    } catch (e) {
      setError(problemMessage(e))
      setPassword('')
    } finally {
      setPending(false)
    }
  }

  return (
    <div className={styles.page} data-density="compact">
      <main className={styles.card} aria-labelledby="login-title">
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
          <button type="submit" className={styles.submit} disabled={pending || !username || !password}>
            {pending ? 'Tekshirilmoqda…' : 'Kirish'}
          </button>
        </form>
        <p className={styles.note}>
          Mustaqil tahliliy vosita. Davlat organlari tomonidan tasdiqlanmagan va ularning rasmiy xizmati emas.
        </p>
      </main>
    </div>
  )
}
