import { z } from 'zod'
import { api } from '../../api/baseApi'
import type { ApiRequest, localBaseQuery } from '../../api/baseQuery'

const idResponse = z.object({id:z.number().int().positive()})
export const jobSchema = z.object({
  assistant:z.string().optional(),route_reason:z.string().nullable().optional(),
  id:z.number().int(), kind:z.enum(['briefing','reminder','chat','validate_upload','index','assistant_run']),title:z.string(),
  priority:z.enum(['low','normal','high']), state:z.enum(['queued','running','retry_wait','succeeded','cancelled','dead']),
  progress:z.number().min(0).max(100),attempts:z.number().int(),max_attempts:z.number().int(),
  available_at:z.number(),created_at:z.number(),updated_at:z.number(),output:z.string(),
  error:z.string().nullable(),retryable:z.boolean(),conversation_id:z.number().nullable(),user_message_id:z.number().nullable(),
  assistant_message_id:z.number().nullable(),schedule_id:z.number().nullable(),upload_id:z.number().nullable(),
})
const jobsSchema=z.object({items:z.array(jobSchema),total:z.number().int(),counts:z.record(z.string(),z.number()),
  finished_today:z.number(),paused:z.boolean(),max_parallel:z.number()})
const scheduleSchema=z.object({
  id:z.number().int(),title:z.string(),kind:z.enum(['reminder','briefing']),timezone:z.string(),
  first_run:z.number(),next_run:z.number().nullable(),repeat:z.enum(['once','daily','weekly','monthly']),
  missed:z.enum(['late','merge','drop']),active:z.boolean(),last_run:z.number().nullable(),last_note:z.string(),
})
const conversationList=z.object({items:z.array(z.object({id:z.number(),title:z.string(),updated_at:z.string()})),total:z.number()})
const conversationSchema=z.object({id:z.number(),title:z.string(),messages:z.array(z.object({
  id:z.number(),role:z.enum(['user','assistant','system','tool']),text:z.string(),created_at:z.string()
})),jobs:z.array(jobSchema),older_messages:z.boolean()})
const sendResponse=idResponse.extend({conversation_id:z.number().int()})
export const uploadSchema=z.object({
  id:z.number().int(),name:z.string(),size:z.number(),received:z.number(),sha256:z.string(),
  state:z.enum(['uploading','paused','validating','validation_failed','ready','rejected','cancelled']),
  reason:z.string().nullable(),created_at:z.number(),updated_at:z.number(),
})
const uploadsSchema=z.object({items:z.array(uploadSchema),total:z.number(),chunk_bytes:z.number().positive()})
export type Job=z.infer<typeof jobSchema>
export type Schedule=z.infer<typeof scheduleSchema>
export type Upload=z.infer<typeof uploadSchema>
export type Conversation=z.infer<typeof conversationSchema>
export type JobList=z.infer<typeof jobsSchema>
export type JobFilter='all'|'running'|'waiting'|'retry_wait'|'finished'|'dead'
export type Priority=Job['priority']
export type ScheduleDraft={title:string;kind:Schedule['kind'];timezone:string;first_run:string;repeat:Schedule['repeat'];missed:Schedule['missed']}
export type UploadAction='pause'|'resume'|'finish'|'cancel'
type Key={key:string}
type Query=(request:ApiRequest)=>ReturnType<typeof localBaseQuery>
const invalid={error:{code:'INVALID_RESPONSE' as const,message:'The backend returned an invalid M4 response.'}}
async function validated<T>(query:Query,request:ApiRequest,schema:z.ZodType<T>){
  const result=await query(request)
  if(result.error)return {error:result.error}
  const parsed=schema.safeParse(result.data)
  return parsed.success?{data:parsed.data}:invalid
}
const path=(part:string)=>'/api/v1/'+part
const post=(part:string,key:string,body:unknown):ApiRequest=>({path:path(part),method:'POST',idempotencyKey:key,body})
export const m4Api=api.injectEndpoints({endpoints:b=>({
  jobs:b.query<JobList,{state:JobFilter;offset:number}>({
    queryFn:(params,_a,_e,q)=>validated(q,{path:path('jobs'),params:{...params,limit:40}},jobsSchema),providesTags:['Jobs']}),
  job:b.query<Job,number>({queryFn:(id,_a,_e,q)=>validated(q,{path:path('jobs/'+id)},jobSchema),providesTags:['Jobs']}),
  enqueue:b.mutation<z.infer<typeof idResponse>,Key & {title:string;priority:Priority;max_attempts:number}>({
    queryFn:({key,...body},_a,_e,q)=>validated(q,post('jobs',key,body),idResponse),invalidatesTags:['Jobs']}),
  pauseQueue:b.mutation<{paused:boolean},Key & {paused:boolean}>({
    queryFn:({key,...body},_a,_e,q)=>validated(q,post('jobs/pause',key,body),z.object({paused:z.boolean()})),invalidatesTags:['Jobs']}),
  jobAction:b.mutation<{id:number},Key & {id:number;action:'cancel'|'retry'|'continue'}>({
    queryFn:({key,id,action},_a,_e,q)=>validated(q,post('jobs/'+id+'/action',key,{action}),idResponse),
    invalidatesTags:['Jobs','Conversations','Uploads']}),
  conversations:b.query<z.infer<typeof conversationList>,number>({
    queryFn:(offset,_a,_e,q)=>validated(q,{path:path('chat/conversations'),params:{offset,limit:50}},conversationList),providesTags:['Conversations']}),
  conversation:b.query<Conversation,number>({
    queryFn:(id,_a,_e,q)=>validated(q,{path:path('chat/conversations/'+id)},conversationSchema),providesTags:['Conversations']}),
  sendChat:b.mutation<z.infer<typeof sendResponse>,Key & {text:string;conversation_id:number|null;assistant?:string;model?:string}>({
    queryFn:({key,...body},_a,_e,q)=>validated(q,post('chat/send',key,body),sendResponse),invalidatesTags:['Conversations','Jobs']}),
  schedules:b.query<{items:Schedule[]},void>({
    queryFn:(_v,_a,_e,q)=>validated(q,{path:path('schedules')},z.object({items:z.array(scheduleSchema)})),providesTags:['Schedules']}),
  createSchedule:b.mutation<{id:number},Key & ScheduleDraft>({
    queryFn:({key,...body},_a,_e,q)=>validated(q,post('schedules',key,body),idResponse),invalidatesTags:['Schedules','Jobs']}),
  scheduleActive:b.mutation<{id:number},Key & {id:number;active:boolean}>({
    queryFn:({key,id,active},_a,_e,q)=>validated(q,post('schedules/'+id+'/active',key,{active}),idResponse),invalidatesTags:['Schedules']}),
  uploads:b.query<z.infer<typeof uploadsSchema>,number>({
    queryFn:(offset,_a,_e,q)=>validated(q,{path:path('uploads'),params:{offset,limit:40}},uploadsSchema),providesTags:['Uploads']}),
  upload:b.query<Upload,number>({queryFn:(id,_a,_e,q)=>validated(q,{path:path('uploads/'+id)},uploadSchema)}),
  createUpload:b.mutation<{id:number},Key & {name:string;size:number;sha256:string}>({
    queryFn:({key,...body},_a,_e,q)=>validated(q,post('uploads',key,body),idResponse),invalidatesTags:['Uploads']}),
  uploadChunk:b.mutation<{id:number;received:number},Key & {id:number;offset:number;data:string;sha256:string}>({
    queryFn:({key,id,...body},_a,_e,q)=>validated(q,post('uploads/'+id+'/chunk',key,body),idResponse.extend({received:z.number()}))}),
  uploadAction:b.mutation<{id:number},Key & {id:number;action:UploadAction}>({
    queryFn:({key,id,action},_a,_e,q)=>validated(q,post('uploads/'+id+'/action',key,{action}),idResponse),invalidatesTags:['Uploads','Jobs']}),
})})
export const {useJobsQuery,useJobQuery,useEnqueueMutation,usePauseQueueMutation,useJobActionMutation,
  useConversationsQuery,useConversationQuery,useSendChatMutation,useSchedulesQuery,useCreateScheduleMutation,
  useScheduleActiveMutation,useUploadsQuery,useLazyUploadQuery,useCreateUploadMutation,useUploadChunkMutation,useUploadActionMutation}=m4Api
