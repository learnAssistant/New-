import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useLazyHealthQuery, api } from '../../api/baseApi'
import { clearCredentials, DEFAULT_ADDRESS, normalizeAddress, setCredentials } from '../../api/credentials'
import type { ApiError } from '../../api/contracts'
import { useAppDispatch } from '../../app/store'
import { connected, disconnected } from './connectionSlice'
import { Icon } from '../../components/Icon'
import styles from './ConnectPage.module.scss'

export function ConnectPage() {
  const [address, setAddress] = useState(DEFAULT_ADDRESS)
  const [token, setToken] = useState('')
  const [visible, setVisible] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [pending, setPending] = useState(false)
  const [trigger] = useLazyHealthQuery()
  const request = useRef<ReturnType<typeof trigger> | null>(null)
  const dispatch = useAppDispatch()
  const navigate = useNavigate()

  async function connect(event: FormEvent) {
    event.preventDefault()
    if (pending) return
    let origin: string
    try { origin = normalizeAddress(address) }
    catch { setError({ code: 'INVALID_ADDRESS', message: 'Enter a local HTTP address and port, such as 127.0.0.1:8000.' }); return }
    if (!token.trim()) { setError({ code: 'INVALID_TOKEN', message: 'Enter the API token from your backend configuration.' }); return }
    setError(null)
    setPending(true)
    dispatch(api.util.resetApiState())
    setCredentials(origin, token)
    const operation = trigger(undefined, false)
    request.current = operation
    try {
      await operation.unwrap()
      setToken('')
      dispatch(connected({ address: origin, connectedAt: Date.now() }))
      navigate('/settings', { replace: true })
    } catch (cause) {
      clearCredentials()
      if (typeof cause === 'object' && cause !== null && 'code' in cause) setError(cause as ApiError)
      else setError({ code: 'CANCELLED', message: 'Connection cancelled. You can try again.' })
    } finally { setPending(false); request.current = null }
  }
  function forget() {
    clearCredentials(); setToken(''); setError(null)
    dispatch(disconnected()); dispatch(api.util.resetApiState())
  }
  return <main className={styles.screen}>
    <div className={styles.brand}><span className={styles.brandMark}><Icon name="sparkles" size={22}/></span> Lumi <span className={styles.brandSub}>LOCAL DESKTOP ASSISTANT</span></div>
    <div className={styles.card}>
      <div className={styles.mark}><Icon name="sparkles" size={32}/></div>
      <h1>Connect to Lumi</h1>
      <p className={styles.intro}>Lumi runs on this computer. Enter where your backend is running and your local access token.</p>
      {error && <div role="alert" className={`${styles.alert} ${error.code === 'INVALID_TOKEN' || error.code === 'TIMEOUT' ? styles.warning : styles.danger}`}>
        <Icon name={error.code === 'INVALID_TOKEN' ? 'key' : error.code === 'TIMEOUT' ? 'clock' : 'wifi'}/>
        <div><strong>{error.code === 'INVALID_TOKEN' ? 'Token rejected' : error.code === 'TIMEOUT' ? 'Slow response' : error.code === 'OFFLINE' ? 'Backend not reachable' : 'Connection could not complete'}</strong><p>{error.message}</p>
        {error.code === 'OFFLINE' && <ol><li>Start the Python backend.</li><li>Check its port and address.</li><li>Check FRONTEND_ORIGIN in backend/.env.</li></ol>}</div>
      </div>}
      <form onSubmit={connect} noValidate>
        <label htmlFor="address">Backend address <span>*</span></label>
        <input id="address" autoComplete="off" spellCheck={false} disabled={pending} value={address} onChange={event => setAddress(event.target.value)} aria-invalid={error?.code === 'INVALID_ADDRESS'}/>
        <label htmlFor="token">Access token <span>*</span></label>
        <div className={styles.tokenInput}>
          <input id="token" type={visible ? 'text' : 'password'} autoComplete="off" spellCheck={false} value={token} disabled={pending} onChange={event => setToken(event.target.value)} aria-invalid={error?.code === 'INVALID_TOKEN'} aria-describedby="token-help"/>
          <button type="button" className={styles.eye} aria-label={visible ? 'Hide token' : 'Show token'} onClick={() => setVisible(!visible)}><Icon name={visible ? 'eyeoff' : 'eye'}/></button>
        </div>
        <p className={styles.help} id="token-help"><Icon name="shield" size={15}/> Kept in memory for this session only. Never in the address bar or logs.</p>
        <button className="button primary full" disabled={pending} type="submit">{pending ? <span className="spinner"/> : <Icon name="plug"/>}{pending ? 'Connecting…' : 'Connect'}</button>
        {pending ? <button className="button ghost full" type="button" onClick={() => request.current?.abort()}>Cancel connection</button> : <button type="button" className="button ghost full" onClick={forget}>Forget this token</button>}
      </form>
    </div>
    <footer><Icon name="shield" size={16}/> Local connection only · Your data stays on this computer</footer>
  </main>
}
