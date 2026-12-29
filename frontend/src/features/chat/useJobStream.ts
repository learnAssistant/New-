import { useEffect, useState } from 'react'
import { getCredentials } from '../../api/credentials'
import { jobSchema, type Job } from '../jobs/jobsApi'
import { activeJob } from '../jobs/utils'

type Snapshot={id:number;job?:Job;state:'connecting'|'connected'|'lost'|'finished'}
export function useJobStream(id:number|null,enabled:boolean){
  const [snapshot,setSnapshot]=useState<Snapshot|null>(null)
  useEffect(()=>{
    if(id===null||!enabled)return
    const credentials=getCredentials()
    if(!credentials)return
    let closed=false,socket:WebSocket|null=null,timer:ReturnType<typeof setTimeout>|undefined
    let attempts=0,terminal=false
    const connect=()=>{
      const url=new URL('/api/v1/stream',credentials.origin)
      url.protocol='ws:'
      try{
        socket=new WebSocket(url)
        socket.onopen=()=>{
          if(closed||!socket)return
          socket.send(JSON.stringify({token:credentials.token,job_id:id}))
        }
        socket.onmessage=event=>{
          try{
            const parsed=jobSchema.safeParse(JSON.parse(String(event.data)))
            if(!parsed.success||parsed.data.id!==id){socket?.close();return}
            const job=parsed.data
            attempts=0;terminal=!activeJob(job)
            if(!closed)setSnapshot({id,job,state:terminal?'finished':'connected'})
          }catch{socket?.close()}
        }
        socket.onerror=()=>socket?.close()
        socket.onclose=()=>{
          if(closed||terminal)return
          setSnapshot(previous=>({id,job:previous?.id===id?previous.job:undefined,state:'lost'}))
          timer=setTimeout(connect,Math.min(5000,500*2**Math.min(attempts++,4)))
        }
      }catch{
        if(!closed)setSnapshot(previous=>({id,job:previous?.id===id?previous.job:undefined,state:'lost'}))
        timer=setTimeout(connect,3000)
      }
    }
    connect()
    return ()=>{closed=true;clearTimeout(timer);socket?.close()}
  },[id,enabled])
  return snapshot?.id===id?snapshot:null
}
