import {fireEvent,render,screen,waitFor} from '@testing-library/react'
import {Provider} from 'react-redux'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {makeStore} from '../app/store'
import {setCredentials,clearCredentials} from '../api/credentials'
import {api} from '../api/baseApi'
import {CalendarPage} from '../features/calendar/CalendarPage'
import {EventEditor} from '../features/calendar/EventEditor'
import {FilesPage} from '../features/files/FilesPage'
import {calendarApi} from '../features/calendar/calendarApi'
import {filesApi} from '../features/files/filesApi'
import {clock,dateKey,dayBoundary,daysFor,intersects,localInstant,weekStart} from '../features/calendar/dateTime'
const stores:ReturnType<typeof makeStore>[]=[]
function store(){const s=makeStore();stores.push(s);return s}
function json(body:unknown,status=200){return new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}})}
beforeEach(()=>setCredentials('http://127.0.0.1:8000','test-token'))
afterEach(()=>{stores.splice(0).forEach(s=>s.dispatch(api.util.resetApiState()));vi.unstubAllGlobals();clearCredentials()})
it('handles 23-hour and 25-hour days, gap and fold',()=>{
 const ny='America/New_York'
 expect((dayBoundary('2026-03-09',ny)-dayBoundary('2026-03-08',ny))/3600000).toBe(23)
 expect((dayBoundary('2026-11-02',ny)-dayBoundary('2026-11-01',ny))/3600000).toBe(25)
 expect(localInstant('2026-03-08T02:30',ny)).toBeNull()
 expect(localInstant('2026-11-01T01:30',ny,1)!-localInstant('2026-11-01T01:30',ny,0)!).toBe(3600000)
})
it('keeps the weekly wall time after DST and shows a different viewer time',()=>{
 const ny='America/New_York'
 const a=localInstant('2026-03-02T09:00',ny)!,b=localInstant('2026-03-09T09:00',ny)!
 expect(clock(a,ny)).toBe('09:00');expect(clock(b,ny)).toBe('09:00')
 expect(clock(a,'Asia/Kolkata')).toBe('19:30');expect(clock(b,'Asia/Kolkata')).toBe('18:30')
})
it('handles midnight continuation and both week starts',()=>{
 expect(weekStart('2026-03-04',false)).toBe('2026-03-02')
 expect(weekStart('2026-03-04',true)).toBe('2026-03-01')
 expect(daysFor('2026-03-04','month')).toHaveLength(42)
 const a='2026-03-06T23:30:00+05:30',b='2026-03-07T02:15:00+05:30'
 expect(intersects(a,b,dayBoundary('2026-03-06','Asia/Kolkata'),dayBoundary('2026-03-07','Asia/Kolkata'))).toBe(true)
 expect(intersects(a,b,dayBoundary('2026-03-07','Asia/Kolkata'),dayBoundary('2026-03-08','Asia/Kolkata'))).toBe(true)
 expect(dateKey(b,'Asia/Kolkata')).toBe('2026-03-07')
})
it('renders hand-built day, week and month views from real API contracts',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>json({items:[]})))
 render(<Provider store={store()}><CalendarPage/></Provider>)
 expect(await screen.findByText('No events in this period.')).toBeInTheDocument()
 fireEvent.click(screen.getByRole('button',{name:'Week'}))
 await waitFor(()=>expect(screen.getByRole('button',{name:'Week'})).toHaveAttribute('aria-pressed','true'))
 fireEvent.click(screen.getByRole('button',{name:'Day'}))
 expect(screen.getByRole('button',{name:'Day'})).toHaveAttribute('aria-pressed','true')
 fireEvent.click(screen.getByRole('button',{name:'+ New event'}))
 expect(screen.getByRole('heading',{name:'New event'})).toBeInTheDocument()
})
it('previews the backend interpretation before applying a phrase',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>json({local:'2026-03-06T17:00',instant:'2026-03-06T17:00:00+05:30',timezone:'Asia/Kolkata',recurrence:null})))
 render(<Provider store={store()}><EventEditor day="2026-03-02" zone="Asia/Kolkata" event={null} onClose={()=>{}} onSaved={()=>{}} offline={false}/></Provider>)
 fireEvent.change(screen.getByPlaceholderText('next Friday 5pm'),{target:{value:'next Friday 5pm'}})
 fireEvent.click(screen.getByRole('button',{name:'Interpret'}))
 expect(await screen.findByText('Understood as:')).toBeInTheDocument()
 expect(screen.getByLabelText('Start',{exact:true})).toHaveValue('2026-03-02T09:00')
 fireEvent.click(screen.getByRole('button',{name:'Use this time'}))
 expect(screen.getByLabelText('Start',{exact:true})).toHaveValue('2026-03-06T17:00')
})
it('keeps calendar writes authenticated and versioned',async()=>{
 const mock=vi.fn(async(url:URL,options:RequestInit)=>{expect(url.pathname).toBe('/api/v1/calendar/events');expect(options.headers).toMatchObject({'Idempotency-Key':'fixed-key',Authorization:'Bearer test-token'});return json({error:{code:'NONEXISTENT_TIME',message:'Clock change gap'}},422)})
 vi.stubGlobal('fetch',mock)
 const result=await store().dispatch(calendarApi.endpoints.saveEvent.initiate({key:'fixed-key',body:{title:'x',description:'',location:'',timezone:'UTC',end_timezone:null,start_local:'2026-03-02T09:00',end_local:'2026-03-02T10:00',start_fold:0,end_fold:0,all_day:false,recurrence:null}}))
 expect(result).toMatchObject({error:{code:'REQUEST_REJECTED',message:'Clock change gap'}})
})
it('treats denied file access as a permission problem, not a broken API token',async()=>{
 vi.stubGlobal('fetch',vi.fn(async()=>json({error:{code:'PATH_FORBIDDEN'}},403)))
 const result=await store().dispatch(filesApi.endpoints.folderEntries.initiate({id:1,path:'../private',offset:0}))
 expect(result).toMatchObject({error:{code:'PATH_FORBIDDEN'}})
})
it('renders allowed folders and opens an eligible file without exposing arbitrary URLs',async()=>{
 vi.stubGlobal('fetch',vi.fn(async(url:URL)=>{
  if(url.pathname.endsWith('/folders'))return json({items:[{id:4,label:'Work',path:'/local/work',active:true,version:1}]})
  if(url.pathname.endsWith('/entries'))return json({path:'',total:1,items:[{name:'note.txt',kind:'file',size:10}]})
  if(url.pathname.endsWith('/preview'))return json({path:'note.txt',content:'Fictional data'})
  return json({},404)
 }))
 render(<Provider store={store()}><FilesPage/></Provider>)
 fireEvent.click(await screen.findByRole('button',{name:/Work \/local\/work/}))
 fireEvent.click(await screen.findByRole('button',{name:/note.txt/}))
 expect(await screen.findByText('Fictional data')).toBeInTheDocument()
})
