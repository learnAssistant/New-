import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { skipToken } from '@reduxjs/toolkit/query'
import { Icon } from '../../components/Icon'
import { useConversationQuery,useConversationsQuery,useJobQuery,useSendChatMutation,useJobActionMutation,type Job } from '../jobs/jobsApi'
import { activeJob,dateLabel,messageOf,stateLabel,useWriteKeys } from '../jobs/utils'
import { useJobStream } from './useJobStream'
import styles from '../jobs/M4.module.scss'
import { useData,dollars,type Models,type Usage,type Stored,type Custom } from '../assistant/assistantApi'

function MessageText({text,streaming=false,markdown=false}:{text:string;streaming?:boolean;markdown?:boolean}){
  const [expanded,setExpanded]=useState(false)
  const long=text.length>2200
  return <><div className={styles.msgText}>{markdown?<ReactMarkdown skipHtml disallowedElements={['img','a']} unwrapDisallowed>{long&&!expanded?text.slice(0,2200)+'…':text}</ReactMarkdown>:long&&!expanded?text.slice(0,2200)+'…':text}{streaming&&<span className={styles.cursor} aria-hidden="true"/>}</div>
    {long&&<button className="button ghost small" onClick={()=>setExpanded(!expanded)}>{expanded?'Show less':`Show more (${text.length.toLocaleString()} characters)`}</button>}</>
}
function Reply({job,onAction,busy,dropped}:{job:Job;onAction:(id:number,action:'cancel'|'retry'|'continue')=>void;busy:boolean;dropped:boolean}){
  const usage=useData<Usage>("usage/"+job.id,activeJob(job)?5000:0)
  return <article className={styles.msg}><span className={styles.msgIcon}><Icon name="sparkles" size={17}/></span><div className={styles.msgBody}>
    <p className={styles.msgLabel}>Lumi · {job.assistant??"local"}</p>
    <MessageText text={job.output|| (activeJob(job)?'Preparing your workspace overview…':'No reply text saved.')} streaming={job.state==='running'} markdown={!!job.assistant&&job.assistant!=='local'}/>
    {job.state==="succeeded"&&(job.assistant==="task"||job.assistant==="calendar")&&<Link to="/approvals">Review and propose workspace change</Link>}
    {job.route_reason&&<p className={styles.muted}>{job.route_reason}</p>}
    {usage.data&&job.assistant&&job.assistant!=="local"&&<p className={styles.muted}>{dollars(usage.data.total_picos)} · {usage.data.items.length} attempt(s) · <Link to="/usage">Usage ledger</Link></p>}
    <div className={styles.msgActions}><span className={styles.pill} data-state={job.state} role="status">{stateLabel(job.state)}</span>
    {dropped&&activeJob(job)&&<span className={styles.notice}>Stream interrupted. Reconnecting to the saved reply…</span>}
    {job.error&&<span className={styles.muted}>{job.error}</span>}
    {activeJob(job)?<button className="button secondary small" disabled={busy} onClick={()=>onAction(job.id,'cancel')}>Stop</button>:
      (job.state==='cancelled'||job.state==='dead')&&job.retryable&&<><button className="button secondary small" onClick={()=>onAction(job.id,'continue')} disabled={busy}>Continue</button><button className="button ghost small" onClick={()=>onAction(job.id,'retry')} disabled={busy}>Retry</button></>}
    </div></div></article>
}
export function ChatPage(){
  const [assistant,setAssistant]=useState("local"),[model,setModel]=useState("")
  const models=useData<Models>("models"),custom=useData<{items:Stored<Custom>[]}>("assistants")
  const [selected,setSelected]=useState<number|null>(null),[draft,setDraft]=useState(''),[error,setError]=useState('')
  const [offset,setOffset]=useState(0),[submitted,setSubmitted]=useState<number|null>(null)
  const keys=useWriteKeys(),[send,sendState]=useSendChatMutation(),[action,actionState]=useJobActionMutation()
  const list=useConversationsQuery(offset,{pollingInterval:5000})
  const conversation=useConversationQuery(selected??skipToken,{pollingInterval:2000})
  const data=conversation.currentData
  const candidate=data?.jobs.filter(j=>activeJob(j)).at(-1)??data?.jobs.at(-1)
  const liveId=submitted??candidate?.id??null
  const poll=useJobQuery(liveId??skipToken,{pollingInterval:1500})
  const baseline=poll.currentData??(candidate?.id===liveId?candidate:undefined)
  const stream=useJobStream(liveId,liveId!==null&&(!baseline||activeJob(baseline)))
  const live=stream?.job&&(!baseline||stream.job.updated_at>=baseline.updated_at)?stream.job:baseline
  const jobs=data?.jobs.map(j=>live?.id===j.id&&live.updated_at>=j.updated_at?live:j)??[]
  if(live&&!jobs.some(j=>j.id===live.id)&&live.conversation_id===selected)jobs.push(live)
  const busy=jobs.some(activeJob)||sendState.isLoading||activeJob(live)
  const messages=useRef<HTMLDivElement>(null),stick=useRef(true)
  useEffect(()=>{if(stick.current&&messages.current)messages.current.scrollTop=messages.current.scrollHeight},[data,live?.output])
  function choose(id:number|null){setSelected(id);setSubmitted(null);setDraft('');setError('');stick.current=true}
  async function submit(){
    const text=draft.trim();if(!text||busy)return
    setError('')
    const signature=JSON.stringify([selected,text,assistant,model])
    try{
      const result=await send({key:keys.key(signature),text,conversation_id:selected,...(assistant!=="local"?{assistant,model}:{})}).unwrap()
      keys.done(signature);setSelected(result.conversation_id);setSubmitted(result.id);setDraft('');stick.current=true
    }catch(e){setError(messageOf(e))}
  }
  async function control(id:number,kind:'cancel'|'retry'|'continue'){
    const signature=id+':'+kind;setError('')
    try{await action({key:keys.key(signature),id,action:kind}).unwrap();keys.done(signature);setSubmitted(id);void conversation.refetch();void poll.refetch()}
    catch(e){setError(messageOf(e))}
  }
  const paired=new Map(jobs.map(j=>[j.user_message_id,j]))
  const linked=new Set(jobs.map(j=>j.assistant_message_id).filter(Boolean))
  return <section className={styles.page}>
    <div className={styles.heading}><div><h2>Chat</h2><p>Your local conversations and live replies</p></div><span className={styles.pill} data-state="ready">{assistant==="local"?"Local briefing · no model cost":"Model assistant · configured provider"}</span></div>
    <div className={styles.chatLayout}>
      <aside className={styles.chatSide} aria-label="Conversations"><div className={styles.chatSideHead}><h3>Conversations</h3><button className="button primary full" onClick={()=>choose(null)}>+ New chat</button></div>
        {list.isError?<div className={styles.empty}><button className="button secondary" onClick={()=>void list.refetch()}>Retry loading</button></div>:
        <div className={styles.chatList}>{list.data?.items.map(c=><button key={c.id} aria-current={selected===c.id} onClick={()=>choose(c.id)}><Icon name="chat" size={16}/><span><strong>{c.title}</strong><small>{dateLabel(Date.parse(c.updated_at)/1000)}</small></span></button>)}
        {!list.isLoading&&!list.data?.items.length&&<p className={styles.muted}>No conversations yet.</p>}</div>}
        {(list.data?.total??0)>50&&<div className={styles.footer}><button className="button ghost small" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-50))}>Previous</button><button className="button ghost small" disabled={offset+50>=(list.data?.total??0)} onClick={()=>setOffset(offset+50)}>Next</button></div>}
      </aside>
      <div className={styles.chatMain}>
        <header className={styles.chatHeader}><strong>{data?.title??'New conversation'}</strong><span>Persistent local history</span></header>
        <div className={styles.messages} ref={messages} onScroll={e=>{const el=e.currentTarget;stick.current=el.scrollHeight-el.scrollTop-el.clientHeight<60}}>
          {selected===null?<div className={styles.welcome}><span className={styles.itemIcon}><Icon name="sparkles" size={28}/></span><h2>What’s in your workspace?</h2><p>Send a message for a live overview of your open tasks, notes and calendar. Select an assistant below for model replies, or use the offline briefing.</p><button className="button secondary" onClick={()=>setDraft('Give me a local workspace briefing')}>Get my workspace briefing</button></div>:
            conversation.isError?<div className={styles.error} role="alert">Could not load conversation. <button className="button secondary small" onClick={()=>void conversation.refetch()}>Retry</button></div>:
            !data?<p className={styles.muted}>Loading conversation…</p>:<>
            {data.older_messages&&<p className={styles.muted}>Showing the latest 200 saved messages.</p>}
            {data.messages.filter(m=>!linked.has(m.id)).map(m=><div key={m.id} style={{display:'contents'}}>
              <article className={styles.msg} data-role={m.role}><span className={styles.msgIcon}><Icon name={m.role==='user'?'chat':'sparkles'} size={17}/></span><div className={styles.msgBody}><p className={styles.msgLabel}>{m.role==='user'?'You':m.role}</p><MessageText text={m.text}/></div></article>
              {paired.has(m.id)&&<Reply job={paired.get(m.id)!} onAction={(id,a)=>void control(id,a)} busy={actionState.isLoading} dropped={stream?.state==='lost'&&paired.get(m.id)?.id===liveId}/>}
            </div>)}
          </>}
        </div>
        <div className={styles.composer}>
          <div className={styles.actions}><label>Assistant <select aria-label="Assistant" value={assistant} disabled={busy} onChange={e=>setAssistant(e.target.value)}><option value="local">Local briefing</option><option value="auto">Automatic routing</option><option value="general">General</option><option value="personal">Personal</option><option value="calendar">Calendar</option><option value="task">Task</option>{custom.data?.items?.map(a=><option key={a.id}>{a.name}</option>)}</select></label>{assistant!=="local"&&<label>Model <select aria-label="Model" value={model} onChange={e=>setModel(e.target.value)}><option value="">Default model</option>{models.data?.items?.map(m=><option key={m.name} disabled={!m.available}>{m.name}</option>)}</select></label>}</div>
          {(error||poll.isError&&activeJob(live))&&<div className={styles.error} role="alert">{error||'Connection lost. Saved text will be restored when the backend returns.'}</div>}
          <div className={styles.composerBox}><textarea aria-label="Message" placeholder={busy?'Reply in progress…':'Ask for a workspace briefing…'} value={draft} maxLength={50000} onChange={e=>setDraft(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();void submit()}}} disabled={sendState.isLoading}/>
          {busy&&live&&activeJob(live)?<button className="button secondary" disabled={actionState.isLoading} onClick={()=>void control(live.id,'cancel')}>■ Stop</button>:<button className="button primary" disabled={busy||!draft.trim()} onClick={()=>void submit()}>{sendState.isLoading?'Sending…':'Send'}</button>}</div>
          <div className={styles.composerMeta}><span>Enter to send · Shift+Enter for a new line · <Link to="/jobs?tab=uploads">Staged uploads</Link></span><span>{assistant==="local"?"Local data only · $0 model cost":"Messages sent to selected LLM provider"}</span></div>
        </div>
      </div>
    </div>
  </section>
}
