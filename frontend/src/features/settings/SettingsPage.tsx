import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useSettingsQuery, useUpdateSettingsMutation, useLazyHealthQuery } from '../../api/baseApi'
import type { ApiError, Setting, SettingsPatch } from '../../api/contracts'
import { useAppSelector } from '../../app/store'
import { Icon } from '../../components/Icon'
import styles from './SettingsPage.module.scss'

type Theme = 'light' | 'dark' | 'system'
const schema = z.object({
  request_timeout: z.number().int().min(1, 'Enter a number from 1 to 120.').max(120, 'Enter a number from 1 to 120.'),
  log_level: z.enum(['DEBUG','INFO','WARNING','ERROR']),
  daily_briefing_time: z.string().regex(/^(?:[01]\d|2[0-3]):[0-5]\d$/, 'Enter a valid time.'),
  max_parallel_jobs: z.number().int().min(1, 'Enter a whole number from 1 to 16.').max(16, 'Enter a whole number from 1 to 16.'),
})
type FormValues = z.infer<typeof schema>
const keys: (keyof FormValues)[] = ['request_timeout','log_level','daily_briefing_time','max_parallel_jobs']
const labels = { request_timeout:'Request timeout (seconds)', log_level:'Log level', daily_briefing_time:'Daily briefing time', max_parallel_jobs:'Max parallel background jobs', api_port:'API port', data_folder:'Data folder' }
const descriptions = { request_timeout:'Maximum wait for regular API requests', log_level:'Backend request logging verbosity', daily_briefing_time:'Saved preference for M4 reminders', max_parallel_jobs:'Worker limit for M4 jobs', api_port:'Change PORT in backend/.env', data_folder:'Change DATABASE_URL in backend/.env' }
function formValues(rows: Setting[]): FormValues {
  const get = (key: string) => rows.find(row => row.key === key)?.value
  return {
    request_timeout: Number(get('request_timeout')),
    log_level: get('log_level') as FormValues['log_level'],
    daily_briefing_time: String(get('daily_briefing_time')),
    max_parallel_jobs: Number(get('max_parallel_jobs')),
  }
}
export function SettingsPage() {
  const { data, isLoading, isFetching, error, refetch } = useSettingsQuery()
  const [save, saveState] = useUpdateSettingsMutation()
  const [test, testState] = useLazyHealthQuery()
  const { address, health, issue, lastConnected } = useAppSelector(state => state.connection)
  const [feedback, setFeedback] = useState('')
  const [testFeedback, setTestFeedback] = useState('')
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem('lumi-theme')
    return saved === 'light' || saved === 'dark' ? saved : 'system'
  })
  const { register, handleSubmit, reset, formState: { errors, isDirty, dirtyFields } } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { request_timeout: 30, log_level:'INFO', daily_briefing_time:'07:30', max_parallel_jobs:4 },
  })
  useEffect(() => { if (data && !isDirty) reset(formValues(data.settings)) }, [data, isDirty, reset])
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const apply = () => { document.documentElement.dataset.theme = theme === 'system' ? mq.matches ? 'dark' : 'light' : theme }
    apply(); localStorage.setItem('lumi-theme', theme); mq.addEventListener('change', apply)
    return () => mq.removeEventListener('change', apply)
  }, [theme])
  async function submit(values: FormValues) {
    const patch: SettingsPatch = {}
    for (const key of keys) {
      if (dirtyFields[key] && data?.settings.find(row => row.key === key)?.editable) Object.assign(patch, { [key]: values[key] })
    }
    if (!Object.keys(patch).length) return
    setFeedback('')
    try {
      const result = await save(patch).unwrap()
      reset(formValues(result.settings))
      setFeedback('Changes saved. Restart the backend for settings marked as pending restart.')
    } catch { setFeedback('Changes could not be confirmed. Your entries are kept; reconnect and verify before retrying.') }
  }
  async function testConnection() {
    setTestFeedback('')
    try { await test(undefined, false).unwrap(); setTestFeedback('Connection successful.') }
    catch { setTestFeedback('Connection failed. See the banner for details.') }
  }
  const saveError = saveState.error as ApiError | undefined
  const offline = Boolean(issue)
  return <div className={styles.settings}>
    <form onSubmit={handleSubmit(submit)} noValidate>
      <div className={styles.heading}><div><h2>Settings</h2><p>Change what is safe while Lumi is running. Restart-required settings are marked.</p></div><div className={styles.actions}><button className="button secondary" type="button" disabled={!isDirty || saveState.isLoading} onClick={() => {if(data) reset(formValues(data.settings));setFeedback('');saveState.reset()}}>Discard</button><button className="button primary" type="submit" disabled={!data || !isDirty || saveState.isLoading || offline}>{saveState.isLoading ? <span className="spinner"/> : <Icon name="check"/>}{saveState.isLoading ? 'Saving…' : 'Save changes'}</button></div></div>
      {feedback && <div role="status" className={saveError ? styles.errorNotice : styles.successNotice}>{feedback}</div>}
      {saveError && <p role="alert" className={styles.errorNotice}>{saveError.message}</p>}
      <section aria-labelledby="runtime-title" className={styles.card}>
        <div className={styles.cardHeader}><div className={styles.iconTile}><Icon name="rules" size={21}/></div><div><h3 id="runtime-title">Runtime settings</h3><p>Configuration stored by the backend.</p></div></div>
        {isLoading && <div aria-label="Loading settings" className={styles.loading}>{Array.from({length:6},(_,i)=><div key={i}/>)}</div>}
        {error && !data && <div role="alert" className={styles.empty}><Icon name="info" size={30}/><h3>Could not load settings</h3><p>{(error as ApiError).message ?? 'Check your backend connection.'}</p><button className="button secondary" type="button" onClick={() => void refetch()} disabled={isFetching}>Try again</button></div>}
        {data && <>{offline && <p className={styles.stale}>Showing last known values. Reconnect to save changes.</p>}<div className={styles.tableWrap}><table><thead><tr><th>Setting</th><th>Value</th><th>Comes from</th><th>When it applies</th></tr></thead><tbody>
          {data.settings.map(row => {
            const editableKey = keys.find(key => key === row.key)
            const disabled = !row.editable || offline || saveState.isLoading
            const fieldError = editableKey && errors[editableKey]?.message
            return <tr key={row.key}><th scope="row"><label htmlFor={row.key}>{labels[row.key]}</label><small>{descriptions[row.key]}</small></th><td>
              {editableKey === 'log_level' ? <select id={row.key} disabled={disabled} {...register(editableKey)}><option>DEBUG</option><option>INFO</option><option>WARNING</option><option>ERROR</option></select> : editableKey === 'daily_briefing_time' ? <input id={row.key} type="time" disabled={disabled} {...register(editableKey)}/> : editableKey ? <input id={row.key} type="number" disabled={disabled} aria-invalid={Boolean(fieldError)} aria-describedby={fieldError ? row.key+'-error' : undefined} {...register(editableKey, {valueAsNumber:true})}/> : <output id={row.key} className={styles.readOnly} title={String(row.value)}>{row.value}</output>}
              {fieldError && <small id={row.key+'-error'} className={styles.fieldError}>{fieldError}</small>}
            </td><td><span className={styles.source}>{row.source === 'environment' ? 'env' : row.source === 'database' ? 'database' : 'default'}</span></td><td><span className={row.requires_restart ? styles.restart : styles.applies}><span className={styles.dot}/>{row.requires_restart ? row.restart_pending ? 'Restart pending' : 'Needs restart' : 'Applies now'}</span>{row.restart_pending && <small>Active: {row.active_value}</small>}</td></tr>
          })}
        </tbody></table></div></>}
      </section>
    </form>
    <section className={styles.card} id="connection"><div className={styles.cardHeader}><div className={styles.iconTile}><Icon name="plug" size={21}/></div><div><h3>Connection</h3><p>Local backend address and availability</p></div></div>
      <div className={styles.connectionRow}><div><strong>{address}</strong><p>{issue ? 'Connection interrupted' : 'Connected'} · {health?.name ?? 'Lumi'} {health?.version ?? ''}{lastConnected ? ' · ' + new Date(lastConnected).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}) : ''}</p></div><button type="button" className="button secondary" disabled={testState.isFetching} onClick={() => void testConnection()}><Icon name="plug"/>{testState.isFetching ? 'Testing…' : 'Test connection'}</button></div>
      {testFeedback && <p role="status" className={styles.testFeedback}>{testFeedback}</p>}
      {health && !health.llm_key_configured && <div className={styles.keyHelp}><Icon name="key"/><div><strong>LLM key missing</strong><p>Open backend/.env privately, set LLM_API_KEY, then restart the Python backend. Never paste a key into Git.</p></div></div>}
    </section>
    <div className={styles.bottomGrid}><section className={styles.card}><div className={styles.cardHeader}><div className={styles.iconTile}><Icon name="eye"/></div><div><h3>Appearance</h3><p>Choose your colour theme.</p></div></div><div className={styles.themeGroup} role="group" aria-label="Appearance">{(['light','dark','system'] as const).map(value => <button className={theme === value ? styles.selected : ''} type="button" aria-pressed={theme === value} key={value} onClick={() => setTheme(value)}>{value[0].toUpperCase()+value.slice(1)}</button>)}</div></section>
    <section className={styles.card}><div className={styles.cardHeader}><div className={styles.iconTile}><Icon name="info"/></div><div><h3>Which value wins?</h3><p>Configuration priority</p></div></div><ol className={styles.priority}><li>Operating system environment</li><li>Backend .env file</li><li>Saved SQLite settings</li><li>Built-in default</li></ol></section></div>
  </div>
}
