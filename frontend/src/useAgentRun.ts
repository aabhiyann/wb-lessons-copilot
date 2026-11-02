import { useCallback, useEffect, useRef, useState } from 'react'
import type { AgentOutput, AskRequest, StepEvent } from './types'

// Wire format from src/app/main.py: `event: <name>\ndata: <one JSON line>\n\n`, plus `: ping` comments.
export type RunStatus = 'idle' | 'running' | 'done' | 'error'

/**
 * Parse complete SSE frames out of a text buffer. Returns the frames and whatever partial frame is
 * left over, so a chunk boundary in the middle of a frame is handled on the next read.
 */
export function parseSseChunk(buffer: string): { frames: { event: string; data: string }[]; rest: string } {
  const frames: { event: string; data: string }[] = []
  let rest = buffer
  let end = rest.indexOf('\n\n')
  while (end !== -1) {
    const block = rest.slice(0, end)
    rest = rest.slice(end + 2)
    let event = 'message'
    const dataLines: string[] = []
    for (const line of block.split('\n')) {
      if (line.startsWith(':')) continue // heartbeat comment
      if (line.startsWith('event: ')) event = line.slice(7)
      else if (line.startsWith('data: ')) dataLines.push(line.slice(6))
    }
    if (dataLines.length) frames.push({ event, data: dataLines.join('\n') })
    end = rest.indexOf('\n\n')
  }
  return { frames, rest }
}

/**
 * POST to /api/ask and read the SSE stream. EventSource can't POST a body, so this uses fetch +
 * ReadableStream. A new run aborts the previous one; unmount aborts whatever is in flight.
 */
export function useAgentRun() {
  const [events, setEvents] = useState<StepEvent[]>([])
  const [result, setResult] = useState<AgentOutput | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<RunStatus>('idle')
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [finishedAt, setFinishedAt] = useState<number | null>(null)
  const controllerRef = useRef<AbortController | null>(null)

  const run = useCallback(async (request: AskRequest) => {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setEvents([])
    setResult(null)
    setError(null)
    setStatus('running')
    setStartedAt(Date.now())
    setFinishedAt(null)

    try {
      const response = await fetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request),
        signal: controller.signal,
      })
      if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`)

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let sawResult = false
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const parsed = parseSseChunk(buffer)
        buffer = parsed.rest
        for (const frame of parsed.frames) {
          const data = JSON.parse(frame.data)
          if (frame.event === 'step') setEvents((previous) => [...previous, data as StepEvent])
          else if (frame.event === 'result') {
            sawResult = true
            setResult(data as AgentOutput)
          } else if (frame.event === 'error') throw new Error(String(data.message ?? 'agent error'))
        }
      }
      if (!sawResult) throw new Error('The stream ended without a result.')
      setFinishedAt(Date.now())
      setStatus('done')
    } catch (caught) {
      if (controller.signal.aborted) return // superseded by a newer run or unmounted: not an error
      setError(caught instanceof Error ? caught.message : String(caught))
      setFinishedAt(Date.now())
      setStatus('error')
    }
  }, [])

  const cancel = useCallback(() => {
    controllerRef.current?.abort()
    setFinishedAt(Date.now())
    setStatus('idle')
  }, [])

  useEffect(() => () => controllerRef.current?.abort(), [])

  return { run, cancel, events, result, error, status, startedAt, finishedAt }
}
