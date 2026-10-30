import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { parseSseChunk, useAgentRun } from '../useAgentRun'

function sseResponse(frames: string[], signal?: AbortSignal, holdOpen = false): Response {
  const encoder = new TextEncoder()
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const frame of frames) controller.enqueue(encoder.encode(frame))
      if (!holdOpen) controller.close()
      signal?.addEventListener('abort', () => controller.error(new DOMException('aborted', 'AbortError')))
    },
  })
  return new Response(stream, { status: 200, headers: { 'content-type': 'text/event-stream' } })
}

afterEach(() => vi.restoreAllMocks())

describe('parseSseChunk', () => {
  it('handles frames split across chunks and ignores heartbeat comments', () => {
    const first = parseSseChunk('event: step\ndata: {"step":"a"}\n\n: ping\n\nevent: res')
    expect(first.frames).toEqual([{ event: 'step', data: '{"step":"a"}' }])
    const second = parseSseChunk(first.rest + 'ult\ndata: {"ok":true}\n\n')
    expect(second.frames).toEqual([{ event: 'result', data: '{"ok":true}' }])
    expect(second.rest).toBe('')
  })
})

describe('useAgentRun', () => {
  it('collects step events then the result', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
      sseResponse(['event: step\ndata: {"step":"understand","index":1,"total":8}\n\n', 'event: result\ndata: {"findings":[],"coverage":"supported"}\n\n']),
    )
    const { result } = renderHook(() => useAgentRun())
    await act(async () => {
      await result.current.run({ description: 'x' })
    })
    expect(result.current.status).toBe('done')
    expect(result.current.events.map((e) => e.step)).toEqual(['understand'])
    expect(result.current.result?.coverage).toBe('supported')
  })

  it('turns an error event into an error status', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => sseResponse(['event: step\ndata: {"step":"understand","index":1,"total":8}\n\n', 'event: error\ndata: {"message":"warehouse unavailable"}\n\n']))
    const { result } = renderHook(() => useAgentRun())
    await act(async () => {
      await result.current.run({ description: 'x' })
    })
    expect(result.current.status).toBe('error')
    expect(result.current.error).toBe('warehouse unavailable')
  })

  it('aborts the previous run when a new one starts', async () => {
    const signals: AbortSignal[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (_url, init) => {
      const signal = init?.signal as AbortSignal
      signals.push(signal)
      // first call: never finishes on its own; second call: completes
      return signals.length === 1
        ? sseResponse(['event: step\ndata: {"step":"understand","index":1,"total":8}\n\n'], signal, true)
        : sseResponse(['event: result\ndata: {"findings":[],"coverage":"supported"}\n\n'])
    })
    const { result } = renderHook(() => useAgentRun())
    act(() => {
      void result.current.run({ description: 'first' })
    })
    await waitFor(() => expect(result.current.events).toHaveLength(1))
    await act(async () => {
      await result.current.run({ description: 'second' })
    })
    expect(signals[0].aborted).toBe(true)
    expect(result.current.status).toBe('done')
    expect(result.current.events).toHaveLength(0) // the second run reset the list
  })
})
