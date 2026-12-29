import { useState } from 'react'
import { Icon } from '../../components/Icon'
import { localInstant } from '../calendar/dateTime'
import { useSettingsQuery } from '../../api/baseApi'
import { useSchedulesQuery,useCreateScheduleMutation,useScheduleActiveMutation,type Schedule } from './jobsApi'
import { dateLabel,messageOf,useWriteKeys } from './utils'
import styles from './M4.module.scss'

const localZone=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'
function tomorrowAt(time:string){
  const date=new Date();date.setDate(date.getDate()+1)
  return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}T${time}`
}
export function SchedulesPanel(){
  const query=useSchedulesQuery(undefined,{pollingInterval:3000}),settings=useSettingsQuery()
  const [show,setShow]=useState(false),[title,setTitle]=useState(''),[date,setDate]=useState(tomorrowAt('09:00')),[zone,setZone]=useState(localZone)
  const [kind,setKind]=useState<Schedule['kind']>('reminder'),[repeat,setRepeat]=useState<Schedule['repeat']>('once'),[missed,setMissed]=useState<Schedule['missed']>('late'),[error,setError]=useState('')
  const [create,creating]=useCreateScheduleMutation(),[toggle,toggling]=useScheduleActiveMutation(),keys=useWriteKeys()
  function open(type:Schedule['kind']){
    setShow(true);setError('');setKind(type);setTitle(type==='briefing'?'Daily briefing':'')
    setRepeat(type==='briefing'?'daily':'once');setMissed('late')
    const preferred=settings.data?.settings.find(s=>s.key==='daily_briefing_time')?.value
    setDate(tomorrowAt(type==='briefing'&&typeof preferred==='string'?preferred:'09:00'))
  }
  async function save(){
    setError('')
    let instant:number|null
    try{instant=localInstant(date,zone)}catch{instant=null}
    if(instant===null||!title.trim()){setError('Enter a title, valid time and IANA time zone.');return}
    const body={title:title.trim(),kind,first_run:new Date(instant).toISOString(),timezone:zone,repeat,missed},signature=JSON.stringify(body)
    try{await create({...body,key:keys.key(signature)}).unwrap();keys.done(signature);setShow(false)}
    catch(e){setError(messageOf(e))}
  }
  async function change(s:Schedule){const signature=s.id+':'+!s.active;setError('')
    try{await toggle({id:s.id,active:!s.active,key:keys.key(signature)}).unwrap();keys.done(signature)}catch(e){setError(messageOf(e))}}
  return <section className={styles.card}>
    <div className={styles.cardHead}><div><h3>Reminders & daily briefing</h3><p>Schedules run on the backend, even when the chat is closed.</p></div><div className={styles.actions}><button className="button secondary" onClick={()=>open('briefing')}>+ Daily briefing</button><button className="button primary" onClick={()=>open('reminder')}>+ Reminder</button></div></div>
    {show&&<form className={styles.form} onSubmit={e=>{e.preventDefault();void save()}}>
      <h3 style={{margin:0}}>{kind==='briefing'?'New daily briefing':'New reminder'}</h3>
      <div className={styles.formGrid}><label>Title<input required value={title} onChange={e=>setTitle(e.target.value)} maxLength={160}/></label>
      <label>First run<input required type="datetime-local" value={date} onChange={e=>setDate(e.target.value)}/></label>
      <label>Time zone (IANA)<input required value={zone} onChange={e=>setZone(e.target.value)} placeholder="Asia/Kolkata"/></label>
      <label>Repeat<select value={repeat} disabled={kind==='briefing'} onChange={e=>setRepeat(e.target.value as Schedule['repeat'])}><option value="once">Once</option><option value="daily">Every day</option><option value="weekly">Every week</option><option value="monthly">Every month</option></select></label>
      <label>When a run is missed<select value={missed} onChange={e=>setMissed(e.target.value as Schedule['missed'])}><option value="late">Run late</option><option value="merge">Merge missed runs</option><option value="drop">Drop missed runs</option></select></label></div>
      <p className={styles.muted}>{kind==='briefing'?'Morning briefings missed after noon in this time zone are skipped.':'Late runs are queued, merged or skipped based on your selection.'}</p>
      <div className={styles.actions}><button className="button primary" disabled={creating.isLoading}>Save schedule</button><button type="button" className="button secondary" onClick={()=>setShow(false)}>Cancel</button></div>
    </form>}
    {error&&<p role="alert" className={styles.error+' '+styles.inside}>{error}</p>}
    {query.isError?<div className={styles.empty}>Schedules could not be loaded. <button className="button secondary" onClick={()=>void query.refetch()}>Retry</button></div>:query.isLoading?<div className={styles.empty}>Loading schedules…</div>:!query.data?.items.length?<div className={styles.empty}><Icon name="calendar" size={30}/><strong>No schedules</strong>Create a reminder or a recurring local briefing.</div>:
      query.data.items.map(s=><article className={styles.scheduleRow} key={s.id}><span className={styles.itemIcon}><Icon name={s.kind==='briefing'?'sparkles':'clock'} size={21}/></span><div className={styles.itemDetails}><strong>{s.title}</strong><small>{dateLabel(s.next_run)} · {s.repeat} · {s.timezone}</small><small>Missed: {s.missed} · {s.last_note}</small>{s.last_run!==null&&<small>Last queued: {dateLabel(s.last_run)}</small>}</div><span className={styles.pill} data-state={s.active?'ready':'paused'}>{s.active?'On':s.next_run===null?'Finished':'Off'}</span><button className="button secondary small" disabled={s.next_run===null||toggling.isLoading} onClick={()=>void change(s)}>{s.active?'Disable':'Enable'}</button></article>)}
  </section>
}
