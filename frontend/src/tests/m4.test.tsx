import { afterEach,beforeEach,expect,it,vi } from 'vitest'
import { act,fireEvent,render,screen,waitFor } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { api } from '../api/baseApi'
import { clearCredentials,setCredentials } from '../api/credentials'
import { makeStore } from '../app/store'
import { JobsPage } from '../features/jobs/JobsPage'
import { ChatPage } from '../features/chat/ChatPage'
import { UploadsPanel } from '../features/uploads/UploadsPanel'
import { m4Api,type Job,type Upload } from '../features/jobs/jobsApi'
import { base64,formatBytes } from '../features/uploads/uploadUtils'

const stores:ReturnType<typeof makeStore>[]=[]
function store(){const s=makeStore();stores.push(s);return s}
function json(body:unknown,status=200){return new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}})}
function wrap(component:React.ReactNode,entry='/'){return render(<Provider store={store()}><MemoryRouter initialEntries={[entry]}>{component}</MemoryRouter></Provider>)}
const fixture:Job={id:1,kind:'briefing',title:'Import summary',priority:'high',state:'running',progress:62,attempts:1,max_attempts:5,available_at:100,created_at:100,updated_at:100,output:'Partial result',error:null,retryable:true,conversation_id:null,user_message_id:null,assistant_message_id:null,schedule_id:null,upload_id:null}
function jobList(items:Job[]=[],paused=false){return {items,total:items.length,counts:{running:items.filter(j=>j.state==='running').length,queued:2},finished_today:3,paused,max_parallel:2}}
beforeEach(()=>setCredentials('http://127.0.0.1:8000','test-m4-token'))
afterEach(()=>{stores.splice(0).forEach(s=>s.dispatch(api.util.resetApiState()));vi.unstubAllGlobals();clearCredentials()})

it('renders queue counts, progress, filters and real pause mutation',async()=>{
 let paused=false
 const mock=vi.fn(async(url:URL,options:RequestInit)=>{
   if(url.pathname.endsWith('/pause')){
     expect(options.headers).toMatchObject({Authorization:'Bearer test-m4-token'})
     expect(JSON.parse(String(options.body))).toEqual({paused:true});paused=true;return json({paused})
   }
   return json(jobList([fixture],paused))
 })
 vi.stubGlobal('fetch',mock)
 wrap(<JobsPage/>)
 expect(await screen.findByText('Import summary')).toBeInTheDocument()
 expect(screen.getByRole('progressbar',{name:'Import summary progress'})).toHaveValue(62)
 expect(screen.getByText('2 parallel jobs allowed')).toBeInTheDocument()
 fireEvent.click(screen.getByRole('button',{name:/Pause new jobs/}))
 expect(await screen.findByText('Queue paused. Running work can finish; new jobs wait.')).toBeInTheDocument()
 fireEvent.click(screen.getByRole('button',{name:'Dead list'}))
 await waitFor(()=>expect(mock.mock.calls.some(([url])=>url.searchParams.get('state')==='dead')).toBe(true))
})

it('creates a priority job through the authenticated endpoint',async()=>{
 const mock=vi.fn(async(url:URL,options:RequestInit)=>{
   if(options.method==='POST'){
     expect(url.pathname).toBe('/api/v1/jobs')
     expect(options.headers).toMatchObject({Authorization:'Bearer test-m4-token','Idempotency-Key':expect.any(String)})
     expect(JSON.parse(String(options.body))).toEqual({title:'Morning check',priority:'high',max_attempts:5})
     return json({id:10},201)
   }
   return json(jobList())
 })
 vi.stubGlobal('fetch',mock)
 wrap(<JobsPage/>)
 fireEvent.click(screen.getByRole('button',{name:'+ New job'}))
 fireEvent.change(screen.getByLabelText('Briefing job name'),{target:{value:'Morning check'}})
 fireEvent.change(screen.getByLabelText('Priority'),{target:{value:'high'}})
 fireEvent.click(screen.getByRole('button',{name:'Queue briefing'}))
 await waitFor(()=>expect(screen.queryByRole('button',{name:'Queue briefing'})).not.toBeInTheDocument())
})

it('shows retries and the dead list without pretending the work succeeded',async()=>{
 const failed={...fixture,id:2,state:'dead' as const,progress:20,attempts:5,error:'Local job failed.'}
 vi.stubGlobal('fetch',vi.fn(async()=>json(jobList([failed]))))
 wrap(<JobsPage/>)
 expect(await screen.findByText('Local job failed.')).toBeInTheDocument()
 expect(screen.getByText('5 of 5')).toBeInTheDocument()
 expect(screen.getByRole('button',{name:'Retry'})).toBeInTheDocument()
 expect(screen.queryByRole('button',{name:'Cancel'})).not.toBeInTheDocument()
})

