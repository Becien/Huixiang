/* Only the private, tab-owned editor uses this file. */
(() => {
  const q=new URLSearchParams(location.search),token=q.get('token');
  const url=p=>p+'?token='+encodeURIComponent(token);
  let stream,port,worker;
  function connect(){
    if(port||stream)return;
    try{
      if(!window.SharedWorker)throw Error();
      worker=new SharedWorker(url('/manual-worker.js'));port=worker.port;
      port.start();port.postMessage('join');
      worker.onerror=()=>{port?.close();port=null;worker=null;if(!stream)stream=new EventSource(url('/tab'))};
    }catch{stream=new EventSource(url('/tab'))}
  }
  connect();window.addEventListener('pageshow',connect);
  const page=crypto.randomUUID().replaceAll('-','');
  let prev,pending,rev=0,timer=0,warned=false,committed=false,draftDirty=false,navigating=false,saving=false;
  function status(text,error=false){
    let bar=document.getElementById('manualStatus');
    if(!bar){
      bar=document.createElement('div');bar.id='manualStatus';bar.setAttribute('role','status');
      Object.assign(bar.style,{position:'fixed',zIndex:20,bottom:'12px',right:'12px',maxWidth:'min(360px,90vw)',padding:'9px 13px',borderRadius:'9px',color:'white'});
      document.body.append(bar);
    }
    bar.style.background=error?'#91492d':'#17463e';bar.hidden=false;bar.textContent=text;
    clearTimeout(status.timer);status.timer=setTimeout(()=>bar.hidden=true,error?9000:3500);
  }
  async function flush(leaving=false){
    clearTimeout(timer);timer=0;
    if(!pending)return;
    const data=pending,text=JSON.stringify(data),target=url('/manual-draft');
    if(leaving&&text.length<60000&&navigator.sendBeacon(target,new Blob([text],{type:'application/json'})))return;
    try{
      const r=await fetch(target,{method:'POST',headers:{'Content-Type':'application/json'},body:text,keepalive:leaving&&text.length<60000});
      if(!r.ok)throw Error();
      if(pending===data)pending=null;
      warned=false;
    }catch{
      if(!warned)status('临时草稿备份失败。请先保存 JSON。',true);
      warned=true;if(!leaving&&!timer)timer=setTimeout(()=>flush(),900);
    }
  }
  async function dismiss(ids){
    if(!ids.length)return;
    const r=await fetch(url('/manual-dismiss'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids})});
    if(!r.ok)throw Error('未能标记旧草稿，请稍后重试。');
  }
  const input=document.createElement('input');
  input.type='file';input.accept='.json,application/json';input.hidden=true;document.body.append(input);
  let fileHandler=null,available=()=>true;
  async function handleFile(file){
    if(file&&fileHandler&&available())await fileHandler(file);
  }
  input.onchange=async()=>{const f=input.files[0];input.value='';await handleFile(f)};
  document.addEventListener('dragover',e=>{if(e.dataTransfer?.types.includes('Files'))e.preventDefault()});
  document.addEventListener('drop',e=>{
    if(!e.dataTransfer?.types.includes('Files'))return;
    e.preventDefault();
    if(e.dataTransfer.files.length!==1){status('请一次拖入一个完整的绘相 JSON 文件。',true);return}
    handleFile(e.dataTransfer.files[0]);
  });
  async function saveFile({name,prepare,markSaved}){
    if(saving)return;saving=true;
    try{
      let handle=null;
      const base=(name||'绘相配方').replace(/[\\/:*?"<>|]/g,'_').replace(/\.hx\.json$/i,'').slice(0,80)||'绘相配方';
      if(typeof window.showSaveFilePicker==='function'){
        try{handle=await window.showSaveFilePicker({suggestedName:base+'.hx.json',types:[{description:'绘相完整配方',accept:{'application/json':['.json']}}]})}
        catch(e){if(e.name==='AbortError')return;if(!['SecurityError','NotSupportedError','TypeError','InvalidStateError'].includes(e.name))throw e}
      }
      const result=await prepare();
      if(!result)return;
      const text=JSON.stringify(result.recipe,null,2)+'\n';
      if(handle){
        const file=await handle.createWritable();await file.write(text);await file.close();
        await markSaved(result.stamp);committed=false;await flush();status('完整配方已保存。');
      }else{
        const a=document.createElement('a'),src=URL.createObjectURL(new Blob([text],{type:'application/json;charset=utf-8'}));
        a.href=src;a.download=base+'.hx.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(src),2000);
        // Browser downloads have no completion callback. Keep the backup if
        // the browser cancels the download; never falsely declare it saved.
        status('已发起 JSON 下载。请确认浏览器下载完成。');
      }
    }catch(e){status(e.message||'未能保存配方，当前工作未改动。',true)}
    finally{saving=false}
  }
  window.HXManual={
    async saveNow(){await flush();return !warned},
    setCommitted(value){committed=!!value},
    unsaved(){return committed||draftDirty},
    navigating(){navigating=true},
    guardReplace(){return !(committed||draftDirty)||confirm('当前模型有未保存的调整。继续将替换整套体型、五官和颜色；取消可先保存 JSON。继续？')},
    installFiles({load,newModel,canUse}){
      fileHandler=load;available=canUse;
      const open=document.getElementById('open');open.textContent='载入 JSON';open.title='选择完整的绘相 JSON 文件，也可拖入页面';
      open.onclick=()=>{if(available())input.click()};
      const b=document.createElement('button');b.id='newModel';b.type='button';b.textContent='新建';b.title='从原始底模开始';
      open.before(b);b.onclick=()=>{if(available())newModel()};
    },
    saveFile,
    note(value){
      draftDirty=!!value;
      const s=JSON.stringify(value);if(s===prev)return;
      if(prev===undefined&&value===null){prev=s;return}
      prev=s;pending={page,rev:++rev,data:value};
      if(!timer)timer=setTimeout(()=>flush(),100);
    },
    async restore(){
      const id=q.get('recover');if(!id)return null;
      const r=await fetch(url('/manual-get')+'&id='+encodeURIComponent(id));
      if(!r.ok)throw Error('无法读取恢复副本。原文件未改动。');
      const entry=await r.json();
      if(entry.view!==location.pathname.slice(1))throw Error('恢复副本与当前编辑页不符。');
      return entry;
    },
    async restored(){
      const id=q.get('recover');
      const u=new URL(location.href);u.searchParams.delete('recover');history.replaceState(null,'',u);
      // Only resolve the previous recovery once the current draft is backed up.
      if(id){await flush();if(!warned)try{await dismiss([id])}catch(e){status(e.message,true)}}
    }
  };
  window.addEventListener('pagehide',()=>{
    flush(true);
    if(port){port.postMessage('leave');port.close();port=null;worker=null}
    stream?.close();stream=null;
  });
  document.addEventListener('visibilitychange',()=>{if(document.hidden)flush()});
  window.addEventListener('beforeunload',e=>{
    if(warned||(!navigating&&(committed||draftDirty))){e.preventDefault();e.returnValue=true}
  });
  async function offerRecovery(){
    if(q.get('recover'))return;
    try{
      const r=await fetch(url('/manual-list'));if(!r.ok)return;
      const rows=await r.json();if(!rows.length)return;
      const box=document.createElement('aside');box.id='recoveryOffer';box.setAttribute('aria-label','上次未保存工作');
      Object.assign(box.style,{position:'fixed',zIndex:20,bottom:'12px',right:'12px',width:'min(345px,90vw)',padding:'14px',background:'#fff',border:'1px solid #cadbd1',borderRadius:'12px',boxShadow:'0 8px 30px #16392b25'});
      const head=document.createElement('strong');head.textContent='上次有未保存的工作';
      const note=document.createElement('p');note.textContent='可以继续编辑，也可以使用新的底模。不会自动覆盖当前模型。';
      const select=document.createElement('select');select.setAttribute('aria-label','未保存的副本');select.style.maxWidth='100%';
      for(const row of rows)select.add(new Option(row.saved+' · '+(row.view==='lower'?'精修脸型':'整套配方')+' · '+(row.kind==='draft'?'草稿':'未保存提交'),row.id));
      const go=document.createElement('button'),ignore=document.createElement('button');
      go.type=ignore.type='button';go.textContent='继续上次工作';ignore.textContent='忽略';
      const actions=document.createElement('div');actions.style.cssText='display:flex;gap:8px;margin-top:10px;';
      actions.append(go,ignore);box.append(head,note,select,actions);document.body.append(box);
      go.onclick=()=>{
        if(!window.HXManual.guardReplace())return;
        const row=rows.find(x=>x.id===select.value);navigating=true;
        location.assign(url('/'+row.view)+'&recover='+row.id);
      };
      ignore.onclick=async()=>{try{await dismiss(rows.map(x=>x.id));box.remove()}catch(e){status(e.message,true)}};
    }catch{}
  }
  offerRecovery();
})();
