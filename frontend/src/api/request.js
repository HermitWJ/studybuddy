import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'

const root = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '')
const client = axios.create({ baseURL: root + '/v1', timeout: 30000 })
const token = () => localStorage.getItem('sp_token')
const refreshKey = () => localStorage.getItem('sp_refresh')
let renewing

// 健康探针位于 /api 下，独立于 v1 身份认证与错误重试。
export async function readHealth() {
  const response = await axios.get(root + '/health', {
    timeout: 8000,
    validateStatus: status => status === 200 || status === 503,
  })
  const data = response.data?.data
  return typeof data?.db === 'boolean' && typeof data.media_writable === 'boolean' ? data : null
}

export function signOut(expired = false) {
  localStorage.removeItem('sp_token')
  localStorage.removeItem('sp_refresh')
  const back = location.pathname + location.search
  location.replace(expired ? '/login?redirect=' + encodeURIComponent(back) : '/login')
}

export function notify(message) {
  ElMessage({ type: 'success', message, offset: 88, duration: 1900, grouping: true })
}
export function warn(message) {
  const dialog = document.querySelector('dialog[open]')
  if (dialog?.querySelector('[data-saving]')) return
  ElMessage({ type: 'error', message, offset: 88, grouping: true, appendTo: dialog || document.body })
}
export async function confirmAction(text, action = '删除') {
  try {
    await ElMessageBox.confirm(text, '确认' + action, {
      confirmButtonText: action,
      cancelButtonText: '取消',
      distinguishCancelAndClose: true,
    })
    return true
  } catch {
    return false
  }
}

async function renew(key) {
  try {
    const result = await api.post('/auth/refresh', { refresh: key })
    if (key === refreshKey()) localStorage.setItem('sp_token', result.token)
  } finally {
    renewing = null
  }
}

async function request(method, url, data, params, blob = false, retry = true, config = {}) {
  const secured = !url.startsWith('/auth/')
  const access = token()
  const key = refreshKey()
  try {
    const response = await client({
      method,
      url,
      data,
      params,
      ...(config.timeout ? { timeout: config.timeout } : {}),
      headers: secured ? { Authorization: 'Bearer ' + access, ...config.headers } : { ...config.headers },
      responseType: blob ? 'blob' : 'json',
    })
    if (blob) return response.data
    if (response.data?.code === 0) return response.data.data
    throw { response }
  } catch (error) {
    let body = error.response?.data
    if (body instanceof Blob) body = await new Response(body).json().catch(() => null)
    const code = body?.code
    if (secured && key === refreshKey() && [40101, 40102, 40104].includes(code)) {
      if (code === 40102 && retry && key) {
        if (access === token()) await (renewing ??= renew(key))
        if (key === refreshKey()) return request(method, url, data, params, blob, false, config)
      } else signOut(true)
    }
    if (url === '/auth/refresh' && code === 40102 && key === refreshKey()) signOut(true)
    const field = Object.values(body?.data?.field_errors || {}).flat()[0]
    const message = field || body?.message || '连接失败，请检查网络和后端服务'
    const suffix = body?.request_id && code >= 50000 ? ' · ' + body.request_id.slice(-6) : ''
    const silent = Array.isArray(config.silentCodes) && config.silentCodes.includes(code)
    if (!silent && !['/auth/login', '/auth/register'].includes(url) && code !== 40904) warn(message + suffix)
    throw Object.assign(new Error(message + suffix), { code, data: body?.data, reported: !silent })
  }
}
export const api = {
  get: (url, params, config) => request('get', url, undefined, params, false, true, config),
  post: (url, data, config) => request('post', url, data, undefined, false, true, config),
  put: (url, data, config) => request('put', url, data, undefined, false, true, config),
  patch: (url, data, config) => request('patch', url, data, undefined, false, true, config),
  delete: (url, config) => request('delete', url, undefined, undefined, false, true, config),
  download: (url, params) => request('get', url, undefined, params, true),
}

export function mediaUrl(path) {
  if (!path) return ''
  const src = path.startsWith('/media/') ? path : '/media/' + path
  return new URL(src, new URL(root, location.origin)).href
}
export function uploadData(file, fields = {}, maxMB = 20) {
  if (!file || file.size > maxMB * 1024 ** 2) throw new Error('请选择 ' + maxMB + ' MB 以内的文件')
  const data = new FormData()
  data.append('file', file)
  for (const [name, value] of Object.entries(fields)) {
    if (value != null && value !== '') data.append(name, value)
  }
  return data
}