it('saves a timezone-aware schedule from the reminders panel',async()=>{
 const mock=vi.fn(async(url:URL,options:RequestInit)=>{
   if(url.pathname.endsWith('/settings'))return json({settings:[]})
   if(url.pathname.endsWith('/schedules')){
     if(options.method==='POST'){
       const body=JSON.parse(String(options.body))
       expect(body).toMatchObject({title:'Check backup',kind:'reminder',repeat:'weekly',missed:'merge',timezone:'Asia/Kolkata'})
       expect(body.first_run).toBe('2027-03-05T10:30:00.000Z')
       return json({id:2},201)
     }
     return json({items:[]})
   }
   return json(jobList())
 })
 vi.stubGlobal('fetch',mock)
 wrap(<JobsPage/>,'/jobs?tab=reminders')
 fireEvent.click(await screen.findByRole('button',{name:'+ Reminder'}))
 fireEvent.change(screen.getByLabelText('Title'),{target:{value:'Check backup'}})
 fireEvent.change(screen.getByLabelText('First run'),{target:{value:'2027-03-05T16:00'}})
 fireEvent.change(screen.getByLabelText('Time zone (IANA)'),{target:{value:'Asia/Kolkata'}})
 fireEvent.change(screen.getByLabelText('Repeat'),{target:{value:'weekly'}})
 fireEvent.change(screen.getByLabelText('When a run is missed'),{target:{value:'merge'}})
 fireEvent.click(screen.getByRole('button',{name:'Save schedule'}))
 await waitFor(()=>expect(screen.queryByRole('button',{name:'Save schedule'})).not.toBeInTheDocument())
})

class TestSocket {
 static sockets:TestSocket[]=[]
 url:string
 sent:string[]=[]
 onopen:(()=>void)|null=null
 onmessage:((event:{data:string})=>void)|null=null
 onclose:(()=>void)|null=null
 onerror:(()=>void)|null=null
 constructor(url:URL){this.url=String(url);TestSocket.sockets.push(this);queueMicrotask(()=>this.onopen?.())}
 send(data:string){this.sent.push(data)}
 close(){this.onclose?.()}
 emit(data:unknown){this.onmessage?.({data:JSON.stringify(data)})}
}

it('authenticates WebSocket via its first frame and replaces cumulative reply without repeated text',async()=>{
 TestSocket.sockets=[]
 vi.stubGlobal('WebSocket',TestSocket)
 const j:Job={...fixture,kind:'chat',title:'Local reply',conversation_id:7,user_message_id:8,output:'',progress:0}
 vi.stubGlobal('fetch',vi.fn(async(url:URL)=>{
   if(url.pathname.endsWith('/conversations'))return json({items:[{id:7,title:'Project Alpha',updated_at:'2026-12-29T00:00:00Z'}],total:1})
   if(url.pathname.endsWith('/conversations/7'))return json({id:7,title:'Project Alpha',messages:[{id:8,role:'user',text:'प्रोजेक्ट Alpha 🚀',created_at:'2026-12-29T00:00:00Z'}],jobs:[j],older_messages:false})
   if(url.pathname.endsWith('/jobs/1'))return json(j)
   return json({},404)
 }))
 wrap(<ChatPage/>)
 fireEvent.click(await screen.findByRole('button',{name:/Project Alpha/}))
 expect(await screen.findByText('प्रोजेक्ट Alpha 🚀')).toBeInTheDocument()
 await waitFor(()=>expect(TestSocket.sockets[0]?.sent.length).toBe(1))
 const socket=TestSocket.sockets[0]
 expect(socket.url).toBe('ws://127.0.0.1:8000/api/v1/stream')
 expect(JSON.parse(socket.sent[0])).toEqual({token:'test-m4-token',job_id:1})
 act(()=>socket.emit({...j,output:'Local',updated_at:101}))
 expect(await screen.findByText('Local',{exact:true})).toBeInTheDocument()
 act(()=>socket.emit({...j,output:'Local response',updated_at:102}))
 expect(await screen.findByText('Local response',{exact:true})).toBeInTheDocument()
 expect(screen.queryByText('LocalLocal response')).not.toBeInTheDocument()
})

it('submits chat as a real mutation and keeps user text as plain text',async()=>{
 vi.stubGlobal('WebSocket',TestSocket)
 const mock=vi.fn(async(url:URL,options:RequestInit)=>{
   if(url.pathname.endsWith('/send')){
     expect(JSON.parse(String(options.body))).toEqual({text:'<script>literal</script>',conversation_id:null})
     return json({id:1,conversation_id:7},201)
   }
   if(url.pathname.endsWith('/conversations'))return json({items:[],total:0})
   if(url.pathname.endsWith('/conversations/7'))return json({id:7,title:'New chat',messages:[{id:8,role:'user',text:'<script>literal</script>',created_at:'2026-12-29T00:00:00Z'}],jobs:[],older_messages:false})
   return json({...fixture,kind:'chat',conversation_id:7,user_message_id:8,state:'succeeded',output:'Local data.'})
 })
 vi.stubGlobal('fetch',mock)
 wrap(<ChatPage/>)
 fireEvent.change(screen.getByRole('textbox',{name:'Message'}),{target:{value:'<script>literal</script>'}})
 fireEvent.click(screen.getByRole('button',{name:'Send'}))
 expect(await screen.findByText('<script>literal</script>',{exact:true})).toBeInTheDocument()
 expect(document.querySelector('script')).toBeNull()
})

