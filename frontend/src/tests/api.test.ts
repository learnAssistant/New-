import { afterEach, describe, expect, it, vi } from 'vitest'
import type { BaseQueryApi } from '@reduxjs/toolkit/query'
import { api } from '../api/baseApi'
import { localBaseQuery, type ApiRequest } from '../api/baseQuery'
import { clearCredentials, normalizeAddress, setCredentials } from '../api/credentials'
import { makeStore } from '../app/store'

const address = 'http://127.0.0.1:8000'
const token = 'test-only-token'
const health = { name:'Lumi', version:'1.0.0', status:'running', llm_key_configured:false, request_timeout:30 }
afterEach(() => { clearCredentials(); vi.unstubAllGlobals() })
function json(data: unknown, status = 200) { return new Response(JSON.stringify(data), {status, headers:{'Content-Type':'application/json'}}) }
const queryApi = (signal: AbortSignal) => ({ signal } as BaseQueryApi)

describe('local-only API boundary', () => {
  it.each(['https://example.com', 'http://127.0.0.1.evil.example:8000', 'http://localhost:8000@evil.example', 'http://localhost:8000/path', 'http://localhost:8000?token=x', 'https://localhost:8000'])('rejects unapproved address %s', (target) => {
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    expect(() => setCredentials(target, token)).toThrow()
    expect(fetch).not.toHaveBeenCalled()
  })
  it('normalizes local address and trims pasted token; sends no requests outside backend', async () => {
    const fetch = vi.fn(async (url: URL, options: RequestInit) => {
      expect(url.origin).toBe(address)
      expect(url.href).not.toContain(token)
      expect(options.headers).toMatchObject({Authorization: 'Bearer '+token})
      expect(options.redirect).toBe('error')
      return json(url.pathname === '/api/health' ? health : {settings:[]})
    })
    vi.stubGlobal('fetch', fetch)
    setCredentials('127.0.0.1:8000', token + ' ')
    expect(normalizeAddress('127.0.0.1:8000')).toBe(address)
    const store = makeStore()
    await store.dispatch(api.endpoints.health.initiate()).unwrap()
    await store.dispatch(api.endpoints.settings.initiate()).unwrap()
    await store.dispatch(api.endpoints.updateSettings.initiate({request_timeout:42})).unwrap()
    expect(fetch.mock.calls.length).toBeGreaterThanOrEqual(3)
    expect(JSON.stringify(store.getState())).not.toContain(token)
    store.dispatch(api.util.resetApiState())
  })
  it('blocks arbitrary endpoint paths before fetch', async () => {
    const fetch = vi.fn(); vi.stubGlobal('fetch', fetch); setCredentials(address,token)
    const result = await localBaseQuery({path:'https://evil.example'} as unknown as ApiRequest, queryApi(new AbortController().signal), {})
    expect(result.error?.code).toBe('INVALID_ADDRESS')
    expect(fetch).not.toHaveBeenCalled()
  })
})
describe('error classification and cancellation', () => {
  it('distinguishes unauthorized and unreachable', async () => {
    setCredentials(address,token)
    const fetch = vi.fn().mockResolvedValueOnce(json({},401)).mockRejectedValueOnce(new TypeError('network'))
    vi.stubGlobal('fetch',fetch)
    const signal = new AbortController().signal
    expect((await localBaseQuery({path:'/api/health'},queryApi(signal),{})).error?.code).toBe('INVALID_TOKEN')
    expect((await localBaseQuery({path:'/api/health'},queryApi(signal),{})).error?.code).toBe('OFFLINE')
  })
  it('aborts a slow request and reports timeout', async () => {
    setCredentials(address,token)
    vi.stubGlobal('fetch', vi.fn((_url:URL, options:RequestInit) => new Promise((_resolve,reject) => {
      options.signal?.addEventListener('abort', () => reject(new DOMException('aborted','AbortError')))
    })))
    expect((await localBaseQuery({path:'/api/health',timeoutMs:5},queryApi(new AbortController().signal),{})).error?.code).toBe('TIMEOUT')
  })
  it('propagates external cancellation to fetch', async () => {
    setCredentials(address,token)
    const controller = new AbortController()
    vi.stubGlobal('fetch', vi.fn((_url:URL, options:RequestInit) => new Promise((_resolve,reject) => {
      options.signal?.addEventListener('abort',() => reject(new DOMException('aborted','AbortError')))
    })))
    const promise = localBaseQuery({path:'/api/health'},queryApi(controller.signal),{})
    controller.abort()
    expect((await promise).error?.code).toBe('CANCELLED')
  })
  it('rejects a non-Lumi successful response', async () => {
    setCredentials(address, token)
    vi.stubGlobal('fetch', vi.fn(async () => json({hello:'world'})))
    const store = makeStore()
    const operation = store.dispatch(api.endpoints.health.initiate())
    expect((await operation).error).toMatchObject({code:'INVALID_RESPONSE'})
    store.dispatch(api.util.resetApiState())
  })
})
