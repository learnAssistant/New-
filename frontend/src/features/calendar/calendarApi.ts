import {z} from 'zod'
import {api} from '../../api/baseApi'
import {occurrenceSchema,eventSchema,type Occurrence,type CalendarEvent,type CalendarWrite} from './contracts'
const root='/api/v1/calendar'
const invalid={error:{code:'INVALID_RESPONSE' as const,message:'The server returned an invalid calendar response.'}}
export const calendarApi=api.injectEndpoints({endpoints:builder=>({
  events:builder.query<{items:Occurrence[]},{start:string;end:string}>({
    async queryFn(params,_api,_extra,baseQuery){const res=await baseQuery({path:root+'/events',params});if(res.error)return {error:res.error};const parsed=z.object({items:z.array(occurrenceSchema)}).safeParse(res.data);return parsed.success?{data:parsed.data}:invalid},
    providesTags:['Calendar']
  }),
  event:builder.query<CalendarEvent,number>({
    async queryFn(id,_api,_extra,baseQuery){const res=await baseQuery({path:root+'/events/'+id});if(res.error)return {error:res.error};const parsed=eventSchema.safeParse(res.data);return parsed.success?{data:parsed.data}:invalid},
    providesTags:['Calendar']
  }),
  saveEvent:builder.mutation<CalendarEvent,CalendarWrite>({
    async queryFn(arg,_api,_extra,baseQuery){const res=await baseQuery({path:root+'/events'+(arg.id?'/'+arg.id:'')+(arg.state?'/state':arg.occurrence?'/occurrence':''),method:arg.id&&!arg.state&&!arg.occurrence?'PATCH':'POST',body:arg.body,idempotencyKey:arg.key});if(res.error)return {error:res.error};const parsed=eventSchema.safeParse(res.data);return parsed.success?{data:parsed.data}:invalid},
    invalidatesTags:(_r,e)=>e?[]:['Calendar']
  }),
  parseDate:builder.mutation<{local:string;instant:string;timezone:string;recurrence:string|null},{phrase:string;timezone:string;reference:string}>({
    async queryFn(body,_api,_extra,baseQuery){const res=await baseQuery({path:root+'/parse-date',method:'POST',body});if(res.error)return {error:res.error};const parsed=z.object({local:z.string(),instant:z.string(),timezone:z.string(),recurrence:z.string().nullable()}).safeParse(res.data);return parsed.success?{data:parsed.data}:invalid}
  })
})})
export const {useEventsQuery,useEventQuery,useSaveEventMutation,useParseDateMutation}=calendarApi
