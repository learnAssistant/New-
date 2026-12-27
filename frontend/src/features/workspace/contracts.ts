import { z } from 'zod'

export const kindSchema = z.enum(['tasks','notes'])
export type Kind = z.infer<typeof kindSchema>
export const views = ['all','open','today','done','pinned','archived','trashed'] as const
export type View = typeof views[number]
export const sorts = ['updated_desc','created_desc','title_asc','due_asc','priority_desc'] as const
export type Sort = typeof sorts[number]

export const inputSchema = z.object({
  title: z.string().trim().min(1,'Enter a title.').max(160,'Use at most 160 characters.'),
  body: z.string().max(50000,'Use at most 50,000 characters.'),
  project: z.string().trim().max(80,'Use at most 80 characters.'),
  status: z.enum(['open','done']),
  priority: z.enum(['low','medium','high']),
  due_at: z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/,'Enter a valid date and time.').nullable(),
  pinned: z.boolean(),
})
export type RecordInput = z.infer<typeof inputSchema>
export const recordSchema = inputSchema.extend({
  id:z.number().int().positive(), kind:kindSchema, state:z.enum(['active','archived','trashed']),
  version:z.number().int().positive(), created_at:z.string(), updated_at:z.string(),
})
export type WorkspaceRecord = z.infer<typeof recordSchema>
export const pageSchema = z.object({
  items:z.array(recordSchema), total:z.number().int().nonnegative(), page:z.number().int().positive(),
  page_size:z.number().int().positive(),
  counts:z.object({all:z.number(),open:z.number(),today:z.number(),done:z.number(),pinned:z.number(),archived:z.number(),trashed:z.number()}),
  projects:z.array(z.string()),
})
export type RecordPage = z.infer<typeof pageSchema>
export const versionSchema = z.object({version:z.number().int().positive(),created_at:z.string(),action:z.string(),record:recordSchema})
export type VersionEntry = z.infer<typeof versionSchema>
export interface ListArgs {kind:Kind; view:View; q:string; project:string; sort:Sort; page:number; page_size:number; today:string}
export type Operation =
  | { kind:Kind; action:'create'; key:string; data:RecordInput }
  | { kind:Kind; action:'update'; id:number; key:string; data:RecordInput & {expected_version:number} }
  | { kind:Kind; action:'state'; id:number; key:string; data:{expected_version:number; action:'archive'|'trash'|'restore'} }
  | { kind:'notes'; action:'restoreVersion'; id:number; version:number; key:string; data:{expected_version:number} }
export const emptyInput: RecordInput={title:'',body:'',project:'',status:'open',priority:'medium',due_at:null,pinned:false}
export function toInput(record:WorkspaceRecord):RecordInput {
  const {title,body,project,status,priority,due_at,pinned}=record
  return {title,body,project,status,priority,due_at,pinned}
}
