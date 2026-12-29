import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api, useHealthQuery } from '../api/baseApi'
import { clearCredentials } from '../api/credentials'
import { useAppDispatch, useAppSelector } from '../app/store'
import { Icon } from '../components/Icon'
import { disconnected } from '../features/connection/connectionSlice'
import { groups, pages } from './navigation'
import styles from './AppShell.module.scss'

export function AppShell() {
  const { address, issue, health } = useAppSelector(state => state.connection)
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const location = useLocation()
  const query = useHealthQuery(undefined, { pollingInterval: 5000, refetchOnMountOrArgChange: true })
  const [statusOpen, setStatusOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [searchOpen, setSearchOpen] = useState(false)
  const searchInput = useRef<HTMLInputElement>(null)
  const page = pages.find(p => '/' + p.path === location.pathname)
  const error = issue?.code
  const status = error === 'INVALID_TOKEN' ? 'Token rejected' : error === 'TIMEOUT' ? 'Slow response' : issue ? 'Not reachable' : health && !health.llm_key_configured ? 'LLM key missing' : 'Connected'
  const statusClass = issue ? error === 'INVALID_TOKEN' || error === 'TIMEOUT' ? styles.warning : styles.danger : health && !health.llm_key_configured ? styles.warning : styles.success
  const missingKey = health && !health.llm_key_configured
  const retry = () => { void query.refetch() }
  function disconnect() {
    clearCredentials(); dispatch(disconnected()); dispatch(api.util.resetApiState())
    navigate('/connect', { replace: true })
  }
  useEffect(() => {
    function keyboard(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault(); searchInput.current?.focus(); setSearchOpen(true)
      }
      if (event.key === 'Escape') { setSearchOpen(false); setStatusOpen(false) }
    }
    window.addEventListener('keydown', keyboard)
    return () => window.removeEventListener('keydown', keyboard)
  }, [])
  const filteredPages = pages.filter(p => p.label.toLowerCase().includes(search.toLowerCase()))
  return <div className={styles.shell}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside className={styles.rail} aria-label="Main navigation">
      <Link className={styles.brand} to="/settings"><Icon name="sparkles" size={27}/><span>Lumi</span></Link>
      <nav>
        {groups.map(group => <section className={styles.navGroup} key={group.name}><h2>{group.name}</h2>
          {group.items.map(item => <NavLink title={item.label} key={item.path} className={({isActive}) => isActive ? styles.active : ''} to={'/' + item.path} aria-label={item.label}><Icon name={item.icon}/><span>{item.label}</span></NavLink>)}
        </section>)}
      </nav>
      <div className={styles.localProfile}><span className={styles.avatar}><Icon name="shield" size={19}/></span><div><strong>Local profile</strong><small>On this device</small></div></div>
    </aside>
    <div className={styles.workspace}>
      <header className={styles.topbar}>
        <h1>{page?.label ?? 'Lumi'}</h1>
        <div className={styles.topActions}>
          <div className={styles.search}>
            <Icon name="search" size={17}/><input ref={searchInput} aria-label="Find a page" placeholder="Find a page" value={search} onFocus={() => setSearchOpen(true)} onChange={e => {setSearch(e.target.value); setSearchOpen(true)}} onKeyDown={e => { if(e.key === 'Enter' && filteredPages[0]) {navigate('/'+filteredPages[0].path);setSearch('');setSearchOpen(false)} }}/>
            <kbd>Ctrl K</kbd>
            {searchOpen && <div className={styles.popover} aria-label="Matching pages">{filteredPages.length ? filteredPages.map(p => <Link key={p.path} to={'/'+p.path} onClick={() => {setSearch('');setSearchOpen(false)}}><Icon name={p.icon}/>{p.label}</Link>) : <p>No matching pages.</p>}<button className="button ghost full" onClick={() => setSearchOpen(false)}>Close</button></div>}
          </div>
          <div className={styles.statusWrap}>
            <button className={`${styles.pill} ${statusClass}`} onClick={() => setStatusOpen(!statusOpen)} aria-expanded={statusOpen}><span className={styles.dot}/>{status}<Icon name="chevron" size={14}/></button>
            {statusOpen && <div className={styles.popover}><strong>Backend connection</strong><p>{address}</p><p>{issue?.message ?? 'Connected to the local backend.'}</p>{missingKey && <p>LLM key is not configured.</p>}<button className="button secondary full" onClick={retry} disabled={query.isFetching}>Test connection</button><button className="button ghost full" onClick={disconnect}>Forget token and disconnect</button></div>}
          </div>
          <span className={styles.cost} title="Cost tracking will be implemented in M5">Cost —</span>
        </div>
      </header>
      {issue ? <div role="alert" className={`${styles.banner} ${statusClass}`}><Icon name={error === 'INVALID_TOKEN' ? 'key' : error === 'TIMEOUT' ? 'clock' : 'wifi'}/><div><strong>{status}.</strong> {issue.message} {error !== 'INVALID_TOKEN' && 'Retrying every 5 seconds.'}</div><button className="button secondary small" disabled={query.isFetching && error !== 'INVALID_TOKEN'} onClick={error === 'INVALID_TOKEN' ? disconnect : retry}>{error === 'INVALID_TOKEN' ? 'Update token' : 'Retry now'}</button></div>
      : missingKey && <div role="status" className={`${styles.banner} ${styles.warning}`}><Icon name="key"/><div><strong>The LLM key is missing.</strong> Add LLM_API_KEY to your backend's environment file and restart it. Local chat works without a key; AI model replies arrive in M5.</div><Link className="button secondary small" to="/settings#connection">How to fix</Link></div>}
      <main id="main-content" className={styles.content} tabIndex={-1}><Outlet/></main>
    </div>
  </div>
}
