import type {Kind,Operation,RecordInput,WorkspaceRecord} from './contracts'
import {getCredentials} from '../../api/credentials'

export interface DraftJournal {base:WorkspaceRecord|null;draft:RecordInput;pending:Operation|null}
export function journalKey(kind:Kind,id:number|'new') {
  return 'lumi:m2:'+ (getCredentials()?.origin ?? 'local') + ':'+kind+':'+id
}
export function readJournal(key:string):DraftJournal|null {
  try { const raw=sessionStorage.getItem(key); return raw?JSON.parse(raw) as DraftJournal:null } catch {return null}
}
export function writeJournal(key:string,value:DraftJournal|null) {
  try {if(value)sessionStorage.setItem(key,JSON.stringify(value));else sessionStorage.removeItem(key)}catch{/* editor remains usable if browser storage is unavailable */}
}
