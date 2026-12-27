import {useMemo,useState} from 'react'
import {useVersionsQuery} from './workspaceApi'
import type {RecordInput,WorkspaceRecord} from './contracts'
import {toInput} from './contracts'
import {formatDate,lineDiff} from './utils'
import styles from './Workspace.module.scss'
import {Icon} from '../../components/Icon'

export function HistoryPanel({record,onClose,onRestore,disabled}:{record:WorkspaceRecord;onClose:()=>void;onRestore:(version:number,value:RecordInput)=>void;disabled:boolean}){
  const {data,isLoading,error,refetch}=useVersionsQuery(record.id)
  const [from,setFrom]=useState<number|null>(null),[to,setTo]=useState<number|null>(null)
  const versions=data??[]
  const first=versions.find(v=>v.version===from)??versions[1]??versions[0]
  const second=versions.find(v=>v.version===to)??versions[0]
  const diff=useMemo(()=>lineDiff(first?.record.body??'',second?.record.body??''),[first,second])
  const renderLines=(lines:typeof diff.left)=> {
    // Group adjacent markup so long text does not create thousands of DOM nodes.
    const groups:{kind:string;text:string[]}[]=[]
    for(const line of lines){const prev=groups.at(-1);if(prev?.kind===line.kind)prev.text.push(line.text);else groups.push({kind:line.kind,text:[line.text]})}
    return groups.map((group,i)=><span key={i} className={group.kind==='added'?styles.added:group.kind==='removed'?styles.removed:undefined}>{group.text.join('\n')+'\n'}</span>)
  }
  return <section className={styles.history}>
    <div className={styles.editorTop}><div><h3>Note history</h3><p>{record.title}</p></div><button className="button secondary small" onClick={onClose}>Back to note</button></div>
    {isLoading&&<div className={styles.placeholder}>Loading versions…</div>}
    {error&&<div className={styles.placeholder} role="alert">Could not load history. <button className="button secondary" onClick={()=>void refetch()}>Retry</button></div>}
    {first&&second&&<><div className={styles.versionList} aria-label="Note versions">{versions.map(v=><button key={v.version} type="button" className={first.version===v.version?styles.selectedVersion:undefined} onClick={()=>setFrom(v.version)}><strong>v{v.version}</strong><span>{formatDate(v.created_at)} · {v.action}</span>{v.version===record.version&&<span className={styles.green}>Current</span>}</button>)}</div>
      <div className={styles.compareToolbar}>
        <label>Earlier version<select value={first.version} onChange={e=>setFrom(Number(e.target.value))}>{versions.map(v=><option value={v.version} key={v.version}>v{v.version}</option>)}</select></label>
        <label>Compare with<select value={second.version} onChange={e=>setTo(Number(e.target.value))}>{versions.map(v=><option value={v.version} key={v.version}>v{v.version}</option>)}</select></label>
        <button className="button secondary" disabled={disabled} onClick={()=>onRestore(first.version,toInput(first.record))}><Icon name="history"/> Restore v{first.version}</button>
      </div>
      <p className={styles.diffCount}><span className={styles.green}>+{diff.added} added</span> <span className={styles.red}>−{diff.removed} removed</span></p>
      <div className={styles.compareGrid}><article><h4>v{first.version} · {first.record.title}</h4><p>Project: {first.record.project||'None'} · {first.record.pinned?'Pinned':'Unpinned'}</p><pre>{renderLines(diff.left)}</pre></article><article><h4>v{second.version} · {second.record.title}</h4><p>Project: {second.record.project||'None'} · {second.record.pinned?'Pinned':'Unpinned'}</p><pre>{renderLines(diff.right)}</pre></article></div>
      <p className={styles.helper}><Icon name="info" size={15}/> Restoring creates a new version. Nothing is removed from history.</p>
    </>}
  </section>
}
