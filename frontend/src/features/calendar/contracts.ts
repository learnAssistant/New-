import {z} from 'zod'
export const occurrenceSchema=z.object({id:z.number().int(),version:z.number().int(),title:z.string(),description:z.string(),location:z.string(),start:z.string(),end:z.string(),timezone:z.string(),end_timezone:z.string(),all_day:z.boolean(),recurrence:z.string().nullable(),original:z.string(),exception:z.boolean(),clash:z.boolean()})
export type Occurrence=z.infer<typeof occurrenceSchema>
export const eventSchema=z.object({id:z.number().int(),version:z.number().int(),state:z.string(),data:z.object({title:z.string(),description:z.string(),location:z.string(),start:z.string(),end:z.string(),timezone:z.string(),end_timezone:z.string().nullable(),all_day:z.boolean(),recurrence:z.string().nullable(),exceptions:z.array(z.string()),overrides:z.array(z.unknown()),series_end_before:z.string().nullable()})})
export type CalendarEvent=z.infer<typeof eventSchema>
export interface EventDraft{title:string;description:string;location:string;start_local:string;end_local:string;timezone:string;end_timezone:string|null;start_fold:0|1;end_fold:0|1;all_day:boolean;recurrence:string|null}
export type EventEdit={draft:EventDraft;expected_version:number;scope:'one'|'following'|'all';original:string|null}
export type CalendarWrite={key:string;id?:number;body:EventDraft|EventEdit|{expected_version:number;state:'trashed'}|{expected_version:number;original:string;action:'skip'|'restore'};state?:boolean;occurrence?:boolean}
