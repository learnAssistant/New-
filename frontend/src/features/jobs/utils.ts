import { useRef } from 'react'
import type { Job } from './jobsApi'

export const activeJob=(job:Job|undefined)=>!!job&&['queued','running','retry_wait'].includes(job.state)
export const stateLabel=(state:Job['state'])=>({
  queued:'Waiting',running:'Running',retry_wait:'Retry scheduled',succeeded:'Finished',cancelled:'Stopped',dead:'Dead list'
})[state]
export function dateLabel(epoch:number|null){return epoch===null?'—':new Date(epoch*1000).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}
export const messageOf=(error:unknown)=>typeof error==='object'&&error!==null&&'message' in error?String(error.message):'Something went wrong. Try again.'
// Reuse a mutation key when the outcome is uncertain; never replay a separate accepted action.
export function useWriteKeys(){
  const keys=useRef(new Map<string,string>())
  return {
    key(signature:string){const prior=keys.current.get(signature);if(prior)return prior
      const key=crypto.randomUUID();keys.current.set(signature,key);return key},
    done(signature:string){keys.current.delete(signature)}
  }
}
