import {useEffect,useState} from 'react'
import {skipToken} from '@reduxjs/toolkit/query'
import {useAppSelector} from '../../app/store'
import type {ApiError} from '../../api/contracts'
import {Icon} from '../../components/Icon'
import type {Kind,Sort,View,WorkspaceRecord} from './contracts'
import {useRecordPageQuery,useRecordQuery} from './workspaceApi'
import {WindowedList} from './WindowedList'
import {RecordEditor} from './RecordEditor'
import {formatDate,todayLocal} from './utils'
import styles from './Workspace.module.scss'

const names:Record<View,string>={all:'All',open:'Open',today:'Due today',done:'Done',pinned:'Pinned',archived:'Archive',trashed:'Trash'}
const sortOptions:{value:Sort;label:string}[]=[{value:'updated_desc',label:'Recently updated'},{value:'created_desc',label:'Newest first'},{value:'title_asc',label:'Title A–Z'},{value:'due_asc',label:'Due date ↑'},{value:'priority_desc',label:'Priority high first'}]
function Highlight({text,query}:{text:string;query:string}){
  if(!query.trim())return <>{text}</>
  const term=query.trim().toLowerCase(),source=text.toLowerCase(),parts=[]
  let at=0,match=source.indexOf(term)
  while(match>=0){parts.push(<span key={'s'+at}>{text.slice(at,match)}</span>,<mark key={'m'+match}>{text.slice(match,match+term.length)}</mark>);at=match+term.length;match=source.indexOf(term,at)}
  parts.push(<span key={'end'}>{text.slice(at)}</span>)
  return <>{parts}</>
}
function RecordRow({record,query,selected,onClick}:{record:WorkspaceRecord;query:string;selected:boolean;onClick:()=>void}){
  const task=record.kind==='tasks'
  return <button className={`${styles.row} ${task?styles.taskRow:styles.noteRow} ${selected?styles.selectedRow:''}`} type="button" onClick={onClick} aria-pressed={selected}>
    <span className={styles.recordTitle}>{task?<span className={record.status==='done'?styles.checkedBox:styles.uncheckedBox}>{record.status==='done'&&<Icon name="check" size={13}/>}</span>:<Icon name="notes" size={20}/>}<span><strong className={task&&record.status==='done'?styles.completed:undefined}><Highlight text={record.title} query={query}/></strong>{!task&&<small><Highlight text={record.body||'No text yet'} query={query}/></small>}</span></span>
    {task?<><span className={styles.project}>{record.project||'—'}</span><span className={styles.due}>{record.due_at?formatDate(record.due_at):'—'}</span><span className={`${styles.priority} ${styles[record.priority]}`}><span/> {record.priority}</span></>:<span className={styles.noteDate}>{record.pinned&&<span className={styles.pin}>Pinned</span>}<small>{formatDate(record.updated_at)}</small></span>}
  </button>
}

