// All calendar calculations use date keys and built-in Intl, not the browser's local offset.
const formatters=new Map<string,Intl.DateTimeFormat>()
function partsFormat(zone:string){let f=formatters.get(zone);if(!f){f=new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});formatters.set(zone,f)}return f}
export function parts(value:Date|string|number,zone:string){
  return Object.fromEntries(partsFormat(zone).formatToParts(new Date(value)).filter(p=>p.type!=='literal').map(p=>[p.type,p.value]))
}
export function dateKey(value:Date|string|number,zone:string){const p=parts(value,zone);return p.year+'-'+p.month+'-'+p.day}
export function localDateTime(value:Date|string|number,zone:string){const p=parts(value,zone);return p.year+'-'+p.month+'-'+p.day+'T'+p.hour+':'+p.minute}
export function addDays(key:string,n:number){const d=new Date(key+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
export function dayOfWeek(key:string){return new Date(key+'T12:00:00Z').getUTCDay()}
export function weekStart(key:string,sunday:boolean){return addDays(key,-((dayOfWeek(key)+(sunday?0:6))%7))}
export function monthStart(key:string){return key.slice(0,7)+'-01'}
export function addMonths(key:string,n:number){const d=new Date(monthStart(key)+'T12:00:00Z');d.setUTCMonth(d.getUTCMonth()+n);return d.toISOString().slice(0,10)}
export function localInstant(local:string,zone:string,fold=0):number|null{
  const naive=Date.parse(local+':00Z');if(!Number.isFinite(naive))return null
  const offsets=new Set<number>()
  for(let h=-36;h<=36;h+=6){const candidate=naive+h*3600000;const p=parts(candidate,zone);const represented=Date.parse(p.year+'-'+p.month+'-'+p.day+'T'+p.hour+':'+p.minute+':'+p.second+'Z');offsets.add(represented-candidate)}
  const choices=[...offsets].map(o=>naive-o).filter(t=>localDateTime(t,zone)===local).sort((a,b)=>a-b)
  return choices[Math.min(fold,choices.length-1)]??null
}
export function dayBoundary(key:string,zone:string):number{
  for(let minute=0;minute<1440;minute++){const h=String(Math.floor(minute/60)).padStart(2,'0'),m=String(minute%60).padStart(2,'0');const t=localInstant(key+'T'+h+':'+m,zone);if(t!==null)return t}
  return dayBoundary(addDays(key,1),zone)
}
export function daysFor(key:string,view:'month'|'week'|'day',sunday=false){
  const first=view==='month'?weekStart(monthStart(key),sunday):view==='week'?weekStart(key,sunday):key
  return Array.from({length:view==='month'?42:view==='week'?7:1},(_,i)=>addDays(first,i))
}
export function displayDay(key:string,options:Intl.DateTimeFormatOptions){return new Intl.DateTimeFormat('en-IN',{...options,timeZone:'UTC'}).format(new Date(key+'T12:00:00Z'))}
export function clock(value:string|number,zone:string){return new Intl.DateTimeFormat('en-IN',{timeZone:zone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(value))}
export function zoneLabel(value:string|number,zone:string){return new Intl.DateTimeFormat('en-IN',{timeZone:zone,timeZoneName:'shortOffset'}).formatToParts(new Date(value)).find(p=>p.type==='timeZoneName')?.value??zone}
export function intersects(start:string,end:string,lower:number,upper:number){return Date.parse(start)<upper&&Date.parse(end)>lower}
export function validZone(zone:string){try{parts(Date.now(),zone);return true}catch{return false}}
