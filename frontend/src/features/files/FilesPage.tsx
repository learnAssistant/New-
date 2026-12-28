import {useState} from 'react'
import {skipToken} from '@reduxjs/toolkit/query'
import {Icon} from '../../components/Icon'
import {useAppSelector} from '../../app/store'
import type {ApiError} from '../../api/contracts'
import {useFoldersQuery,useFolderEntriesQuery,usePreviewQuery,useGrantFolderMutation,useRevokeFolderMutation,type Grant,type Entry} from './filesApi'
import styles from './Files.module.scss'
export function FilesPage(){
 const offline=Boolean(useAppSelector(s=>s.connection.issue))
 const [selected,setSelected]=useState<number|null>(null),[path,setPath]=useState(''),[offset,setOffset]=useState(0),[preview,setPreview]=useState<string|null>(null)
 const [add,setAdd]=useState(false),[label,setLabel]=useState(''),[folder,setFolder]=useState(''),[error,setError]=useState('')
 const [pending,setPending]=useState<{label:string;path:string;key:string}|null>(null),[revoking,setRevoking]=useState<{id:number;version:number;key:string}|null>(null)
 const grants=useFoldersQuery(undefined,{pollingInterval:5000})
 const current=grants.currentData?.items.find(g=>g.id===selected)
 const listing=useFolderEntriesQuery(current?{id:current.id,path,offset}:skipToken)
 const file=usePreviewQuery(current&&preview?{id:current.id,path:preview}:skipToken)
 const [grant,{isLoading:granting}]=useGrantFolderMutation(),[revoke,{isLoading:removing}]=useRevokeFolderMutation()
 const select=(id:number)=>{setSelected(id);setPath('');setOffset(0);setPreview(null);setError('')}
 async function give(){setError('');const operation=pending??{label:label.trim(),path:folder.trim(),key:crypto.randomUUID()};setPending(operation);try{const result=await grant(operation).unwrap();select(result.id);setAdd(false);setPending(null);setLabel('');setFolder('')}catch(e){const failure=e as ApiError;setError(failure.message);if(!['TIMEOUT','OFFLINE','SERVER_ERROR','RATE_LIMITED'].includes(failure.code))setPending(null)}}
 async function remove(g:Grant){if(!revoking&&!window.confirm('Revoke access to '+g.label+'? This does not delete any files.'))return;setError('');const operation=revoking??{id:g.id,version:g.version,key:crypto.randomUUID()};setRevoking(operation);try{await revoke(operation).unwrap();setRevoking(null);if(selected===g.id){setSelected(null);setPreview(null);setPath('')}}catch(e){const failure=e as ApiError;setError(failure.message);if(!['TIMEOUT','OFFLINE','SERVER_ERROR','RATE_LIMITED'].includes(failure.code))setRevoking(null)}}
 function open(entry:Entry){const next=path?path+'/'+entry.name:entry.name;if(entry.kind==='folder'){setPath(next);setOffset(0);setPreview(null)}else setPreview(next)}
 const segments=path.split('/').filter(Boolean)
 return <div className={styles.page}>
  <header className={styles.heading}><div><h2>Files</h2><p>Browse only the local folders you explicitly allow.</p></div><button className="button primary" onClick={()=>setAdd(true)}>+ Allow folder</button></header>
  <div className={styles.security}><Icon name="shield" size={22}/><div><strong>Local workspace boundary</strong><p>Files outside these folders, links, and unsafe paths are blocked. Revoking a folder removes permission, not files.</p></div></div>
  {offline&&<div className={styles.warning}>Backend offline. No new file access or permission changes can be made.</div>}
  {error&&<div className={styles.error} role="alert">{error}</div>}
  {add&&<form className={styles.add} onSubmit={e=>{e.preventDefault();void give()}}><h3>Allow a local folder</h3><p>Enter the absolute folder path on the computer running the Python backend. This grants read access to files inside it.</p><div className={styles.formFields}><label>Display name<input required value={label} disabled={!!pending||granting} onChange={e=>setLabel(e.target.value)} placeholder="Work documents"/></label><label>Absolute path<input required value={folder} disabled={!!pending||granting} onChange={e=>setFolder(e.target.value)} placeholder="C:\\Users\\you\\Documents\\Workspace"/></label></div><div className={styles.actions}><button type="button" className="button secondary" disabled={granting||!!pending} onClick={()=>setAdd(false)}>Cancel</button><button className="button primary" disabled={offline||granting}>{granting?'Allowing…':pending?'Retry safely':'Allow read access'}</button></div></form>}
  <div className={styles.layout}><section className={styles.card}>
    <div className={styles.cardHead}><h3>Allowed folders</h3><span>{grants.currentData?.items.length??0}</span></div>
    {grants.isLoading&&<p className={styles.empty}>Loading folders…</p>}
    {grants.isError&&<p className={styles.error}>Cannot load folders. <button className="button secondary small" onClick={()=>void grants.refetch()}>Retry</button></p>}
    {grants.currentData?.items.length===0&&<div className={styles.empty}><Icon name="folder" size={32}/><h4>No allowed folders</h4><p>Add a folder to begin browsing.</p></div>}
    {grants.currentData?.items.map(g=><div className={styles.grant} data-current={g.id===selected} key={g.id}><button className={styles.grantSelect} onClick={()=>select(g.id)}><Icon name="folder" size={22}/><span><strong>{g.label}</strong><small>{g.path}</small></span></button><button aria-label={'Revoke '+g.label} className="button ghost small" disabled={offline||removing||!!revoking&&revoking.id!==g.id} onClick={()=>void remove(g)}>{revoking?.id===g.id?'Retry':'Revoke'}</button></div>)}
  </section>
  <section className={styles.card}><div className={styles.cardHead}><h3>File browser</h3>{current&&<button className="button secondary small" onClick={()=>{void listing.refetch()}} disabled={listing.isFetching}><Icon name="refresh" size={14}/> Refresh</button>}</div>
   {!current?<div className={styles.empty}><Icon name="shield" size={32}/><h4>Select an allowed folder</h4><p>Nothing outside your approved workspace is shown.</p></div>:<>
   <nav className={styles.breadcrumb} aria-label="Folder path"><button onClick={()=>{setPath('');setOffset(0);setPreview(null)}}>{current.label}</button>{segments.map((segment,index)=><span key={index}> / <button onClick={()=>{setPath(segments.slice(0,index+1).join('/'));setOffset(0);setPreview(null)}}>{segment}</button></span>)}</nav>
   {listing.isFetching&&!listing.currentData&&<p className={styles.empty}>Loading files…</p>}
   {listing.isError&&<div role="alert" className={styles.error}>{(listing.error as ApiError).message}<button className="button secondary small" onClick={()=>void listing.refetch()}>Retry</button></div>}
   {listing.currentData?.items.length===0&&<p className={styles.empty}>No accessible files in this folder.</p>}
   {listing.currentData&&<><div className={styles.tableHead}><span>Name</span><span>Type</span><span>Size</span></div>{listing.currentData.items.map(entry=><button className={styles.row} key={entry.name} onClick={()=>open(entry)}><span><Icon name={entry.kind==='folder'?'folder':'document'}/><strong>{entry.name}</strong></span><span>{entry.kind==='folder'?'Folder':'File'}</span><span>{entry.size===null?'—':entry.size<1024?entry.size+' B':(entry.size/1024).toFixed(1)+' KB'}</span></button>)}<div className={styles.pages}><span>{listing.currentData.total} entries</span><button className="button secondary small" disabled={offset===0} onClick={()=>setOffset(o=>Math.max(0,o-100))}>Previous</button><button className="button secondary small" disabled={offset+100>=listing.currentData.total} onClick={()=>setOffset(o=>o+100)}>Next</button></div></>}
   </>}
  </section></div>
  {current&&preview&&<section className={styles.card}><div className={styles.cardHead}><h3>Read-only preview · {preview}</h3><button className="button secondary small" onClick={()=>setPreview(null)}>Close</button></div>{file.isFetching&&<p className={styles.empty}>Opening file…</p>}{file.isError&&<div className={styles.error} role="alert">{(file.error as ApiError).message}</div>}{file.currentData&&<pre className={styles.preview}>{file.currentData.content}</pre>}</section>}
 </div>
}
