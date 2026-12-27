import {useState} from 'react'
import type {Kind,RecordInput,WorkspaceRecord} from './contracts'
import {useRecordEditor} from './useRecordEditor'
import {formatDate} from './utils'
import {Icon} from '../../components/Icon'
import {HistoryPanel} from './HistoryPanel'
import styles from './Workspace.module.scss'

function Snapshot({title,value,version}:{title:string;value:RecordInput;version:number}){
  return <article><h4>{title} · v{version}</h4><dl><dt>Title</dt><dd>{value.title}</dd><dt>Project</dt><dd>{value.project||'None'}</dd><dt>Status</dt><dd>{value.status} · {value.priority} · {value.due_at?formatDate(value.due_at):'No due date'}{value.pinned?' · Pinned':''}</dd></dl><pre>{value.body||'No text'}</pre></article>
}
export function RecordEditor({kind,record,offline,onClose,onCreated}:{kind:Kind;record:WorkspaceRecord|null;offline:boolean;onClose:()=>void;onCreated:(record:WorkspaceRecord)=>void}){
  const editor=useRecordEditor(kind,record,offline,onCreated)
  const [history,setHistory]=useState(false),[confirm,setConfirm]=useState<'archive'|'trash'|null>(null)
  const {base,draft,dirty,busy,fields,pending,conflict}=editor
  const note=kind==='notes'
  const inactive=base&&base.state!=='active'
  const blocked=offline||busy||Boolean(pending)||dirty
  return <section className={styles.editor} aria-label={note?'Note editor':'Task editor'}>
    <div className={styles.editorTop}><div><h3>{base?(note?'Edit note':'Edit task'):(note?'New note':'New task')}</h3><p>{base?'Version '+base.version+' · '+formatDate(base.updated_at):'Create a record'}</p></div><button className="button ghost small" onClick={onClose} aria-label="Close editor">Close</button></div>
    {editor.stale&&dirty&&<p role="status" className={styles.warning}>Changed elsewhere. Save to compare the versions without losing your draft.</p>}
    {editor.status&&<div role="status" className={styles.saveStatus}><span className={busy?styles.warnDot:dirty||pending?styles.warnDot:styles.okDot}/>{editor.status}</div>}
    {editor.error&&<div role="alert" className={styles.error}>{editor.error}{pending&&<button className="button secondary small" disabled={offline||busy} onClick={editor.save}>Try again</button>}</div>}
    {offline&&<p className={styles.warning}>Backend unavailable. Your unsaved draft stays in this browser tab.</p>}
    {conflict&&<section className={styles.conflict} aria-label="Resolve conflict"><h3>This {note?'note':'task'} changed somewhere else</h3><p>You edited v{base?.version}. Version {conflict.current.version} has already reached the backend. Choose what to keep.</p>
      <div className={styles.compareGrid}><Snapshot title="Yours (not saved)" value={conflict.mine} version={base?.version??1}/><Snapshot title="Elsewhere (saved)" value={conflict.current} version={conflict.current.version}/></div>
      <div className={styles.actions}><button className="button primary" disabled={offline} onClick={editor.keepMine}>Keep mine</button><button className="button secondary" onClick={editor.takeTheirs}>Take theirs</button>{conflict.operation.action!=='state'&&conflict.current.state==='active'&&<button className="button secondary" onClick={editor.combine}>Combine</button>}</div>
      <p className={styles.helper}>Combine keeps both differing texts and opens them for review before saving.</p></section>}
    {history&&base&&note&&!conflict?<HistoryPanel record={base} disabled={blocked||Boolean(inactive)} onClose={()=>setHistory(false)} onRestore={(version,value)=>{editor.restoreVersion(version,value);setHistory(false)}}/>:
    !conflict&&<form onSubmit={e=>{e.preventDefault();editor.save()}} noValidate>
      {inactive&&<div className={styles.warning}>This record is {base.state==='archived'?'archived':'in the trash'}. Restore it to edit. <button type="button" className="button secondary small" disabled={blocked} onClick={()=>editor.stateAction('restore')}>Restore</button></div>}
      {editor.review&&<p role="status" className={styles.warning}>Review the combined title, project, and text. Save when you are satisfied.</p>}
      <fieldset disabled={Boolean(inactive)} className={styles.fieldset}>
        <label htmlFor="record-title">Title <span>*</span></label>
        <input id="record-title" value={draft.title} maxLength={160} placeholder={note?'Give your note a title':'What needs to be done?'} aria-invalid={Boolean(fields.title)} onChange={e=>editor.change('title',e.target.value)}/>
        {fields.title&&<small className={styles.fieldError}>{fields.title}</small>}
        <label htmlFor="record-project">Project</label><input id="record-project" maxLength={80} value={draft.project} placeholder="Optional project" onChange={e=>editor.change('project',e.target.value)}/>
        {fields.project&&<small className={styles.fieldError}>{fields.project}</small>}
        {note?<label className={styles.check}><input type="checkbox" checked={draft.pinned} onChange={e=>editor.change('pinned',e.target.checked)}/> Pin this note</label>:
          <><label htmlFor="record-due">Due date and time</label><input id="record-due" type="datetime-local" value={draft.due_at??''} onChange={e=>editor.change('due_at',e.target.value||null)}/>
          {fields.due_at&&<small className={styles.fieldError}>{fields.due_at}</small>}
          <div className={styles.twoFields}><div><label htmlFor="record-priority">Priority</label><select id="record-priority" value={draft.priority} onChange={e=>editor.change('priority',e.target.value as RecordInput['priority'])}><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></div><div><label htmlFor="record-status">Status</label><select id="record-status" value={draft.status} onChange={e=>editor.change('status',e.target.value as RecordInput['status'])}><option value="open">Open</option><option value="done">Done</option></select></div></div></>}
        <label htmlFor="record-body">{note?'Note':'Notes'}</label><textarea id="record-body" rows={note?12:5} value={draft.body} maxLength={note?50000:2000} placeholder={note?'Write your note…':'Add details…'} onChange={e=>editor.change('body',e.target.value)} aria-invalid={Boolean(fields.body)}/>
        <div className={styles.charCount}>{draft.body.length.toLocaleString()} / {note?'50,000':'2,000'}</div>
        {fields.body&&<small className={styles.fieldError}>{fields.body}</small>}
      </fieldset>
      {!inactive&&<div className={styles.actions}><button className="button secondary" type="button" disabled={busy||Boolean(pending)||!dirty} onClick={editor.discard}>Discard</button><button className="button primary" type="submit" disabled={offline||busy||(!dirty&&!pending)}>{busy?<span className="spinner"/>:<Icon name="check"/>}{pending?'Retry save':'Save'}</button></div>}
    </form>}
    {base&&!conflict&&<div className={styles.editorFooter}>{note&&<button className="button secondary small" onClick={()=>setHistory(!history)}><Icon name="history"/> History (v{base.version})</button>}{base.state==='active'&&<><button className="button ghost small" disabled={blocked} onClick={()=>setConfirm('archive')}>Archive</button><button className={`button ghost small ${styles.red}`} disabled={blocked} onClick={()=>setConfirm('trash')}>Move to trash</button></>}</div>}
    {confirm&&<div className={styles.warning} role="status"><strong>{confirm==='trash'?'Move to trash?':'Archive this record?'}</strong><p>You can restore it later.</p><div className={styles.actions}><button className="button secondary" onClick={()=>setConfirm(null)}>Cancel</button><button className="button primary" disabled={blocked} onClick={()=>{editor.stateAction(confirm);setConfirm(null)}}>{confirm==='trash'?'Move to trash':'Archive'}</button></div></div>}
  </section>
}
