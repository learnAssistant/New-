import { z } from 'zod'
import { api } from '../../api/baseApi'
import { pageSchema,recordSchema,versionSchema } from './contracts'
import type { Kind,ListArgs,Operation,RecordPage,VersionEntry,WorkspaceRecord } from './contracts'
import type { ApiRequest } from '../../api/baseQuery'

const path = (kind:Kind, id?:number) => '/api/workspace/'+kind+(id ? '/'+id : '')
const invalid = {error:{code:'INVALID_RESPONSE' as const,message:'The server returned an invalid workspace response.'}}
export const workspaceApi = api.injectEndpoints({
  endpoints:builder=>({
    recordPage:builder.query<RecordPage,ListArgs>({
      async queryFn({kind,...params},_api,_extra,baseQuery){
        const result=await baseQuery({path:path(kind),params})
        if(result.error)return {error:result.error}
        const parsed=pageSchema.safeParse(result.data)
        return parsed.success?{data:parsed.data}:invalid
      },
      providesTags:(_r,_e,args)=>[{type:'Workspace',id:args.kind}],
    }),
    record:builder.query<WorkspaceRecord,{kind:Kind;id:number}>({
      async queryFn({kind,id},_api,_extra,baseQuery){
        const result=await baseQuery({path:path(kind,id)})
        if(result.error)return {error:result.error}
        const parsed=recordSchema.safeParse(result.data)
        return parsed.success?{data:parsed.data}:invalid
      },
      providesTags:(_r,_e,args)=>[{type:'Record',id:args.kind+':'+args.id}],
    }),
    versions:builder.query<VersionEntry[],number>({
      async queryFn(id,_api,_extra,baseQuery){
        const result=await baseQuery({path:path('notes',id)+'/versions'})
        if(result.error)return {error:result.error}
        const parsed=z.array(versionSchema).safeParse(result.data)
        return parsed.success?{data:parsed.data}:invalid
      },
      providesTags:(_r,_e,id)=>[{type:'Versions',id}],
    }),
    mutateRecord:builder.mutation<WorkspaceRecord,Operation>({
      async queryFn(operation,_api,_extra,baseQuery){
        const request:ApiRequest={path:path(operation.kind),method:'POST',body:operation.data,idempotencyKey:operation.key}
        if(operation.action==='update'){request.path=path(operation.kind,operation.id);request.method='PATCH'}
        if(operation.action==='state')request.path=path(operation.kind,operation.id)+'/state'
        if(operation.action==='restoreVersion')request.path=path('notes',operation.id)+'/versions/'+operation.version+'/restore'
        const result=await baseQuery(request)
        if(result.error)return {error:result.error}
        const parsed=recordSchema.safeParse(result.data)
        return parsed.success?{data:parsed.data}:invalid
      },
      invalidatesTags:(result,error)=>result&&!error?[{type:'Workspace',id:result.kind},{type:'Record',id:result.kind+':'+result.id},{type:'Versions',id:result.id}]:[],
    }),
  }),
})
export const {useRecordPageQuery,useRecordQuery,useVersionsQuery,useMutateRecordMutation}=workspaceApi
