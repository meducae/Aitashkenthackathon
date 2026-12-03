/**
 * An error raised while a workspace view renders or loads: shown in that view's place, inside the workspace layout (the
 * navigation stays), with a reload. Never React Router's developer page, which blanks the whole application. Plain
 * markup on the tokens: it is part of the eager router, so it imports no component library.
 */
import { isRouteErrorResponse, useRouteError } from 'react-router'
import styles from './RouteError.module.css'

export function RouteError() {
  const error = useRouteError()
  const detail = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : error instanceof Error
      ? error.message
      : null
  return (
    <section className={styles.root} role="alert" aria-labelledby="route-error-title">
      <h2 id="route-error-title" className={styles.title}>
        Bu bo‘limni ko‘rsatishda xatolik yuz berdi
      </h2>
      <p className={styles.text}>Sahifani qayta yuklang; xatolik takrorlansa, boshqa bo‘limlar ishlashda davom etadi.</p>
      {detail && <p className={styles.detail}>Texnik izoh: {detail}</p>}
      <button type="button" className={styles.button} onClick={() => window.location.reload()}>
        Qayta yuklash
      </button>
    </section>
  )
}
