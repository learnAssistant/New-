import { sha256 as digest } from '@noble/hashes/sha2.js'
export const MAX_UPLOAD=250*1024*1024
export const CHUNK_BYTES=512*1024
export async function sha256(data:ArrayBuffer){
  return hex(digest(new Uint8Array(data)))
}
function hex(bytes:Uint8Array){return Array.from(bytes,value=>value.toString(16).padStart(2,'0')).join('')}
export async function fileDigest(file:File,shouldStop:()=>boolean){
  const hasher=digest.create()
  for(let offset=0;offset<file.size;offset+=CHUNK_BYTES){
    if(shouldStop())return null
    hasher.update(new Uint8Array(await file.slice(offset,offset+CHUNK_BYTES).arrayBuffer()))
  }
  return shouldStop()?null:hex(hasher.digest())
}
export function base64(data:ArrayBuffer){
  const bytes=new Uint8Array(data);let str=''
  for(let i=0;i<bytes.length;i+=8192)str+=String.fromCharCode(...bytes.subarray(i,i+8192))
  return btoa(str)
}
export function formatBytes(size:number){
  return size>=1024*1024?`${(size/1024/1024).toFixed(1)} MB`:size>=1024?`${(size/1024).toFixed(1)} KB`:`${size} B`
}
