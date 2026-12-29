import {useMemo,useState} from 'react'
import {Icon} from '../../components/Icon'
import {useAppSelector} from '../../app/store'
import {useEventsQuery} from './calendarApi'
import type {Occurrence} from './contracts'
import {addDays,addMonths,clock,dateKey,dayBoundary,daysFor,displayDay,intersects,zoneLabel} from './dateTime'
import {EventEditor} from './EventEditor'
import styles from './Calendar.module.scss'

type View='month'|'week'|'day'
type Cell={key:string;start:number;end:number}
const zones=['Asia/Kolkata','UTC','Europe/Zurich','Europe/London','America/New_York','America/Los_Angeles','Asia/Tokyo','Australia/Sydney']
function EventPill({event,zone,cell,onSelect}:{event:Occurrence;zone:string;cell:Cell;onSelect:()=>void}){
 return <button type="button" title={event.title+' — '+clock(event.start,zone)+'–'+clock(event.end,zone)+' · '+event.timezone} onClick={onSelect} className={styles.eventPill} data-clash={event.clash}>
  <span>{event.all_day?'All day':Date.parse(event.start)<cell.start?'↳ continues':clock(event.start,zone)} {event.recurrence?'↻':''}{event.exception?' · moved':''}</span><strong>{event.title}</strong>{event.clash&&<small>Overlaps</small>}
 </button>
}
function Timeline({cell,events,zone,onSelect,onNew}:{cell:Cell;events:Occurrence[];zone:string;onSelect:(event:Occurrence)=>void;onNew:()=>void}){
 const hourHeight=52,hours=(cell.end-cell.start)/3600000
 const timed=events.filter(e=>!e.all_day).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start))
 const laneEnds:number[]=[]
 const positioned=timed.map(e=>{const start=Math.max(cell.start,Date.parse(e.start));const end=Math.min(cell.end,Date.parse(e.end));let lane=laneEnds.findIndex(t=>t<=start);if(lane===-1)lane=laneEnds.length;laneEnds[lane]=end;return {e,start,end,lane}})
 return <section className={styles.timelineDay}>
  <button className={styles.dayHeading} onClick={onNew}>{displayDay(cell.key,{weekday:'short',day:'numeric',month:'short'})}<span>+</span></button>
  <div className={styles.allDay}>{events.filter(x=>x.all_day).map(e=><EventPill key={e.id+e.original} event={e} zone={zone} cell={cell} onSelect={()=>onSelect(e)}/>)}</div>
  {hours!==24&&<div className={styles.clockChange}>{hours}-hour clock-change day</div>}
  <div className={styles.timeline} style={{height:Math.max(0,hours)*hourHeight}}>
   {Array.from({length:Math.ceil(hours)},(_,i)=><div key={i} className={styles.hour} style={{top:i*hourHeight}}><span>{clock(cell.start+i*3600000,zone)}{hours>24?' '+zoneLabel(cell.start+i*3600000,zone):''}</span></div>)}
   {positioned.map(({e,start,end,lane})=><button title={e.title} className={styles.timelineEvent} data-clash={e.clash} key={e.id+e.original} onClick={()=>onSelect(e)} style={{top:(start-cell.start)/3600000*hourHeight,left:`calc(42px + (100% - 44px) * ${lane/Math.max(1,laneEnds.length)})`,width:`calc((100% - 44px) / ${Math.max(1,laneEnds.length)} - 3px)`,height:Math.max(28,(end-start)/3600000*hourHeight)}}><strong>{e.title}{e.recurrence?' ↻':''}</strong><small>{clock(e.start,zone)}–{clock(e.end,zone)}{e.exception?' · moved':''}</small>{e.clash&&<small>Clash</small>}</button>)}
  </div>
 </section>
}
export function CalendarPage(){
 const defaultZone=Intl.DateTimeFormat().resolvedOptions().timeZone||'Asia/Kolkata'
 const [zone,setZone]=useState(defaultZone),[view,setView]=useState<View>('month'),[sunday,setSunday]=useState(false)
 const [anchor,setAnchor]=useState(()=>dateKey(Date.now(),defaultZone)),[editor,setEditor]=useState<{day:string;event:Occurrence|null}|null>(null)
 const offline=Boolean(useAppSelector(s=>s.connection.issue))
 const days=useMemo(()=>daysFor(anchor,view,sunday).map(key=>({key,start:dayBoundary(key,zone),end:dayBoundary(addDays(key,1),zone)})),[anchor,view,sunday,zone])
 const range={start:new Date(days[0].start).toISOString(),end:new Date(days[days.length-1].end).toISOString()}
 const query=useEventsQuery(range,{pollingInterval:15000})
 const items=query.currentData?.items??[]
 const today=dateKey(Date.now(),zone)
 const title=view==='month'?displayDay(anchor,{month:'long',year:'numeric'}):view==='week'?displayDay(days[0].key,{day:'numeric',month:'short'})+' – '+displayDay(days[6].key,{day:'numeric',month:'short',year:'numeric'}):displayDay(anchor,{weekday:'long',day:'numeric',month:'long',year:'numeric'})
 const move=(direction:number)=>setAnchor(old=>view==='month'?addMonths(old,direction):addDays(old,direction*(view==='week'?7:1)))
 const select=(event:Occurrence)=>setEditor({day:dateKey(event.start,zone),event})
 const newEvent=(day=anchor)=>setEditor({day,event:null})
 return <div className={styles.page}>
  <header className={styles.heading}><div><h2>Calendar</h2><p>Plan events, repeats and time across zones.</p></div><button className="button primary" onClick={()=>newEvent()}>+ New event</button></header>
  <div className={styles.calendarLayout} data-editor={!!editor}>
   <section className={styles.calendarCard}>
    <div className={styles.toolbar}><div><h3>{title}</h3><span className={styles.muted}><Icon name="clock" size={14}/> Shown in {zone}</span></div><div className={styles.controls}><button className="button secondary small" aria-label="Previous period" onClick={()=>move(-1)}>‹</button><button className="button secondary small" onClick={()=>setAnchor(today)}>Today</button><button className="button secondary small" aria-label="Next period" onClick={()=>move(1)}>›</button></div></div>
    <div className={styles.filters}><div className={styles.segment}>{(['day','week','month'] as const).map(v=><button key={v} aria-pressed={view===v} onClick={()=>setView(v)}>{v[0].toUpperCase()+v.slice(1)}</button>)}</div><label>Time zone <select value={zone} onChange={e=>setZone(e.target.value)}>{[...new Set([defaultZone,...zones])].map(z=><option key={z}>{z}</option>)}</select></label><label>Week starts <select value={sunday?'sun':'mon'} onChange={e=>setSunday(e.target.value==='sun')}><option value="mon">Monday</option><option value="sun">Sunday</option></select></label></div>
    {offline&&<div role="status" className={styles.warning}>Backend not reachable. Showing the last available events.</div>}
    {query.isError&&<div role="alert" className={styles.error}>Could not load events. <button className="button secondary small" onClick={()=>void query.refetch()}>Retry</button></div>}
    {query.isFetching&&<p className={styles.loading}>Loading calendar…</p>}
    {view==='month'?<div className={styles.monthScroll}><div className={styles.month}><div className={styles.weekHeaders}>{days.slice(0,7).map(d=><span key={d.key}>{displayDay(d.key,{weekday:'short'})}</span>)}</div><div className={styles.monthGrid}>{days.map(cell=>{const events=items.filter(e=>intersects(e.start,e.end,cell.start,cell.end));return <div className={styles.monthCell} key={cell.key} data-outside={cell.key.slice(0,7)!==anchor.slice(0,7)}><button className={styles.dayNumber} data-today={cell.key===today} aria-label={'New event on '+cell.key} onClick={()=>newEvent(cell.key)}>{Number(cell.key.slice(8))}</button><div className={styles.dayEvents}>{events.map(e=><EventPill key={e.id+e.original} event={e} zone={zone} cell={cell} onSelect={()=>select(e)}/>)}</div></div>})}</div></div></div>:<div className={styles.timelineScroll}><div className={styles.timelineGrid} style={{gridTemplateColumns:`repeat(${days.length},minmax(${view==='day'?'240px':'125px'},1fr))`}}>{days.map(cell=><Timeline key={cell.key} cell={cell} events={items.filter(e=>intersects(e.start,e.end,cell.start,cell.end))} zone={zone} onSelect={select} onNew={()=>newEvent(cell.key)}/>)}</div></div>}
    <footer className={styles.footer}><span className={styles.legend}><i/> Event</span><span>↻ Repeating</span><span>Moved · Exception</span><span className={styles.legend}><i data-clash/> Overlap</span>{!query.isFetching&&items.length===0&&<span>No events in this period.</span>}</footer>
   </section>
   {editor&&<EventEditor key={editor.event?editor.event.id+editor.event.original:editor.day} day={editor.day} zone={zone} event={editor.event} offline={offline} onClose={()=>setEditor(null)} onSaved={()=>{setEditor(null);void query.refetch()}}/>}
  </div>
 </div>
}
