import type { BaseQueryFn } from '@reduxjs/toolkit/query'
import type { ApiError } from './contracts'
import { getCredentials, normalizeAddress } from './credentials'

export interface ApiRequest {
  path: string
  params?: Record<string, string | number>
  idempotencyKey?: string
  method?: 'GET' | 'PATCH' | 'POST'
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
  VALIDATION_ERROR: 'Check the highlighted values. Nothing was saved.',
  SETTING_READ_ONLY: 'One setting is controlled by the environment. Edit backend/.env and restart.',
  VERSION_CONFLICT: 'This record changed elsewhere. Compare your changes with the saved version.',
  IDEMPOTENCY_MISMATCH: 'This save key belongs to another operation. Review your changes.',
  NOT_FOUND: 'This record is no longer available.',
  RECORD_INACTIVE: 'Restore this record before editing.',
  PATH_FORBIDDEN: 'This path is not in an allowed folder or cannot be safely opened.',
  RATE_LIMITED: 'Too many requests. Wait a minute and retry.',
  BODY_TOO_LARGE: 'The request exceeds the configured size limit.',
  RECORD_EXPIRED: 'This record or its permission has expired.',
  REQUEST_REJECTED: 'The request was rejected. Review the values and try again.',
  SERVER_ERROR: 'The backend could not complete this request. Try again.',
} as const

const failure = (code: ApiError['code'], extra: Partial<ApiError> = {}): { error: ApiError } =>
  ({ error: { code, message: messages[code], ...extra } })

export const localBaseQuery: BaseQueryFn<ApiRequest, unknown, ApiError> = async (args, api) => {
  const credentials = getCredentials()
  const assistantPath = /^\/api\/v1\/assistant\/(?:models(?:\/settings)?|usage(?:\/[1-9]\d*)?|knowledge(?:\/(?:index|ask))?|runs|memory(?:\/[1-9]\d*\/delete)?|rules|approvals(?:\/[a-zA-Z0-9-]+)?|audit|assistants|route(?:\/correction)?|workflows|workflow-versions|run-trace\/[1-9]\d*|quality(?:\/(?:cases|evaluate))?|privacy\/(?:export|erase))$/.test(args.path)
  const v1Path = assistantPath || /^\/api\/v1\/(?:calendar\/(?:parse-date|events(?:\/[1-9]\d*(?:\/state|\/occurrence)?)?)|files\/folders(?:\/[1-9]\d*\/(?:entries|preview|revoke))?|jobs(?:\/pause|\/[1-9]\d*(?:\/action)?)?|chat\/(?:send|conversations(?:\/[1-9]\d*)?)|schedules(?:\/[1-9]\d*\/active)?|uploads(?:\/[1-9]\d*(?:\/(?:action|chunk))?)?)$/.test(args.path)
  if (!credentials || !(v1Path || (/^\/api\/(?:health|settings|workspace\/(?:tasks|notes)(?:\/[1-9]\d*(?:\/state|\/versions(?:\/[1-9]\d*\/restore)?)?)?)$/.test(args.path)))) return failure('INVALID_ADDRESS')
  let url: URL
  try {
    url = new URL(args.path, normalizeAddress(credentials.origin))
    if (url.origin !== credentials.origin) return failure('INVALID_ADDRESS')
    for (const [key,value] of Object.entries(args.params ?? {})) url.searchParams.set(key, String(value))
  } catch { return failure('INVALID_ADDRESS') }
  if (api.signal.aborted) return failure('CANCELLED')
  const controller = new AbortController()
  let timedOut = false
  const abort = () => controller.abort()
  api.signal.addEventListener('abort', abort, { once: true })
  const timer = setTimeout(() => { timedOut = true; controller.abort() }, args.timeoutMs ?? runtimeTimeout)
  try {
    const response = await fetch(url, {
      method: args.method ?? 'GET', headers: { Authorization: 'Bearer ' + credentials.token, 'Content-Type': 'application/json', ...(args.idempotencyKey ? {'Idempotency-Key':args.idempotencyKey} : {}) },
      body: args.body === undefined ? undefined : JSON.stringify(args.body),
      signal: controller.signal, redirect: 'error', credentials: 'omit', cache: 'no-store',
      referrerPolicy: 'no-referrer',
    })
    if (!response.ok) {
      const status = response.status
      const requestId = response.headers.get('X-Request-ID') ?? undefined
      if (status === 401 || (status === 403 && !v1Path)) return failure('INVALID_TOKEN', { status, requestId })
      if (status === 403) return failure('PATH_FORBIDDEN', {status,requestId})
      if (status === 429) return failure('RATE_LIMITED', {status,requestId})
      if (status === 413) return failure('BODY_TOO_LARGE', {status,requestId})
      if (status === 410) return failure('RECORD_EXPIRED', {status,requestId})
      if (v1Path && (status === 400 || status === 422)) {
        let message = messages.REQUEST_REJECTED as string
        try { const p = await response.json(); if(typeof p?.error?.message==='string')message=p.error.message.slice(0,400) } catch(error) {if(controller.signal.aborted)throw error}
        return failure('REQUEST_REJECTED',{status,requestId,message})
      }
      if (status === 422) return failure('VALIDATION_ERROR', { status, requestId })
      if (status === 404) return failure('NOT_FOUND', { status, requestId })
      if (status === 409) {
        let problem: {error?: {code?: string; details?: unknown; message?: string}} = {}
        try { problem = await response.json() } catch (error) { if(controller.signal.aborted) throw error }
        const code = problem?.error?.code
        if(code === 'VERSION_CONFLICT') return failure(code, {status, requestId, details:problem.error?.details})
        if(code === 'IDEMPOTENCY_MISMATCH' || code === 'RECORD_INACTIVE') return failure(code, {status,requestId})
        return failure(v1Path?'REQUEST_REJECTED':'SETTING_READ_ONLY', { status, requestId, ...(v1Path && typeof problem.error?.message==='string'?{message:problem.error.message.slice(0,400)}:{}) })
      }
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
