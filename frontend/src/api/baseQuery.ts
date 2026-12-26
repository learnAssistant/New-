import type { BaseQueryFn } from '@reduxjs/toolkit/query'
import type { ApiError } from './contracts'
import { getCredentials, normalizeAddress } from './credentials'

export interface ApiRequest {
  path: '/api/health' | '/api/settings'
  method?: 'GET' | 'PATCH'
  body?: unknown
  timeoutMs?: number
}
let runtimeTimeout = 30_000
export function setRuntimeTimeout(seconds: number) {
  runtimeTimeout = Math.min(120, Math.max(1, seconds)) * 1000
}
const messages = {
  INVALID_TOKEN: 'The token was rejected. Check for a space at the end or copy it again from backend/.env.',
  OFFLINE: 'Nothing answered at this address. Start the backend, check the port, and check the allowed frontend origin.',
  TIMEOUT: 'The backend took too long to reply. Check whether it is busy, then try again.',
  CANCELLED: 'Request cancelled.',
  INVALID_ADDRESS: 'Only your local Lumi backend address is allowed.',
  INVALID_RESPONSE: 'This address did not return a valid Lumi API response. Check the backend and port.',
  VALIDATION_ERROR: 'Check the highlighted settings. Nothing was saved.',
  SETTING_READ_ONLY: 'One setting is controlled by the environment. Edit backend/.env and restart.',
  SERVER_ERROR: 'The backend could not complete this request. Try again.',
} as const

const failure = (code: ApiError['code'], extra: Partial<ApiError> = {}): { error: ApiError } =>
  ({ error: { code, message: messages[code], ...extra } })

export const localBaseQuery: BaseQueryFn<ApiRequest, unknown, ApiError> = async (args, api) => {
  const credentials = getCredentials()
  if (!credentials || !['/api/health', '/api/settings'].includes(args.path)) return failure('INVALID_ADDRESS')
  let url: URL
  try {
    url = new URL(args.path, normalizeAddress(credentials.origin))
    if (url.origin !== credentials.origin) return failure('INVALID_ADDRESS')
  } catch { return failure('INVALID_ADDRESS') }
  if (api.signal.aborted) return failure('CANCELLED')
  const controller = new AbortController()
  let timedOut = false
  const abort = () => controller.abort()
  api.signal.addEventListener('abort', abort, { once: true })
  const timer = setTimeout(() => { timedOut = true; controller.abort() }, args.timeoutMs ?? runtimeTimeout)
  try {
    const response = await fetch(url, {
      method: args.method ?? 'GET', headers: { Authorization: 'Bearer ' + credentials.token, 'Content-Type': 'application/json' },
      body: args.body === undefined ? undefined : JSON.stringify(args.body),
      signal: controller.signal, redirect: 'error', credentials: 'omit', cache: 'no-store',
      referrerPolicy: 'no-referrer',
    })
    if (!response.ok) {
      const status = response.status
      const requestId = response.headers.get('X-Request-ID') ?? undefined
      if (status === 401 || status === 403) return failure('INVALID_TOKEN', { status, requestId })
      if (status === 422) return failure('VALIDATION_ERROR', { status, requestId })
      if (status === 409) return failure('SETTING_READ_ONLY', { status, requestId })
      return failure('SERVER_ERROR', { status, requestId })
    }
    try { return { data: await response.json() } }
    catch (error) { if (controller.signal.aborted) throw error; return failure('INVALID_RESPONSE') }
  } catch {
    if (timedOut) return failure('TIMEOUT')
    if (controller.signal.aborted) return failure('CANCELLED')
    return failure('OFFLINE')
  } finally {
    clearTimeout(timer)
    api.signal.removeEventListener('abort', abort)
  }
}
