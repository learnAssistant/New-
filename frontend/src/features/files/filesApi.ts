import {z} from 'zod'
import {api} from '../../api/baseApi'
const root='/api/v1/files/folders'
const grant=z.object({id:z.number().int(),label:z.string(),path:z.string(),active:z.boolean(),version:z.number().int()})
const entry=z.object({name:z.string(),kind:z.enum(['file','folder']),size:z.number().nullable()})
export type Grant=z.infer<typeof grant>
export type Entry=z.infer<typeof entry>
const invalid={error:{code:'INVALID_RESPONSE' as const,message:'The backend returned an invalid file response.'}}
export const filesApi=api.injectEndpoints({endpoints:b=>({
 folders:b.query<{items:Grant[]},void>({async queryFn(_arg,_api,_extra,baseQuery){const r=await baseQuery({path:root});if(r.error)return {error:r.error};const p=z.object({items:z.array(grant)}).safeParse(r.data);return p.success?{data:p.data}:invalid},providesTags:['Folders']}),
 folderEntries:b.query<{path:string;items:Entry[];total:number},{id:number;path:string;offset:number}>({async queryFn({id,...params},_api,_extra,baseQuery){const r=await baseQuery({path:root+'/'+id+'/entries',params:{...params,limit:100}});if(r.error)return {error:r.error};const p=z.object({path:z.string(),items:z.array(entry),total:z.number().int()}).safeParse(r.data);return p.success?{data:p.data}:invalid},providesTags:['Folders']}),
 preview:b.query<{path:string;content:string},{id:number;path:string}>({async queryFn({id,path},_api,_extra,baseQuery){const r=await baseQuery({path:root+'/'+id+'/preview',params:{path}});if(r.error)return {error:r.error};const p=z.object({path:z.string(),content:z.string()}).safeParse(r.data);return p.success?{data:p.data}:invalid},providesTags:['Folders']}),
 grantFolder:b.mutation<Grant,{label:string;path:string;key:string}>({async queryFn({key,...body},_api,_extra,baseQuery){const r=await baseQuery({path:root,method:'POST',body,idempotencyKey:key});if(r.error)return {error:r.error};const p=grant.safeParse(r.data);return p.success?{data:p.data}:invalid},invalidatesTags:(_r,e)=>e?[]:['Folders']}),
 revokeFolder:b.mutation<{id:number;active:boolean;version:number},{id:number;version:number;key:string}>({async queryFn({id,version,key},_api,_extra,baseQuery){const r=await baseQuery({path:root+'/'+id+'/revoke',method:'POST',body:{expected_version:version},idempotencyKey:key});if(r.error)return {error:r.error};const p=z.object({id:z.number(),active:z.boolean(),version:z.number()}).safeParse(r.data);return p.success?{data:p.data}:invalid},invalidatesTags:(_r,e)=>e?[]:['Folders']})
})})
export const {useFoldersQuery,useFolderEntriesQuery,usePreviewQuery,useGrantFolderMutation,useRevokeFolderMutation}=filesApi
