import {useRef,useState} from 'react'
import type { ReactNode } from 'react'
import {windowRange} from './utils'

export function WindowedList<T extends {id:number}>({items,rowHeight,render,height=480,label}:{items:T[];rowHeight:number;render:(item:T)=>ReactNode;height?:number;label:string}) {
  const [scrollTop,setScrollTop]=useState(0)
  const ref=useRef<HTMLDivElement>(null)
  const actualHeight=Math.min(height,Math.max(rowHeight,items.length*rowHeight))
  const safeScroll=Math.min(scrollTop,Math.max(0,items.length*rowHeight-actualHeight))
  const {start,end}=windowRange(safeScroll,actualHeight,rowHeight,items.length)
  return <div ref={ref} role="list" aria-label={label} tabIndex={0} style={{height:actualHeight,overflowY:'auto',position:'relative'}} onScroll={e=>setScrollTop(e.currentTarget.scrollTop)}>
    <div style={{height:items.length*rowHeight,position:'relative'}}>
    {items.slice(start,end).map((item,i)=><div key={item.id} role="listitem" aria-posinset={start+i+1} aria-setsize={items.length} style={{position:'absolute',top:(start+i)*rowHeight,height:rowHeight,width:'100%'}}>{render(item)}</div>)}
    </div>
  </div>
}
