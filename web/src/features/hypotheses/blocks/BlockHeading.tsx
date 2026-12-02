import type { ReactNode } from 'react'
import styles from '../HypothesesPage.module.css'
import type { HeadingLevel } from './types'

/** A block's own heading, at the level its host gives (the analyst's canvas owns h1 and h2). */
export function BlockHeading({ level = 3, children }: { level?: HeadingLevel; children: ReactNode }) {
  const Tag = level === 2 ? 'h2' : 'h3'
  return <Tag className={styles.blockTitle}>{children}</Tag>
}
