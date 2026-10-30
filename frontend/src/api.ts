import type { FilterOptions, Understanding } from './types'

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  if (!response.ok) {
    const detail = await response.text().catch(() => '')
    throw new Error(`HTTP ${response.status}${detail ? `: ${detail.slice(0, 200)}` : ''}`)
  }
  return (await response.json()) as T
}

export function understand(description: string): Promise<Understanding> {
  return postJson<Understanding>('/api/understand', { description })
}

export async function fetchFilterOptions(): Promise<FilterOptions> {
  const response = await fetch('/api/filters')
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return (await response.json()) as FilterOptions
}
