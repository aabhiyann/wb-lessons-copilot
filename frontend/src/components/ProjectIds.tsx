import type { ReactNode } from 'react'
import styles from './ProjectIds.module.css'

const PROJECT_ID = /\bP\d{6}\b/g

export function projectUrl(id: string): string {
  return `https://projects.worldbank.org/en/projects-operations/project-detail/${id}`
}

/** Finding text with every project id set in the identifier face and linked to the project's public page. */
export function ProjectIds({ text }: { text: string }) {
  const parts: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(PROJECT_ID)) {
    const start = match.index ?? 0
    if (start > last) parts.push(text.slice(last, start))
    parts.push(
      <a key={`${start}-${match[0]}`} className={styles.id} href={projectUrl(match[0])} target="_blank" rel="noreferrer">
        {match[0]}
      </a>,
    )
    last = start + match[0].length
  }
  if (last < text.length) parts.push(text.slice(last))
  return <>{parts}</>
}
