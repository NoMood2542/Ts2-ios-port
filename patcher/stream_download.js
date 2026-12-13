/* Experimental service-worker-backed streaming ZIP download. */
(function(root){
  'use strict';
  const enc=new TextEncoder();
  function waitForController(){
    if(navigator.serviceWorker.controller) return Promise.resolve(navigator.serviceWorker.controller);
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{navigator.serviceWorker.removeEventListener('controllerchange',changed);reject(Error('Streaming download service worker installed. Reload this page once, then retry.'));},15000);
      function changed(){clearTimeout(timer);navigator.serviceWorker.removeEventListener('controllerchange',changed);resolve(navigator.serviceWorker.controller);}
      navigator.serviceWorker.addEventListener('controllerchange',changed);
    });
  }
  function create(filename,expectedLength){
    if(!Number.isSafeInteger(expectedLength)||expectedLength<=0) throw Error('A valid exact download length is required.');
    if(!('serviceWorker' in navigator) || !window.isSecureContext) throw Error('This browser cannot run the streaming download service worker. Open the page in Safari over HTTPS.');
    const swURL=new URL('./zip-download-sw.js',location.href);
    const scope=new URL('./',location.href).pathname;
    const worker=navigator.serviceWorker.controller;
    if(!worker) throw Error('Streaming support is installing. Reload this page once, then select the ZIP files again.');
    const token=(crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random().toString(16).slice(2));
    const channel=new MessageChannel();
    let seq=0,closed=false,failed=null;
    const pending=new Map();
    channel.port1.onmessage=e=>{
      const m=e.data||{};
      if(m.type==='ack'){const p=pending.get(m.seq);if(p){pending.delete(m.seq);p.resolve();}}
      if(m.type==='error'){failed=Error(m.message||'Download stream failed');for(const p of pending.values())p.reject(failed);pending.clear();}
    };
    worker.postMessage({type:'connect',token,expectedLength},[channel.port2]);
    const url=new URL('./__nagori_download__/'+token,location.href);url.searchParams.set('filename',filename);
    const a=document.createElement('a');a.href=url.href;a.download=filename;a.style.display='none';
    document.body.appendChild(a);a.click();a.remove();
    return {
      write(bytes){
        if(closed) return Promise.reject(Error('Download stream is already closed'));
        if(failed) return Promise.reject(failed);
        const data=bytes instanceof Uint8Array?bytes:new Uint8Array(bytes);
        const copy=data.slice(),id=++seq;
        const promise=new Promise((resolve,reject)=>pending.set(id,{resolve,reject}));
        channel.port1.postMessage({type:'chunk',seq:id,data:copy.buffer},[copy.buffer]);
        return promise;
      },
      async close(){
        if(closed)return;closed=true;
        channel.port1.postMessage({type:'close'});
        await Promise.all(Array.from(pending.values(),p=>new Promise((resolve,reject)=>{const oldResolve=p.resolve,oldReject=p.reject;p.resolve=()=>{oldResolve();resolve();};p.reject=e=>{oldReject(e);reject(e);};})));
        channel.port1.close();
      },
      async abort(){
        if(closed)return;closed=true;
        try{channel.port1.postMessage({type:'abort'});}catch(_){}
        for(const p of pending.values())p.reject(Error('Download aborted'));
        pending.clear();channel.port1.close();
      }
    };
  }
  async function test(totalBytes=1048576,filename='nagori-stream-test.bin',onProgress){if(!Number.isSafeInteger(totalBytes)||totalBytes<=0||totalBytes%(256*1024)!==0)throw Error('Test size must be a positive multiple of 256 KiB');const sink=create(filename,totalBytes);const chunk=new Uint8Array(256*1024);for(let i=0;i<chunk.length;i++)chunk[i]=i&255;let lastReport=0;try{for(let offset=0;offset<totalBytes;offset+=chunk.length){await sink.write(chunk);const sent=offset+chunk.length;if(onProgress&&(sent-lastReport>=16*1024*1024||sent===totalBytes)){lastReport=sent;onProgress({sent,total:totalBytes,percent:Math.floor(sent/totalBytes*100)});}}await sink.close();return totalBytes;}catch(error){try{await sink.abort();}catch(_){}throw error;}}
  root.NagoriDownloadSink={create,test};
})(window);
