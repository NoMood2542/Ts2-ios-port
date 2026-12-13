/* Experimental ZIP download stream bridge. */
'use strict';
const connections=new Map(),streams=new Map();
self.addEventListener('install',e=>e.waitUntil(self.skipWaiting()));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('message',event=>{
  const m=event.data||{};
  if(m.type!=='connect'||!m.token||!event.ports[0]||!Number.isSafeInteger(m.expectedLength)||m.expectedLength<=0)return;
  const port=event.ports[0];connections.set(m.token,port);
  if(!streams.has(m.token))streams.set(m.token,{queue:[],waiter:null,closed:false,error:null,expectedLength:m.expectedLength,bytesSent:0});
  port.onmessage=ev=>{
    const msg=ev.data||{},s=streams.get(m.token);
    if(!s)return;
    if(msg.type==='chunk'){s.queue.push({seq:msg.seq,data:new Uint8Array(msg.data)});wake(s);}
    else if(msg.type==='close'){s.closed=true;wake(s);}
    else if(msg.type==='abort'){s.error='Download aborted by page';s.closed=true;wake(s);}
  };
  port.start();
});
function wake(s){if(s.waiter){const w=s.waiter;s.waiter=null;w();}}
self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url),prefix=new URL(self.registration.scope).pathname+'__nagori_download__/';
  if(!url.pathname.startsWith(prefix))return;
  const token=url.pathname.slice(prefix.length),port=connections.get(token);
  if(!port){event.respondWith(new Response('Download session missing. Reload the merger and retry.',{status:503}));return;}
  const state=streams.get(token)||{queue:[],waiter:null,closed:false,error:null,expectedLength:0,bytesSent:0};
  streams.set(token,state);
  const body=new ReadableStream({
    async pull(controller){
      while(!state.queue.length&&!state.closed)await new Promise(resolve=>state.waiter=resolve);
      if(state.queue.length){
        const item=state.queue.shift();
        try{controller.enqueue(item.data);state.bytesSent+=item.data.byteLength;port.postMessage({type:'ack',seq:item.seq});}
        catch(err){state.error=String(err);controller.error(err);}
        return;
      }
      if(state.error){controller.error(Error(state.error));cleanup();return;}
      if(state.closed){
        if(state.bytesSent!==state.expectedLength){const err='Download length mismatch: expected '+state.expectedLength+' bytes, streamed '+state.bytesSent+' bytes.';controller.error(Error(err));try{port.postMessage({type:'error',message:err});}catch(_){}cleanup();return;}
        controller.close();cleanup();
      }
    },
    cancel(){state.closed=true;state.error='Download consumer cancelled';cleanup();}
  },{highWaterMark:1});
  const headers=new Headers({
    'Content-Type':'application/zip',
    'Content-Disposition':'attachment; filename="'+(url.searchParams.get('filename')||'download.zip').replace(/[^A-Za-z0-9._-]/g,'_')+'"',
    'Cache-Control':'no-store',
    'Content-Length':String(state.expectedLength)
  });
  event.respondWith(new Response(body,{status:200,headers}));
  function cleanup(){streams.delete(token);connections.delete(token);try{port.close();}catch(_){}}
});
