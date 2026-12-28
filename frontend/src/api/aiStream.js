// 唯一的 SSE 消费入口：用 fetch + ReadableStream 消费 POST 流（EventSource 无法带 Authorization 头）
import { signOut } from './request'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')
const AUTH_CODES = new Set([40101, 40102, 40104])

export function drainSseFrames(buffer) {
  const normalized = buffer.replace(/\r\n/g, '\n')
  const frames = []
  let rest = normalized
  let idx
  while ((idx = rest.indexOf('\n\n')) >= 0) {
    frames.push(rest.slice(0, idx))
    rest = rest.slice(idx + 2)
  }
  return { frames, rest }
}

function parseFrame(frame) {
  let event = 'message'
  const dataLines = []
  for (const line of frame.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
  }
  if (!dataLines.length) return null
  try {
    return { event, data: JSON.parse(dataLines.join('\n')) }
  } catch {
    return null
  }
}

/**
 * @param {'explain'|'qa'} path
 * @param {object} body
 * @param {{onDelta?:Function, onDone?:Function, onError?:Function, signal?:AbortSignal}} handlers
 */
export async function streamAi(path, body, { onDelta, onDone, onError, signal } = {}) {
  const token = localStorage.getItem('sp_token') || ''
  let resp
  try {
    resp = await fetch(`${API_BASE}/v1/ai/${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body),
      signal,
    })
  } catch (e) {
    if (e.name !== 'AbortError') onError?.({ code: 'NETWORK', message: '网络异常，请稍后再试', request_id: '-' })
    return { ok: false, aborted: e.name === 'AbortError' }
  }

  // 开流前失败：返回的是 JSON 信封而非事件流
  if (!resp.ok || !(resp.headers.get('content-type') || '').includes('text/event-stream')) {
    let payload = null
    try {
      payload = await resp.json()
    } catch {
      /* 非 JSON */
    }
    if (resp.status === 401 && payload && AUTH_CODES.has(payload.code)) signOut(true)
    const err = payload || {
      code: resp.status,
      message: 'AI 服务异常，请稍后再试',
      request_id: resp.headers.get('X-Request-Id') || '-',
    }
    onError?.(err)
    return { ok: false, error: err }
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let finished = false

  function dispatch(frame) {
    const parsed = parseFrame(frame)
    if (!parsed) return
    if (parsed.event === 'delta') onDelta?.(parsed.data.text || '')
    else if (parsed.event === 'done') {
      finished = true
      onDone?.(parsed.data)
    } else if (parsed.event === 'error') {
      finished = true
      onError?.(parsed.data)
    }
  }

  try {
    for (;;) {
      if (finished) break
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const { frames, rest } = drainSseFrames(buffer)
      buffer = rest
      for (const f of frames) dispatch(f)
    }
    if (!finished) {
      buffer += decoder.decode()
      const { frames } = drainSseFrames(buffer + '\n\n')
      for (const f of frames) {
        if (finished) break
        dispatch(f)
      }
    }
    if (!finished) {
      const err = { code: 'STREAM_ENDED', message: '连接提前结束，已保留已生成内容，可点击重试', request_id: '-' }
      onError?.(err)
      return { ok: false, error: err }
    }
    return { ok: true }
  } catch (e) {
    if (e.name !== 'AbortError') {
      onError?.({ code: 'NETWORK', message: '连接中断，请检查网络后重试', request_id: '-' })
    }
    return { ok: false, aborted: e.name === 'AbortError' }
  } finally {
    try {
      await reader.cancel()
    } catch {
      /* 流已结束 */
    }
    try {
      reader.releaseLock()
    } catch {
      /* 已释放 */
    }
  }
}
