import {useEffect,useRef,useState} from 'react'
import type {ApiError} from '../../api/contracts'
import type {Kind,Operation,RecordInput,WorkspaceRecord} from './contracts'
import {emptyInput,inputSchema,recordSchema,toInput} from './contracts'
import {journalKey,readJournal,writeJournal} from './drafts'
import {combineInput,equalInput} from './utils'
import {useMutateRecordMutation} from './workspaceApi'

type Conflict={current:WorkspaceRecord;mine:RecordInput;operation:Operation}
const retryable=['OFFLINE','TIMEOUT','SERVER_ERROR']
const pause=(ms:number)=>new Promise(resolve=>setTimeout(resolve,ms))
function newKey(){return crypto.randomUUID()}

export function useRecordEditor(kind:Kind,record:WorkspaceRecord|null,offline:boolean,onCreated:(record:WorkspaceRecord)=>void) {
  const key=journalKey(kind,record?.id??'new')
  const [initial]=useState(()=>readJournal(key))
  const [base,setBase]=useState<WorkspaceRecord|null>(initial?.base??record)
  const [draft,setDraft]=useState<RecordInput>(initial?.draft??(record?toInput(record):{...emptyInput}))
  const [pending,setPending]=useState<Operation|null>(initial?.pending??null)
  const [status,setStatus]=useState(initial?.pending?'Not saved · retry safely':'')
  const [error,setError]=useState(initial?.pending?'The previous save was not confirmed. Retry with the same save key.':'')
  const [busy,setBusy]=useState(false)
  const [conflict,setConflict]=useState<Conflict|null>(null)
  const [review,setReview]=useState(false)
  const [fields,setFields]=useState<Record<string,string>>({})
  const [mutate]=useMutateRecordMutation()
  const active=useRef(true),running=useRef(false),draftRef=useRef(draft)
  draftRef.current=draft
  useEffect(()=>{active.current=true;return()=>{active.current=false}},[])
  const dirty=!equalInput(draft,base?toInput(base):emptyInput)
  const stale=Boolean(record&&base&&record.version>base.version)
  // A completed server refetch may update an untouched editor, but never overwrite local edits.
  useEffect(()=>{
    if(record&&base&&record.version>base.version&&!dirty&&!pending&&!conflict&&!busy){
      setBase(record);setDraft(toInput(record));setStatus('Updated from backend')
    }
  },[record,base,dirty,pending,conflict,busy])
  useEffect(()=>{
    if(dirty||pending)writeJournal(key,{base,draft,pending})
    else writeJournal(key,null)
  },[key,base,draft,dirty,pending])

  function change<K extends keyof RecordInput>(field:K,value:RecordInput[K]){
    setDraft(old=>({...old,[field]:value}));setFields(old=>({...old,[field]:''}))
    if(!pending&&!conflict)setError('')
    setStatus('Unsaved changes')
  }

  function validate(value:RecordInput):RecordInput|null {
    const parsed=inputSchema.safeParse(value)
    const errors:Record<string,string>={}
    if(!parsed.success)for(const issue of parsed.error.issues)errors[String(issue.path[0])]=issue.message
    if(kind==='tasks'&&value.body.length>2000)errors.body='Task notes are limited to 2,000 characters.'
    setFields(errors)
    if(Object.keys(errors).length||!parsed.success)return null
    return parsed.data
  }

  async function run(operation:Operation,mine=draftRef.current){
    if(running.current)return
    running.current=true;setBusy(true);setError('');setPending(operation);setStatus('Saving…')
    writeJournal(key,{base,draft:draftRef.current,pending:operation})
    let result:WorkspaceRecord|undefined
    let failure:ApiError|undefined
    for(let attempt=1;attempt<=3;attempt++){
      if(attempt>1){if(active.current)setStatus('Retrying '+attempt+' of 3 · same save key');await pause(attempt*350)}
      try {result=await mutate(operation).unwrap();break}
      catch(cause){failure=cause as ApiError;if(!retryable.includes(failure?.code??''))break}
    }
    running.current=false
    if(result){
      const latest=draftRef.current
      const preserved=(operation.action==='update'||operation.action==='create')&&!equalInput(latest,mine)
      const nextDraft=preserved?latest:toInput(result)
      const nextKey=journalKey(kind,result.id)
      writeJournal(key,null)
      if(preserved)writeJournal(nextKey,{base:result,draft:nextDraft,pending:null})
      if(!active.current)return
      setBase(result);setDraft(nextDraft);setPending(null);setConflict(null);setReview(false)
      setStatus(preserved?'Unsaved changes':'Saved just now · v'+result.version)
      setBusy(false)
      if(operation.action==='create')onCreated(result)
      return
    }
    if(!active.current)return
    setBusy(false)
    if(failure?.code==='VERSION_CONFLICT'){
      const parsed=recordSchema.safeParse((failure.details as {current?:unknown}|undefined)?.current)
      if(parsed.success){setConflict({current:parsed.data,mine,operation});setPending(null);setStatus('Changed elsewhere');return}
    }
    // Retry only ambiguous/network failures with the same operation. Validation means no write occurred.
    if(!retryable.includes(failure?.code??''))setPending(null)
    setStatus('Not saved')
    setError(failure?.message??'The save could not be confirmed. Your draft is kept here.')
  }

  function makeSave(value:RecordInput,expected=base):Operation {
    return expected ? {kind,action:'update',id:expected.id,key:newKey(),data:{...value,expected_version:expected.version}}
      : {kind,action:'create',key:newKey(),data:value}
  }
  function save(){
    if(busy||offline||conflict)return
    if(pending){void run(pending,pending.action==='update'||pending.action==='create'?pending.data:draft);return}
    const value=validate(draft)
    if(value&&dirty){setReview(false);draftRef.current=value;setDraft(value);void run(makeSave(value),value)}
  }
  // Existing notes autosave after a quiet interval. New records are saved explicitly.
  useEffect(()=>{
    if(kind!=='notes'||!base||base.state!=='active'||!dirty||busy||offline||pending||conflict||error||review)return
    const timer=setTimeout(()=>{
      if(!draft.title.trim())return
      save()
    },900)
    return ()=>clearTimeout(timer)
    // save derives from the exact draft/base in this render; changes restart the debounce.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[kind,base,draft,dirty,busy,offline,pending,conflict,error,review])

  function discard(){
    if(busy||pending)return
    setDraft(base?toInput(base):{...emptyInput});setError('');setFields({});setConflict(null);setReview(false);setStatus('Changes discarded')
    writeJournal(key,null)
  }
  function takeTheirs(){
    if(!conflict)return
    setBase(conflict.current);setDraft(toInput(conflict.current));setConflict(null);setPending(null);setError('');setFields({});setReview(false);setStatus('Using saved version')
  }
  function keepMine(){
    if(!conflict)return
    const {current,mine,operation}=conflict
    if(current.state!=='active'&&operation.action!=='state'){setError('This record is archived or trashed. Restore it first.');return}
    setBase(current);setDraft(mine);setConflict(null);setError('')
    const next:Operation=operation.action==='state'?{...operation,key:newKey(),data:{...operation.data,expected_version:current.version}}:operation.action==='restoreVersion'?{...operation,key:newKey(),data:{expected_version:current.version}}:makeSave(mine,current)
    void run(next,mine)
  }
  function combine(){
    if(!conflict||conflict.current.state!=='active')return
    setBase(conflict.current);setDraft(combineInput(conflict.mine,conflict.current));setConflict(null);setPending(null);setError('');setReview(true);setStatus('Review combined result, then Save')
  }
  function stateAction(action:'archive'|'trash'|'restore'){
    if(!base||dirty||busy||pending||offline)return
    void run({kind,action:'state',id:base.id,key:newKey(),data:{expected_version:base.version,action}})
  }
  function restoreVersion(version:number,desired:RecordInput){
    if(!base||kind!=='notes'||dirty||busy||pending||offline)return
    void run({kind:'notes',action:'restoreVersion',id:base.id,version,key:newKey(),data:{expected_version:base.version}},desired)
  }
  return {base,draft,pending,status,error,busy,conflict,dirty,stale,fields,review,change,save,discard,takeTheirs,keepMine,combine,stateAction,restoreVersion}
}
