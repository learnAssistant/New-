import { useEffect,useRef,useState } from 'react'
import { Icon } from '../../components/Icon'
import { useUploadsQuery,useLazyUploadQuery,useCreateUploadMutation,useUploadChunkMutation,useUploadActionMutation,type Upload,type UploadAction } from '../jobs/jobsApi'
import { messageOf,useWriteKeys } from '../jobs/utils'
import { base64,CHUNK_BYTES,fileDigest,formatBytes,MAX_UPLOAD,sha256 } from './uploadUtils'
import styles from '../jobs/M4.module.scss'

const labels:Record<Upload['state'],string>={uploading:'Uploading',paused:'Paused',validating:'Validating',validation_failed:'Validation failed · retry in Queue',ready:'Ready',rejected:'Blocked',cancelled:'Removed'}
export function UploadsPanel(){
  const [offset,setOffset]=useState(0),query=useUploadsQuery(offset,{pollingInterval:1800})
  const [load]=useLazyUploadQuery(),[create]=useCreateUploadMutation(),[send]=useUploadChunkMutation(),[action]=useUploadActionMutation()
  const [error,setError]=useState(''),[transfer,setTransfer]=useState<{id:number|null;name:string;received:number;size:number}|null>(null)
  const input=useRef<HTMLInputElement>(null),resume=useRef<Upload|null>(null),stop=useRef<UploadAction|null>(null),busy=useRef(false),mounted=useRef(true),keys=useWriteKeys()
  useEffect(()=>{mounted.current=true;return ()=>{mounted.current=false;stop.current='pause'}},[])
  function pick(target:Upload|null=null){resume.current=target;input.current?.click()}
  async function command(id:number,kind:UploadAction){
    const signature=id+':'+kind
    await action({id,action:kind,key:keys.key(signature)}).unwrap();keys.done(signature)
  }
  async function transferFile(file:File,target:Upload|null){
    if(busy.current)return
    if(file.size===0||file.size>MAX_UPLOAD){setError('Choose a non-empty file of up to 250 MiB.');return}
    setError('');busy.current=true;stop.current=null
    let id=target?.id??null
    setTransfer({id,name:file.name,received:target?.received??0,size:file.size})
    try{
      const digest=await fileDigest(file,()=>!!stop.current||!mounted.current)
      if(digest===null){
        if(target&&stop.current)await command(target.id,stop.current==='cancel'?'cancel':'pause')
        return
      }
      if(target){
        if(target.name!==file.name||target.size!==file.size||target.sha256!==digest)throw new Error('Select the original file with the same name, size and checksum.')
        const current=await load(target.id,false).unwrap()
        if(!['paused','uploading'].includes(current.state))throw new Error('This upload is no longer resumable.')
        if(current.state==='paused')await command(target.id,'resume')
      }else{
        const body={name:file.name,size:file.size,sha256:digest},signature=JSON.stringify(body)
        const created=await create({...body,key:keys.key(signature)}).unwrap();keys.done(signature);id=created.id
      }
      if(id===null)throw new Error('Upload was not created.')
      const row=await load(id,false).unwrap()
      let received=row.received
      while(received<file.size&&!stop.current&&mounted.current){
        const bytes=await file.slice(received,received+Math.min(query.data?.chunk_bytes??CHUNK_BYTES,CHUNK_BYTES)).arrayBuffer()
        const hash=await sha256(bytes),signature=id+':'+received+':'+hash
        const result=await send({id,offset:received,data:base64(bytes),sha256:hash,key:keys.key(signature)}).unwrap()
        keys.done(signature)
        if(result.received<=received||result.received>file.size)throw new Error('Invalid saved upload offset. Re-select the original file to resume.')
        received=result.received
        if(mounted.current)setTransfer({id,name:file.name,received,size:file.size})
      }
      if(stop.current==='cancel')await command(id,'cancel')
      else if(stop.current==='pause'||!mounted.current)await command(id,'pause')
      else await command(id,'finish')
    }catch(e){
      if(mounted.current)setError(messageOf(e)+' You can resume an incomplete upload by reselecting the original file.')
      // Persisted offsets are authoritative. Do not discard data after an uncertain response.
    }finally{
      busy.current=false
      if(mounted.current){setTransfer(null);void query.refetch()}
    }
  }
  async function change(u:Upload,kind:UploadAction){
    setError('')
    if(transfer?.id===u.id&&busy.current){stop.current=kind;return}
    try{await command(u.id,kind)}catch(e){setError(messageOf(e))}
  }
  return <section className={styles.card}>
    <div className={styles.cardHead}><div><h3>Uploads & imports</h3><p>Resume a local upload at its verified byte offset. Indexing comes in M6.</p></div><button className="button primary" disabled={!!transfer} onClick={()=>pick()}>↑ Add file</button></div>
    <input ref={input} type="file" hidden aria-label="Choose document" accept=".txt,.md,.csv,.json,.log,.pdf,.docx,.xlsx,.pptx,.zip" onChange={e=>{const f=e.target.files?.[0],target=resume.current;e.target.value='';resume.current=null;if(f)void transferFile(f,target)}}/>
    <div className={styles.drop} onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();const f=e.dataTransfer.files[0];if(f&&!busy.current)void transferFile(f,null)}}>
      <Icon name="document" size={30}/><strong>Drop a file here</strong><p>Text, PDF, Office documents or ZIP · up to 250 MiB per file</p><button className="button secondary" disabled={!!transfer} onClick={()=>pick()}>Browse files</button>
    </div>
    {transfer&&<div className={styles.uploadRow}><span className={styles.itemIcon}><Icon name="document"/></span><div className={styles.itemDetails}><strong>{transfer.name}</strong><small>{transfer.id===null?'Preparing checksum…':formatBytes(transfer.received)+' of '+formatBytes(transfer.size)}</small><div className={styles.progress}><progress max={transfer.size} value={transfer.received} aria-label="Current upload progress"/>{Math.floor(transfer.received*100/transfer.size)}%</div></div><button className="button secondary small" onClick={()=>{stop.current='pause'}}>Pause</button><button className="button ghost small" onClick={()=>{stop.current='cancel'}}>Cancel</button></div>}
    {error&&<div className={styles.error+' '+styles.inside} role="alert">{error}</div>}
    {query.isError?<div className={styles.empty}>Could not load uploads. <button className="button secondary" onClick={()=>void query.refetch()}>Retry</button></div>:query.isLoading?<div className={styles.empty}>Loading uploads…</div>:!query.data?.items.length&&!transfer?<div className={styles.empty}>No uploads yet.</div>:
      query.data?.items.filter(u=>u.id!==transfer?.id).map(u=><article className={styles.uploadRow} key={u.id}><span className={styles.itemIcon}><Icon name="document" size={21}/></span><div className={styles.itemDetails}><strong>{u.name}</strong><small>{formatBytes(u.received)} / {formatBytes(u.size)}{u.reason?' · '+u.reason:''}</small><div className={styles.progress}><progress max={u.size} value={u.received} aria-label={u.name+' upload progress'}/>{Math.floor(u.received*100/u.size)}%</div></div><span className={styles.pill} data-state={u.state}>{labels[u.state]}</span>
      {['paused','uploading'].includes(u.state)&&<button className="button secondary small" disabled={!!transfer} onClick={()=>pick(u)}>Resume</button>}
      {u.state==='uploading'&&<button className="button ghost small" onClick={()=>void change(u,'pause')}>Pause</button>}
      {u.state!=='cancelled'&&u.state!=='rejected'&&<button className="button ghost small" onClick={()=>void change(u,'cancel')}>{u.state==='ready'?'Remove':'Cancel'}</button>}</article>)}
    {(query.data?.total??0)>40&&<div className={styles.footer}><button className="button secondary small" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-40))}>Previous</button><span>{offset+1}–{Math.min(offset+40,query.data?.total??0)}</span><button className="button secondary small" disabled={offset+40>=(query.data?.total??0)} onClick={()=>setOffset(offset+40)}>Next</button></div>}
  </section>
}
