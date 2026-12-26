import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Provider } from 'react-redux'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { ConnectPage } from '../features/connection/ConnectPage'
import { makeStore } from '../app/store'
import { clearCredentials } from '../api/credentials'
import { api } from '../api/baseApi'

afterEach(() => { clearCredentials(); vi.unstubAllGlobals() })
function mount() {
  const store = makeStore()
  render(<Provider store={store}><MemoryRouter initialEntries={['/connect']}><Routes><Route path="/connect" element={<ConnectPage/>}/><Route path="/settings" element={<h1>Settings ready</h1>}/></Routes></MemoryRouter></Provider>)
  return store
}
it('shows token rejection without exposing the token', async () => {
  const store = mount()
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}',{status:401})))
  const user = userEvent.setup()
  await user.type(screen.getByLabelText(/Access token/),'wrong-token')
  await user.click(screen.getByRole('button',{name:'Connect'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Token rejected')
  expect(screen.getByLabelText(/Access token/)).toHaveAttribute('type','password')
  store.dispatch(api.util.resetApiState())
})
it('shows an unreachable backend message and actionable steps', async () => {
  const store = mount()
  vi.stubGlobal('fetch', vi.fn(async () => {throw new TypeError('offline')}))
  const user = userEvent.setup()
  await user.type(screen.getByLabelText(/Access token/),'test-token')
  await user.click(screen.getByRole('button',{name:'Connect'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('Backend not reachable')
  expect(screen.getByRole('alert')).toHaveTextContent('Check its port')
  store.dispatch(api.util.resetApiState())
})
it('connects with a pasted trailing space and moves into settings', async () => {
  const store = mount()
  vi.stubGlobal('fetch',vi.fn(async (_url:URL, options:RequestInit) => {
    expect(options.headers).toMatchObject({Authorization:'Bearer test-token'})
    return new Response(JSON.stringify({name:'Lumi',version:'1.0.0',status:'running',llm_key_configured:false,request_timeout:30}))
  }))
  const user = userEvent.setup()
  await user.type(screen.getByLabelText(/Access token/),'test-token ')
  await user.click(screen.getByRole('button',{name:'Connect'}))
  expect(await screen.findByRole('heading',{name:'Settings ready'})).toBeInTheDocument()
  expect(store.getState().connection.connected).toBe(true)
  store.dispatch(api.util.resetApiState())
})
