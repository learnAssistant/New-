"""A small interactive API explorer: no CDN, no network calls except local API."""

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Lumi Local API v1</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font:16px system-ui;background:#edf5f3;color:#163234;max-width:880px;margin:36px auto;padding:0 18px}
main{background:white;border:1px solid #c7dad7;border-radius:16px;padding:24px}label{display:grid;gap:6px;margin:16px 0}input,select,textarea,button{font:inherit;padding:10px;border:1px solid #aebfbc;border-radius:8px}textarea{min-height:120px}button{background:#147c73;color:white;font-weight:600}pre{background:#eef5f4;padding:15px;white-space:pre-wrap;overflow-wrap:anywhere}small{color:#557371}</style>
<main><h1>Lumi API <small>v1 · localhost</small></h1><p>Try an authenticated endpoint. Your token stays in this page's memory. No external scripts are loaded.</p>
<label>API token<input id="token" type="password" autocomplete="off"></label><label>Endpoint<select id="route"></select></label>
<p id="description"></p><label>Path and query (relative local API path)<input id="path"></label><label>JSON body (for write requests)<textarea id="body">{}</textarea></label>
<button id="send">Send request</button> <a href="/openapi.json">OpenAPI JSON</a><pre id="result" role="status">Choose an endpoint.</pre></main>
<script>
const $=id=>document.getElementById(id);let routes=[];
fetch('/openapi.json',{cache:'no-store'}).then(r=>r.json()).then(spec=>{
 for(const [path,methods] of Object.entries(spec.paths))for(const [method,operation] of Object.entries(methods)){
 if(!['get','post','patch'].includes(method))continue;routes.push({path,method,operation});
 const option=document.createElement('option');option.value=routes.length-1;option.textContent=method.toUpperCase()+' '+path;$('route').append(option);
 }choose();
}).catch(()=>{$('result').textContent='Could not load schema.'});
function choose(){const r=routes[Number($('route').value)];if(!r)return;$('path').value=r.path;$('description').textContent=r.operation.summary||'';$('body').disabled=r.method==='get';$('result').textContent='Ready';}
$('route').onchange=choose;
let last=null;
$('send').onclick=async()=>{
 const r=routes[Number($('route').value)];if(!r)return;
 try{const url=new URL($('path').value,location.origin);if(url.origin!==location.origin||!url.pathname.startsWith('/api/v1/')||url.pathname.includes('{')||url.pathname.includes('%7B'))throw Error('Use a v1 path; replace path parameters.');
 const headers={Authorization:'Bearer '+$('token').value,'Content-Type':'application/json'};
 const body=r.method==='get'?undefined:JSON.stringify(JSON.parse($('body').value));
 if(body!==undefined){const signature=r.method+url.pathname+url.search+body;if(!last||last.signature!==signature)last={signature,key:crypto.randomUUID()};headers['Idempotency-Key']=last.key;}
 const res=await fetch(url,{method:r.method.toUpperCase(),headers,body,redirect:'error',cache:'no-store',credentials:'omit'});$('result').textContent=res.status+' '+res.statusText+'\\n'+JSON.stringify(await res.json(),null,2);
 if(res.ok)last=null;
 }catch(e){$('result').textContent='Request failed: '+e.message}
};
</script></html>"""


def add_local_docs(app: FastAPI):
    @app.get("/docs", include_in_schema=False)
    def docs():
        return HTMLResponse(
            PAGE,
            headers={
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"
            },
        )

    @app.get("/openapi.json", include_in_schema=False)
    def schema():
        return JSONResponse(app.openapi())