it('lists resumable staged uploads and sends a pause request',async()=>{
 const row:Upload={id:9,name:'brief.txt',size:20,received:10,sha256:'a'.repeat(64),state:'uploading',reason:null,created_at:100,updated_at:100}
 const mock=vi.fn(async(url:URL,options:RequestInit)=>{
   if(url.pathname.endsWith('/action')){expect(JSON.parse(String(options.body))).toEqual({action:'pause'});row.state='paused';return json({id:9})}
   return json({items:[row],total:1,chunk_bytes:131072})
 })
 vi.stubGlobal('fetch',mock)
 wrap(<UploadsPanel/>)
 expect(await screen.findByText('brief.txt')).toBeInTheDocument()
 expect(screen.getByRole('progressbar',{name:'brief.txt upload progress'})).toHaveValue(10)
 fireEvent.click(screen.getByRole('button',{name:'Pause'}))
 expect(await screen.findByText('Paused',{exact:true})).toBeInTheDocument()
 expect(screen.getByRole('button',{name:'Resume'})).toBeInTheDocument()
})

it('rejects malformed upload responses and preserves error reason',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>json({error:{code:'UNSAFE_FILE',message:'Unsupported file type.'}},422)))
 const res=await store().dispatch(m4Api.endpoints.createUpload.initiate({name:'setup.exe',size:100,sha256:'a'.repeat(64),key:'fixed'}))
 expect(res).toMatchObject({error:{code:'REQUEST_REJECTED',message:'Unsupported file type.'}})
 const bytes=new Uint8Array([65,66,67]).buffer
 expect(base64(bytes)).toBe('QUJD');expect(formatBytes(1024)).toBe('1.0 KB')
})

it('hashes an original file in bounded slices and detects interruption',async()=>{
 const {fileDigest,CHUNK_BYTES}=await import('../features/uploads/uploadUtils')
 const bytes=new Uint8Array(CHUNK_BYTES+3);bytes.fill(65)
 const slices=vi.fn((start:number,end:number)=>({arrayBuffer:async()=>bytes.slice(start,end).buffer}))
 const file={size:bytes.length,slice:slices} as unknown as File
 const hash=await fileDigest(file,()=>false)
 const {sha256}=await import('../features/uploads/uploadUtils')
 expect(hash).toBe(await sha256(bytes.buffer))
 expect(slices).toHaveBeenCalledTimes(2)
 slices.mockClear()
 expect(await fileDigest(file,()=>true)).toBeNull()
 expect(slices).not.toHaveBeenCalled()
})

it('resumes from the server byte offset after verifying the original file',async()=>{
 const {sha256,CHUNK_BYTES}=await import('../features/uploads/uploadUtils')
 const bytes=new Uint8Array(CHUNK_BYTES+3);bytes.fill(65);bytes.set([66,67,68],CHUNK_BYTES)
 const hash=await sha256(bytes.buffer)
 const row:Upload={id:19,name:'resume.txt',size:bytes.length,received:CHUNK_BYTES,sha256:hash,state:'paused',reason:null,created_at:100,updated_at:100}
 const writes:string[]=[]
 vi.stubGlobal('fetch',vi.fn(async(url:URL,options:RequestInit)=>{
   if(url.pathname.endsWith('/uploads/19'))return json(row)
   if(url.pathname.endsWith('/action')){
     const action=JSON.parse(String(options.body)).action;writes.push(action)
     row.state=action==='resume'?'uploading':'validating';return json({id:row.id})
   }
   if(url.pathname.endsWith('/chunk')){
     const body=JSON.parse(String(options.body))
     expect(body.offset).toBe(CHUNK_BYTES);expect(body.data).toBe('QkNE')
     expect(body.sha256).toBe(await sha256(bytes.slice(CHUNK_BYTES).buffer))
     row.received=bytes.length;writes.push('chunk');return json({id:row.id,received:row.received})
   }
   return json({items:[row],total:1,chunk_bytes:CHUNK_BYTES})
 }))
 wrap(<UploadsPanel/>)
 fireEvent.click(await screen.findByRole('button',{name:'Resume'}))
 const file=new File([bytes],'resume.txt',{type:'text/plain'})
 Object.defineProperty(file,'slice',{value:(start:number,end:number)=>({arrayBuffer:async()=>bytes.slice(start,end).buffer})})
 fireEvent.change(screen.getByLabelText('Choose document'),{target:{files:[file]}})
 await waitFor(()=>expect(writes).toEqual(['resume','chunk','finish']))
 expect(await screen.findByText('Validating',{exact:true})).toBeInTheDocument()
})
