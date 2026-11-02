/** Breakpoint below which the brief and the answer stack in one column (App.module.css). */
export const ONE_COLUMN = '(max-width: 67.99rem)'

/**
 * On one column the answer lands below the brief and the step list, out of view: bring it in when it arrives.
 * On two columns the answer is already beside the brief, so nothing moves.
 */
export function scrollToAnswer(element: HTMLElement | null, mediaMatches: (query: string) => boolean = defaultMatches): boolean {
  if (!element || !mediaMatches(ONE_COLUMN)) return false
  const reduced = mediaMatches('(prefers-reduced-motion: reduce)')
  element.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
  return true
}

function defaultMatches(query: string): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(query).matches : false
}
