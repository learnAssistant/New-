import { act,render,screen,waitFor,fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {Provider} from 'react-redux'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {makeStore} from '../app/store'
import {setCredentials,clearCredentials} from '../api/credentials'
import {RecordEditor} from '../features/workspace/RecordEditor'
import {WindowedList} from '../features/workspace/WindowedList'
import {lineDiff,windowRange,combineInput,todayLocal} from '../features/workspace/utils'
import {emptyInput,type WorkspaceRecord} from '../features/workspace/contracts'
import {workspaceApi} from '../features/workspace/workspaceApi'
import {api} from '../api/baseApi'

const record:WorkspaceRecord={...emptyInput,id:1,kind:'notes',title:'Budget',body:'Original text',project:'Alpha',state:'active',version:1,created_at:'2026-12-27T09:00:00Z',updated_at:'2026-12-27T09:00:00Z'}
const stores:ReturnType<typeof makeStore>[]=[]
function store(){const value=makeStore();stores.push(value);return value}
function json(data:unknown,status=200){return new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}})}
beforeEach(()=>{sessionStorage.clear();setCredentials('http://127.0.0.1:8000','test-only-token')})
afterEach(()=>{stores.splice(0).forEach(s=>s.dispatch(api.util.resetApiState()));vi.unstubAllGlobals();clearCredentials();sessionStorage.clear()})

it('computes a bounded visible window, not ten thousand DOM rows',()=>{
  const items=Array.from({length:10000},(_,i)=>({id:i}))
  render(<WindowedList items={items} rowHeight={50} height={400} label="records" render={item=><span>Record {item.id}</span>}/>)
  expect(screen.getAllByRole('listitem').length).toBeLessThan(20)
  fireEvent.scroll(screen.getByRole('list'),{target:{scrollTop:25000}})
  expect(screen.getByText('Record 500')).toBeInTheDocument()
  expect(screen.queryByText('Record 0')).not.toBeInTheDocument()
  expect(windowRange(25000,400,50,10000)).toEqual({start:496,end:512})
})
it('compares inserted and removed lines and preserves combined text',()=>{
  const diff=lineDiff('a\nb\nc','a\nx\nc')
  expect(diff.added).toBe(1);expect(diff.removed).toBe(1)
  expect(combineInput({...emptyInput,title:'mine',body:'mine'},record).body).toBe('Original text\n\nmine')
  expect(todayLocal(new Date(2026,11,27))).toBe('2026-12-27')
})
it('uses the one local API boundary for M2 and sends a stable idempotency key',async()=>{
  const mock=vi.fn(async (url:URL,options:RequestInit)=>{
    expect(url.origin).toBe('http://127.0.0.1:8000')
    expect(url.pathname).toBe('/api/workspace/notes')
    expect(options.headers).toMatchObject({'Idempotency-Key':'11111111-1111-1111-1111-111111111111',Authorization:'Bearer test-only-token'})
    return json(record,201)
  });vi.stubGlobal('fetch',mock)
  const s=store()
  await s.dispatch(workspaceApi.endpoints.mutateRecord.initiate({kind:'notes',action:'create',key:'11111111-1111-1111-1111-111111111111',data:{...emptyInput,title:'Budget'}})).unwrap()
  expect(mock).toHaveBeenCalledTimes(1)
})
it('validates an empty title before contacting the backend',async()=>{
  const mock=vi.fn();vi.stubGlobal('fetch',mock)
  render(<Provider store={store()}><RecordEditor kind="tasks" record={null} offline={false} onClose={()=>{}} onCreated={()=>{}}/></Provider>)
  const user=userEvent.setup();await user.type(screen.getByLabelText('Title', {exact:false}),'  ')
  await user.click(screen.getByRole('button',{name:'Save'}))
  expect(screen.getByText('Enter a title.')).toBeInTheDocument()
  expect(mock).not.toHaveBeenCalled()
})
it('keeps a draft across editor remount while offline',async()=>{
  const s=store(), props={kind:'notes' as const,record,offline:true,onClose:()=>{},onCreated:()=>{}}
  const view=render(<Provider store={s}><RecordEditor {...props}/></Provider>)
  fireEvent.change(screen.getByLabelText('Note',{exact:true}),{target:{value:'Unsent draft'}})
  expect(screen.getByRole('button',{name:'Save'})).toBeDisabled()
  view.unmount()
  render(<Provider store={s}><RecordEditor {...props}/></Provider>)
  expect(screen.getByLabelText('Note',{exact:true})).toHaveValue('Unsent draft')
})
it('shows both versions after a conflict and lets the user keep theirs',async()=>{
  const current={...record,body:'Saved elsewhere',version:2}
  vi.stubGlobal('fetch',vi.fn(async()=>json({error:{code:'VERSION_CONFLICT',details:{current}}},409)))
  render(<Provider store={store()}><RecordEditor kind="notes" record={record} offline={false} onClose={()=>{}} onCreated={()=>{}}/></Provider>)
  fireEvent.change(screen.getByLabelText('Note',{exact:true}),{target:{value:'My edit'}})
  await userEvent.click(screen.getByRole('button',{name:'Save'}))
  expect(await screen.findByRole('heading',{name:'This note changed somewhere else'})).toBeInTheDocument()
  expect(screen.getByText('My edit')).toBeInTheDocument();expect(screen.getByText('Saved elsewhere')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button',{name:'Take theirs'}))
  expect(screen.getByLabelText('Note',{exact:true})).toHaveValue('Saved elsewhere')
})
it('retries an uncertain save with the identical key',async()=>{
  const keys:string[]=[]
  vi.stubGlobal('fetch',vi.fn(async (_url:URL,options:RequestInit)=>{
    keys.push((options.headers as Record<string,string>)['Idempotency-Key'])
    if(keys.length===1)throw new TypeError('connection interrupted')
    return json({...record,body:'Changed',version:2})
  }))
  render(<Provider store={store()}><RecordEditor kind="notes" record={record} offline={false} onClose={()=>{}} onCreated={()=>{}}/></Provider>)
  fireEvent.change(screen.getByLabelText('Note',{exact:true}),{target:{value:'Changed'}})
  await userEvent.click(screen.getByRole('button',{name:'Save'}))
  await waitFor(()=>expect(screen.getByText('Saved just now · v2')).toBeInTheDocument(),{timeout:3000})
  expect(keys.length).toBe(2);expect(keys[0]).toBe(keys[1])
})
it('autosaves an existing edited note',async()=>{
  const mock=vi.fn(async()=>json({...record,body:'Automatic save',version:2}));vi.stubGlobal('fetch',mock)
  render(<Provider store={store()}><RecordEditor kind="notes" record={record} offline={false} onClose={()=>{}} onCreated={()=>{}}/></Provider>)
  await act(async()=>{fireEvent.change(screen.getByLabelText('Note',{exact:true}),{target:{value:'Automatic save'}})})
  await waitFor(()=>expect(screen.getByText('Saved just now · v2')).toBeInTheDocument(),{timeout:3000})
  expect(mock).toHaveBeenCalledTimes(1)
})