export function WorkspacePage({kind}:{kind:Kind}){
  const task=kind==='tasks'
  const singular=task?'task':'note'
  const [search,setSearch]=useState(''),[q,setQ]=useState('')
  const [view,setView]=useState<View>('all'),[sort,setSort]=useState<Sort>(task?'due_asc':'updated_desc'),[project,setProject]=useState('')
  const [page,setPage]=useState(1),[pageSize,setPageSize]=useState(50)
  const [selected,setSelected]=useState<number|'new'|null>(null)
  const offline=Boolean(useAppSelector(state=>state.connection.issue))
  useEffect(()=>{const timer=setTimeout(()=>{setQ(search.trim());setPage(1)},250);return()=>clearTimeout(timer)},[search])
  const args={kind,view,q,project,sort,page,page_size:pageSize,today:todayLocal()}
  const list=useRecordPageQuery(args,{pollingInterval:10000,refetchOnMountOrArgChange:true})
  const data=list.currentData
  const recordQuery=useRecordQuery(typeof selected==='number'?{kind,id:selected}:skipToken,{pollingInterval:10000})
  const detail=recordQuery.currentData
  const total=data?.total??0
  const pages=Math.max(1,Math.ceil(total/pageSize))
  useEffect(()=>{if(data&&page>pages)setPage(pages)},[data,page,pages])
  const tabs:View[]=task?['all','open','today','done','archived','trashed']:['all','pinned','archived','trashed']
  const clear=()=>{setSearch('');setQ('');setProject('');setView('all');setPage(1)}
  const newRecord=()=>setSelected('new')
  return <div className={styles.page}>
    <header className={styles.pageHeading}><div><h2>{task?'Tasks':'Notes'}</h2><p>{data? (task?`${data.counts.all} tasks · ${data.counts.open} open`:`${data.counts.all} notes · ${data.counts.pinned} pinned`):task?'Manage your everyday work':'Capture and organize your notes'}</p></div><button className="button primary" onClick={newRecord}><span className={styles.plus}>+</span> New {singular}</button></header>
    <div className={`${styles.workspaceGrid} ${!task?styles.notesGrid:''} ${selected!==null?styles.withEditor:''}`}>
      <section className={styles.listCard} aria-label={task?'Task list':'Note list'}>
        <div className={styles.listControls}><div className={styles.searchInput}><Icon name="search"/><input aria-label={'Search '+kind} value={search} placeholder={'Search '+kind+'…'} maxLength={200} onChange={e=>setSearch(e.target.value)}/>{search&&<button className="button ghost small" onClick={()=>setSearch('')} aria-label="Clear search">×</button>}</div>
          <div className={styles.tabs} role="group" aria-label="Filter by status">{tabs.map(tab=><button key={tab} aria-pressed={view===tab} className={view===tab?styles.activeTab:undefined} onClick={()=>{setView(tab);setPage(1)}}>{names[tab]}{data&&<span>{data.counts[tab]}</span>}</button>)}</div>
          <div className={styles.filters}><label><span>Project</span><select aria-label="Filter by project" value={project} onChange={e=>{setProject(e.target.value);setPage(1)}}><option value="">All projects</option>{(data?.projects??(project?[project]:[])).map(value=><option value={value} key={value}>{value}</option>)}</select></label><label><span>Sort</span><select aria-label="Sort records" value={sort} onChange={e=>{setSort(e.target.value as Sort);setPage(1)}}>{sortOptions.filter(o=>task||!['due_asc','priority_desc'].includes(o.value)).map(option=><option key={option.value} value={option.value}>{option.label}</option>)}</select></label><button className="button ghost small" onClick={()=>void list.refetch()} disabled={list.isFetching}><Icon name="refresh" size={16}/>Refresh</button></div>
        </div>
        {offline&&<div className={styles.warning} role="status">Backend not reachable. {data?'Showing the last available list.':'Reconnect to load your records.'} Edits can be drafted, but not saved.</div>}
        {list.isFetching&&data&&<div className={styles.updating} role="status">Refreshing…</div>}
        {!data&&list.isFetching&&<div aria-label="Loading records" className={styles.skeleton}>{Array.from({length:6},(_,i)=><div key={i}/>)}</div>}
        {list.isError&&!data&&<div className={styles.placeholder} role="alert"><Icon name="info" size={30}/><h3>Could not load {kind}</h3><p>{(list.error as ApiError)?.message??'Check the backend connection.'}</p><button className="button secondary" onClick={()=>void list.refetch()}>Try again</button></div>}
        {list.isError&&data&&!offline&&<div className={styles.warning} role="status">Refresh failed. Showing last known records. <button className="button secondary small" onClick={()=>void list.refetch()}>Retry</button></div>}
        {data&&total===0&&<div className={styles.placeholder}><span className={styles.emptyIcon}><Icon name={task?'tasks':'notes'} size={34}/></span><h3>{q||project?'No matching '+kind:view==='trashed'?'Trash is empty':view==='archived'?'No archived '+kind:'No '+kind+' here yet'}</h3><p>{q||project?'Try fewer words or clear your filters.':view==='trashed'||view==='archived'?'Records can be restored from here.':'Create a record to get started.'}</p>{q||project||view!=='all'?<button className="button secondary" onClick={clear}>Clear filters</button>:<button className="button primary" onClick={newRecord}>+ New {singular}</button>}</div>}
        {data&&data.items.length>0&&<>{task&&<div className={styles.tableHead}><span>Task</span><span>Project</span><span>Due</span><span>Priority</span></div>}<WindowedList key={JSON.stringify(args)} items={data.items} rowHeight={task?65:96} height={task?455:480} label={kind} render={item=><RecordRow record={item} query={q} selected={selected===item.id} onClick={()=>setSelected(item.id)}/>}/></>}
        {data&&<footer className={styles.pagination}><span>{total===0?'0 records':`${(page-1)*pageSize+1}–${Math.min(page*pageSize,total)} of ${total}`}{q?' · searched by backend':''}</span><div><label>Rows <select aria-label="Records per page" value={pageSize} onChange={e=>{setPageSize(Number(e.target.value));setPage(1)}}>{[25,50,100,200].map(n=><option key={n}>{n}</option>)}</select></label><button className="button secondary small" disabled={page<=1} onClick={()=>setPage(p=>p-1)} aria-label="Previous page">‹</button><span>{page} / {pages}</span><button className="button secondary small" disabled={page>=pages} onClick={()=>setPage(p=>p+1)} aria-label="Next page">›</button></div></footer>}
      </section>
      {selected==='new'&&<RecordEditor key={kind+':new'} kind={kind} record={null} offline={offline} onClose={()=>setSelected(null)} onCreated={result=>{setSelected(result.id);setView('all');setProject('');setSearch('');setQ('');setPage(1)}}/>}
      {typeof selected==='number'&&detail&&<RecordEditor key={kind+':'+detail.id} kind={kind} record={detail} offline={offline} onClose={()=>setSelected(null)} onCreated={result=>setSelected(result.id)}/>}
      {typeof selected==='number'&&!detail&&<section className={styles.editor}><div className={styles.editorTop}><h3>{recordQuery.isFetching?'Loading record…':'Could not load record'}</h3><button className="button ghost small" onClick={()=>setSelected(null)}>Close</button></div>{recordQuery.isError&&<button className="button secondary" onClick={()=>void recordQuery.refetch()}>Try again</button>}</section>}
      {!task&&selected===null&&<section className={styles.editor}><div className={styles.placeholder}><span className={styles.emptyIcon}><Icon name="notes" size={34}/></span><h3>Select a note</h3><p>Choose a note from the list or start a new one.</p><button className="button secondary" onClick={newRecord}>New note</button></div></section>}
    </div>
  </div>
}
