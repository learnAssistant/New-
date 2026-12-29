import { useSearchParams } from 'react-router-dom'
import { useState } from 'react'
import { Icon } from '../../components/Icon'
import { useJobsQuery,useEnqueueMutation,usePauseQueueMutation,useJobActionMutation,type JobFilter,type Priority,type Job } from './jobsApi'
import { activeJob,dateLabel,messageOf,stateLabel,useWriteKeys } from './utils'
import { SchedulesPanel } from './SchedulesPanel'
import { UploadsPanel } from '../uploads/UploadsPanel'
import styles from './M4.module.scss'

const filters:{value:JobFilter;label:string}[]=[{value:'all',label:'All'},{value:'running',label:'Running'},{value:'waiting',label:'Waiting'},{value:'retry_wait',label:'Retrying'},{value:'finished',label:'Finished'},{value:'dead',label:'Dead list'}]
type Tab='Queue'|'Reminders'|'Uploads'
export function JobsPage(){
  const [params,setParams]=useSearchParams()
  const current=params.get('tab');const tab:Tab=current==='uploads'?'Uploads':current==='reminders'?'Reminders':'Queue'
  const setTab=(value:Tab)=>setParams(value==='Queue'?{}:{tab:value.toLowerCase()},{replace:true})
  const [state,setState]=useState<JobFilter>('all'),[offset,setOffset]=useState(0)
  const [form,setForm]=useState(false),[title,setTitle]=useState('Workspace briefing'),[priority,setPriority]=useState<Priority>('normal'),[error,setError]=useState('')
  const [expanded,setExpanded]=useState<number|null>(null)
  const query=useJobsQuery({state,offset},{pollingInterval:1500}),data=query.currentData
  const [enqueue,enqueuing]=useEnqueueMutation(),[pause,pausing]=usePauseQueueMutation(),[action,acting]=useJobActionMutation(),keys=useWriteKeys()
  async function add(){
    setError('');const body={title:title.trim(),priority,max_attempts:5},sig=JSON.stringify(body)
    if(!body.title)return
    try{await enqueue({...body,key:keys.key(sig)}).unwrap();keys.done(sig);setForm(false);setState('all');setOffset(0)}
    catch(e){setError(messageOf(e))}
  }
  async function pauseAll(){
    const paused=!data?.paused,sig='queue:'+paused;setError('')
    try{await pause({paused,key:keys.key(sig)}).unwrap();keys.done(sig)}catch(e){setError(messageOf(e))}
  }
  async function control(job:Job,kind:'cancel'|'retry'){
    const sig=job.id+':'+kind;setError('')
    try{await action({id:job.id,action:kind,key:keys.key(sig)}).unwrap();keys.done(sig)}catch(e){setError(messageOf(e))}
  }
  const count=(name:string)=>data?.counts[name]??0
  return <section className={styles.page}>
    <div className={styles.heading}><div><h2>Jobs</h2><p>Background work, scheduled reminders and local document staging.</p></div><div className={styles.actions}><button className="button secondary" disabled={!data||pausing.isLoading} onClick={()=>void pauseAll()}>{data?.paused?'▷ Resume queue':'Ⅱ Pause new jobs'}</button><button className="button primary" onClick={()=>{setTab('Queue');setForm(!form)}}>+ New job</button></div></div>
    <div className={styles.stats}>
      <article className={styles.stat}><span>Running</span><strong>{data?count('running'):'—'}</strong><small>{data?data.max_parallel+' parallel jobs allowed':'Checking queue'}</small></article>
      <article className={styles.stat}><span>Waiting</span><strong>{data?count('queued')+count('retry_wait'):'—'}</strong><small>{data?.paused?'Queue paused':'Ready or scheduled'}</small></article>
      <article className={styles.stat}><span>Failed</span><strong>{data?count('retry_wait')+count('dead'):'—'}</strong><small>{count('retry_wait')} retrying · {count('dead')} dead</small></article>
      <article className={styles.stat}><span>Finished today</span><strong>{data?.finished_today??'—'}</strong><small>Successful jobs · UTC day</small></article>
    </div>
    {data?.paused&&<div className={styles.notice} role="status">Queue paused. Running work can finish; new jobs wait.</div>}
    {error&&<div className={styles.error} role="alert">{error}</div>}
    <div className={styles.tabs} role="tablist" aria-label="Job sections">{(['Queue','Reminders','Uploads'] as Tab[]).map(t=><button key={t} role="tab" aria-selected={t===tab} onClick={()=>setTab(t)}>{t}</button>)}</div>
    {tab==='Reminders'?<SchedulesPanel/>:tab==='Uploads'?<UploadsPanel/>:<section className={styles.card}>
      <div className={styles.cardHead}><div><h3>Job queue</h3><p>Highest priority ready work starts first. Failed jobs retry with backoff.</p></div><button className="button ghost small" onClick={()=>void query.refetch()}><Icon name="refresh" size={16}/> Refresh</button></div>
      {form&&<form className={styles.form} onSubmit={e=>{e.preventDefault();void add()}}><div className={styles.formGrid}><label>Briefing job name<input required maxLength={160} value={title} onChange={e=>setTitle(e.target.value)}/></label><label>Priority<select value={priority} onChange={e=>setPriority(e.target.value as Priority)}><option value="high">High</option><option value="normal">Normal</option><option value="low">Low</option></select></label></div><div className={styles.actions}><button className="button primary" disabled={enqueuing.isLoading}>Queue briefing</button><button type="button" className="button secondary" onClick={()=>setForm(false)}>Cancel</button></div></form>}
      <div className={styles.filters}>{filters.map(f=><button key={f.value} aria-pressed={state===f.value} onClick={()=>{setState(f.value);setOffset(0)}}>{f.label}</button>)}</div>
      {query.isError?<div className={styles.empty}>Queue could not be loaded. <button className="button secondary" onClick={()=>void query.refetch()}>Retry</button></div>:query.isLoading?<div className={styles.empty}>Loading queue…</div>:!data?.items.length?<div className={styles.empty}><Icon name="clock" size={30}/><strong>No jobs in this view</strong>Queue a workspace briefing, set a reminder, send a chat or upload a file.</div>:
        <div className={styles.tableWrap}><table className={styles.table}><thead><tr><th>Job / work</th><th>Priority</th><th>Status</th><th>Progress</th><th>Tries</th><th>Actions</th></tr></thead><tbody>{data.items.map(j=><tr key={j.id}><td><span className={styles.cellTitle}><span className={styles.id}>#{j.id}</span>{j.title}</span>{j.state==='retry_wait'&&<p>Next try: {dateLabel(j.available_at)}</p>}{j.error&&<p>{j.error}</p>}{expanded===j.id&&<pre className={styles.mono}>{j.output||'No output yet.'}</pre>}</td><td>{j.priority}</td><td><span className={styles.pill} data-state={j.state}>{stateLabel(j.state)}</span></td><td><div className={styles.progress}><progress value={j.progress} max={100} aria-label={j.title+' progress'}/>{j.progress}%</div></td><td>{j.attempts} of {j.max_attempts}</td><td><div className={styles.actions}>{activeJob(j)&&<button className="button secondary small" disabled={acting.isLoading} onClick={()=>void control(j,'cancel')}>Cancel</button>}{['dead','retry_wait','cancelled'].includes(j.state)&&j.retryable&&<button className="button secondary small" disabled={acting.isLoading} onClick={()=>void control(j,'retry')}>Retry</button>}<button className="button ghost small" aria-expanded={expanded===j.id} onClick={()=>setExpanded(expanded===j.id?null:j.id)}>{expanded===j.id?'Hide':'Details'}</button></div></td></tr>)}</tbody></table></div>}
      <div className={styles.footer}><span>{data?.total??0} jobs</span><div className={styles.actions}><button className="button secondary small" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-40))}>Previous</button><button className="button secondary small" disabled={offset+40>=(data?.total??0)} onClick={()=>setOffset(offset+40)}>Next</button></div></div>
    </section>}
  </section>
}
