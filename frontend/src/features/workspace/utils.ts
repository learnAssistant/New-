import type { RecordInput,WorkspaceRecord } from './contracts'
export function todayLocal(now=new Date()) {
  const two=(n:number)=>String(n).padStart(2,'0')
  return now.getFullYear()+'-'+two(now.getMonth()+1)+'-'+two(now.getDate())
}
export function formatDate(value:string|null) {
  if(!value)return 'No due date'
  const parsed=new Date(value)
  return Number.isNaN(parsed.valueOf())?value:new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}).format(parsed)
}
export function equalInput(left:RecordInput,right:RecordInput) {
  return (Object.keys(left) as (keyof RecordInput)[]).every(k=>left[k]===right[k])
}
export function combineInput(mine:RecordInput,theirs:WorkspaceRecord):RecordInput {
  // Never silently discard differing text; the user reviews the combined form.
  const body=mine.body===theirs.body?mine.body:[theirs.body,mine.body].filter(Boolean).join('\n\n')
  return {...mine,body}
}
export function windowRange(scrollTop:number,viewport:number,rowHeight:number,count:number,overscan=4) {
  const start=Math.max(0,Math.floor(scrollTop/rowHeight)-overscan)
  const end=Math.min(count,Math.ceil((scrollTop+viewport)/rowHeight)+overscan)
  return {start:Math.min(start,count),end}
}
export type DiffLine={text:string;kind:'same'|'added'|'removed'}
// LCS for ordinary notes; bounded fallback compares common prefix/suffix for large notes.
export function lineDiff(before:string,after:string) {
  const a=before.split('\n'),b=after.split('\n')
  const left:DiffLine[]=[],right:DiffLine[]=[]
  const same=(text:string)=>{left.push({text,kind:'same'});right.push({text,kind:'same'})}
  if(a.length*b.length>300000){
    let start=0,end=0
    while(start<a.length&&start<b.length&&a[start]===b[start]){same(a[start]);start++}
    while(end<a.length-start&&end<b.length-start&&a[a.length-1-end]===b[b.length-1-end])end++
    for(const text of a.slice(start,a.length-end))left.push({text,kind:'removed'})
    for(const text of b.slice(start,b.length-end))right.push({text,kind:'added'})
    for(const text of a.slice(a.length-end))same(text)
  }else{
    const columns=b.length+1, memo=new Uint32Array((a.length+1)*columns)
    for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)
      memo[i*columns+j]=a[i]===b[j]?1+memo[(i+1)*columns+j+1]:Math.max(memo[(i+1)*columns+j],memo[i*columns+j+1])
    let i=0,j=0
    while(i<a.length||j<b.length){
      if(i<a.length&&j<b.length&&a[i]===b[j]){same(a[i]);i++;j++}
      else if(i<a.length&&(j===b.length||memo[(i+1)*columns+j]>=memo[i*columns+j+1]))left.push({text:a[i++],kind:'removed'})
      else right.push({text:b[j++],kind:'added'})
    }
  }
  return {left,right,removed:left.filter(l=>l.kind==='removed').length,added:right.filter(l=>l.kind==='added').length}
}
