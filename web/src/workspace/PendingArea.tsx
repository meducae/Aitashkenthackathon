/**
 * Temporary route target used only while a workspace area is being built in a parallel branch. It is removed when
 * the area lands (docs/PROGRESS.md tracks which areas still route here); the final product has none.
 */
import styles from './PendingArea.module.css'

export function PendingArea({ title }: { title: string }) {
  return (
    <section className={styles.box} aria-labelledby="pending-title">
      <h1 id="pending-title">{title}</h1>
      <p>Bu bo‘lim parallel tarmoqda qurilmoqda va birlashtirilgandan so‘ng shu yerda ochiladi.</p>
    </section>
  )
}
