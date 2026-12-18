'use strict';
(() => {
  const seen=new Set();
  function report(input,{send=true}={}){
    const record={kind:String(input.kind||'error').slice(0,80),message:String(input.message||'Unknown error').slice(0,2000),path:String(input.path||location.pathname).slice(0,1000),requestId:String(input.requestId||''),stack:String(input.stack||'').slice(0,8000)};
    const key=[record.kind,record.message,record.path,record.requestId].join('|');
    if(seen.has(key))return;
    seen.add(key);
    if(seen.size>100)seen.delete(seen.values().next().value);
    console.error('[VSIX Downloader]',record);
    if(send&&document.documentElement.dataset.runtime==='local')fetch('/api/client-error',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(record)}).catch(()=>{});
  }
  window.VsixDiagnostics={report};
  window.addEventListener('error',event=>{
    if(event.target!==window){
      const element=event.target;
      if(!['SCRIPT','LINK'].includes(element.tagName))return;
      report({kind:'resource',message:'Required page resource failed to load.',path:element.src||element.href});
    }else{
      report({kind:'javascript',message:event.message,path:(event.filename||'')+':'+event.lineno+':'+event.colno,stack:event.error?.stack});
    }
  },true);
  window.addEventListener('unhandledrejection',event=>{
    report({kind:'unhandled-promise',message:event.reason?.message||String(event.reason),stack:event.reason?.stack});
  });
  document.addEventListener('DOMContentLoaded',()=>{
    if(getComputedStyle(document.documentElement).getPropertyValue('--vsix-style-ready').trim()!=='1'){
      report({kind:'stylesheet',message:'Stylesheet is missing or invalid. Expected CSS health marker was not found; HTTP 200 alone does not confirm valid CSS.',path:'/static/app.css'});
    }
    if(document.documentElement.dataset.appReady!=='true'){
      report({kind:'startup',message:'Application did not finish starting. Check app.js and browser errors.',path:'/static/app.js'});
    }
  });
})();
