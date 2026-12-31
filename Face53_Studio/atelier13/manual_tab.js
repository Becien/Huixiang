/* Injected only by start.py ui. No timers in a background editor are needed to keep it alive. */
(() => {
  const q = new URLSearchParams(location.search), token=q.get('token');
  const url = p => p+'?token='+encodeURIComponent(token);
  let stream, port, worker;
  function connect(){
    if(port || stream) return;
    try {
      if(!window.SharedWorker) throw Error();
      worker = new SharedWorker(url('/manual-worker.js'));
      port = worker.port;
      port.start(); port.postMessage('join');
      worker.onerror=()=>{port?.close();port=null;worker=null;if(!stream)stream=new EventSource(url('/tab'));};
    } catch {stream = new EventSource(url('/tab'));}
  }
  connect();
  window.addEventListener('pageshow', connect);
  const page=crypto.randomUUID().replaceAll('-','');
  let prev, pending, rev=0, timer=0, warned=false, polling=false;
  const button=document.createElement('button');
  button.type='button';button.textContent='恢复工作';button.title='找回未另存的提交，或继续上次关闭前的草稿';
  document.getElementById('open').after(button);
  async function flush(leaving=false) {
    clearTimeout(timer);timer=0;
    if(!pending)return;
    const data=pending, text=JSON.stringify(data);
    const target=url('/manual-draft');
    if (leaving && text.length<60000 && navigator.sendBeacon(target,new Blob([text],{type:'application/json'})))return;
    try {
      const r=await fetch(target,{method:'POST',headers:{'Content-Type':'application/json'},body:text,keepalive:leaving&&text.length<60000});
      if(!r.ok)throw Error();
      if(pending===data)pending=null;
      warned=false;button.textContent='恢复工作';
    } catch {
      warned=true;button.textContent='草稿备份失败 · 重试中';
      if(!leaving&&!timer)timer=setTimeout(()=>flush(),900);
    }
  }
  window.HXManual={
    async saveNow(){await flush();return !warned},
    note(value){
      const s=JSON.stringify(value);
      if(s===prev)return;
      if(prev===undefined && value===null){prev=s;return}
      prev=s;pending={page,rev:++rev,data:value};
      if(!timer)timer=setTimeout(()=>flush(),160);
    },
    async restore(){
      const id=q.get('recover');
      if(!id)return null;
      const r=await fetch(url('/manual-get')+'&id='+encodeURIComponent(id));
      if(!r.ok)throw Error('无法读取恢复副本。原文件未改动。');
      const entry=await r.json();
      if(entry.view!==location.pathname.slice(1))throw Error('恢复副本与当前编辑页不符。');
      return entry;
    },
    restored(){
      const u=new URL(location.href);u.searchParams.delete('recover');history.replaceState(null,'',u);
    }
  };
  window.addEventListener('pagehide',()=>{
    flush(true);
    if(port){port.postMessage('leave');port.close();port=null;worker=null;}
    stream?.close();stream=null;
  });
  document.addEventListener('visibilitychange',()=>{if(document.hidden)flush()});
  window.addEventListener('beforeunload',e=>{if(warned){e.preventDefault();e.returnValue=true}});
  button.onclick=async()=>{
    if(polling)return;
    polling=true;
    try{
      await flush();
      if(warned)throw Error('此页草稿还未备份，请先保存或重试。');
      const r=await fetch(url('/manual-list'));if(!r.ok)throw Error('无法读取本机备份。');
      const rows=await r.json();
      const dlg=document.createElement('dialog'), head=document.createElement('h3'), select=document.createElement('select');
      head.textContent='恢复工作';dlg.append(head);
      const msg=document.createElement('p');msg.textContent=rows.length?'恢复前请保存当前工作。草稿不会自动应用，也不会覆盖已命名的配方。':'还没有需要恢复的草稿或提交。';dlg.append(msg);
      for(const row of rows){
        select.add(new Option(row.saved+' · '+(row.view==='lower'?'保眼修脸':'综合定型')+' · '+(row.kind==='draft'?'未应用草稿':'已应用提交'),row.id));
      }
      if(rows.length)dlg.append(select);
      const go=document.createElement('button'),cancel=document.createElement('button');
      go.textContent='恢复所选';cancel.textContent='取消';go.disabled=!rows.length;
      go.onclick=()=>{
        const row=rows.find(x=>x.id===select.value);
        dlg.close();location.assign(url('/'+row.view)+'&recover='+row.id);
      };
      cancel.onclick=()=>dlg.close();dlg.append(go,cancel);document.body.append(dlg);
      dlg.addEventListener('close',()=>dlg.remove(),{once:true});dlg.showModal();
    }catch(e){alert(e.message)}finally{polling=false}
  };
})();
