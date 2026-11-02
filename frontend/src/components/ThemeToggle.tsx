import { useEffect, useState } from 'react'
import styles from './ThemeToggle.module.css'

export type Theme = 'system' | 'light' | 'dark'
const KEY = 'wb-lessons-theme'
const CHOICES: Theme[] = ['system', 'light', 'dark']

/** The stored choice, or system; storage can be absent or blocked, so every read is guarded. */
export function readTheme(): Theme {
  try {
    const value = localStorage.getItem(KEY)
    return value === 'light' || value === 'dark' ? value : 'system'
  } catch {
    return 'system'
  }
}

/** Apply a choice to the document: the stylesheet keys off `data-theme`; "system" removes it so the OS setting wins. */
export function applyTheme(theme: Theme): void {
  const root = document.documentElement
  if (theme === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', theme)
}

/** Three-way switch in the masthead. A per-viewer convenience kept in localStorage, nothing more. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(readTheme)

  useEffect(() => {
    applyTheme(theme)
    try {
      if (theme === 'system') localStorage.removeItem(KEY)
      else localStorage.setItem(KEY, theme)
    } catch {
      /* storage blocked: the choice still applies for this page view */
    }
  }, [theme])

  return (
    <div className={styles.wrap} role="group" aria-label="Colour theme">
      {CHOICES.map((choice) => (
        <button
          key={choice}
          type="button"
          className={`${styles.option} ${choice === theme ? styles.active : ''}`}
          aria-pressed={choice === theme}
          onClick={() => setTheme(choice)}
        >
          {choice}
        </button>
      ))}
    </div>
  )
}
