/* Single-writer studio. The heartbeat is acknowledged only after the actual edited state reaches this page. */
(() => {
  const nativeFetch=window.fetch.bind(window);
  const page=crypto.randomUUID(),pageKey=window.HXPageKey;
  let hx=null,epoch=0,locked=true,ticket=0,attached=false,closed=false,prev='',lastWork='',message='';
  function node(t,cls,txt){const e=document.createElement(t);e.className=cls;if(txt)e.textContent=txt;return e;}
  const header=node('div','hx-live');header.id='hx-live';
  const mark=node('strong','hx-owner','正在同步'),text=node('div','hx-message','连接本角色的工位'),stamp=node('code','hx-rev','');
  const stream=node('div','hx-trace'),track=node('div','hx-track'),fill=node('div','hx-track-fill');track.append(fill);
  const endButton=node('button','hx-end','结束手调');
  endButton.type='button';endButton.hidden=true;
  async function terminal(s){
    if(closed)return;
    closed=true;lock(true);stream.hidden=true;endButton.hidden=true;header.classList.remove('hx-wait');
    mark.textContent='工位已结束';text.textContent='已保留最后一次应用的配方。此页已停止，可关闭标签页。再次调整请用手动入口。';
    stamp.textContent='提交 '+s.sequence+'　'+(s.stamp||'').slice(0,8);
    try{await nativeFetch('/pulse',{method:'POST',headers:{Authorization:'Bearer '+window.HXT,'Content-Type':'application/json'},
      body:JSON.stringify({page,pageKey,ended:true,epoch:s.epoch}),signal:AbortSignal.timeout(2400)});}catch{}
  }
  endButton.onclick=async()=>{
    if(locked||!hx||hx.busy()||hx.dirty()||document.querySelector('dialog[open]'))return;
    if(!window.confirm('结束当前手调并保留已应用的配方？正式交付不会改变。'))return;
    endButton.disabled=true;
    try{
      const r=await (await window.fetch('/api',{method:'POST',headers:{Authorization:'Bearer '+window.HXT,'Content-Type':'application/json'},
        body:JSON.stringify({op:'hx_end_manual',stamp:hx.stamp()})})).json();
      if(!r.ok)throw Error(r.error);
      await terminal(r.data);
    }catch(e){message=String(e.message);endButton.disabled=false;}
  };
  header.append(mark,text,stamp,endButton,track);document.body.prepend(header);document.body.append(stream);
  let inspecting=false;
  const localView='#face,#disp [data-mode],#angles [data-angle],#resetView,#bodyMode,#faceMode,.metricKey,.metricKey input';
  function lock(v,allowView=false){
    locked=v;inspecting=!!v&&allowView&&location.pathname==='/portrait';
    // Default-deny all trusted edits, including keyboard/programmatic input from browser UI;
    // native inert also excludes form fields from focus and the accessibility tree.
    document.body.inert=!!v&&!inspecting;
    for(const el of document.querySelectorAll('main>.controls,main>aside,header>#open,header>#save,header>#export,header nav>a,#compare'))
      el.inert=inspecting;
    document.body.classList.toggle('hx-locked',!!v);
    document.body.dataset.hxOwner=v?'ai':'manual';
  }
  lock(true);
  // Keyboard shortcuts registered by the original editor must respect the same lock.
  for(const ev of ['click','pointerdown','wheel','keydown','input','change','drop','paste']){
    window.addEventListener(ev,e=>{if(locked&&e.isTrusted&&!(inspecting&&e.target?.closest?.(localView))){e.stopImmediatePropagation();e.preventDefault();}},{capture:true,passive:false});
  }
  window.fetch=(url,init={})=>{
    if(url==='/api'){
      const h=new Headers(init.headers);
      h.set('X-HX-Page',page);h.set('X-HX-Epoch',String(epoch));h.set('X-HX-Key',pageKey);
      init={...init,headers:h};
    }
    return nativeFetch(url,init);
  };
  const opNames={huixiang_start:'载入 Base',huixiang_apply:'应用滑块',huixiang_rim:'调整眼眶',huixiang_lower_face:'保眼修脸',huixiang_style:'试验轮廓',huixiang_preview:'拍摄当前模型',huixiang_draft:'试算草稿',huixiang_finish:'检查体型定稿',huixiang_export:'导出当前素体',huixiang_save:'保存当前配方',huixiang_import:'载入已确认配方',huixiang_load:'重读配方'};
  function val(v){return typeof v==='number'?String(+v.toFixed(4)):String(v);}
  function trace(s){
    const a=s.requested.length?s.requested:s.changes;
    const k=s.sequence+'|'+s.busy+'|'+a.length+'|'+s.owner;
    if(k===prev)return;
    prev=k;stream.replaceChildren();stream.hidden=!a.length||s.owner!=='ai';
    if(stream.hidden)return;
    stream.append(node('div','hx-top',s.requested.length?'正在调整':'最近应用　'+a.length+' 项'));
    for(const q of a.slice(0,4)){
      const row=node('div','hx-step'),label=hx.label(q)||q.key;
      row.title=q.key;
      row.append(node('span','',label),node('b','',('before'in q?val(q.before)+' → ':'')+val(q.after)));
      stream.append(row);
    }
    if(a.length>4)stream.append(node('small','','另有 '+(a.length-4)+' 项，已记入本轮记录'));
  }
  function describe(s,editing){
    const auto=s.owner==='ai';const target=s.requested[0];
    mark.textContent=s.grant?'正在交接':auto?'AI 操作中 · 仅观看':locked?'正在同步':s.manualOnly?'手动副本 · 可编辑':'手动调整 · 可编辑';
    endButton.hidden=!s.manualOnly||auto;
    endButton.disabled=locked||editing||hx.busy()||!!s.busy;
    header.classList.toggle('hx-manual',!auto&&!s.grant);
    header.classList.toggle('hx-wait',!!s.busy||!s.synced);
    text.textContent=s.character+'　/　'+(s.busy?(opNames[s.busy]||s.busy)+(target?'　'+(hx.label(target)||target.key)+' → '+val(target.after):''):message||s.warning||(!s.synced?'正在载入当前提交':auto?'已同步到当前模型':editing?'有未应用草稿，请先应用或撤销':s.manualOnly?'应用后保存在手动副本，原交付保持不变。':'改完请应用。继续制作时由主控接回。'));
    stamp.textContent='提交 '+s.sequence+'　'+(s.stamp||'').slice(0,8);
    trace(s);
  }
  const headers={Authorization:'Bearer '+window.HXT,'Content-Type':'application/json'};
  let refresh=0,retry=0,updating=false,reconnectTimer=0,polling=false;
  function resume(){
    if(closed||!hx)return;
    hx.redraw?.();
    if(!polling){clearTimeout(reconnectTimer);tick();}
  }
  for(const ev of ['visibilitychange','pageshow','focus','online'])window.addEventListener(ev,resume);
  window.addEventListener('pagehide',ev=>{
    if(closed||ev.persisted||!attached)return;
    closed=true;
    nativeFetch('/pulse',{method:'POST',headers,keepalive:true,
      body:JSON.stringify({page,pageKey,leaving:true})}).catch(()=>{});
  });
  function pull(s){
    if(updating)return;
    updating=true;
    message='正在回读已提交的模型';
    // Keep acknowledging connectivity while state, body and atlas requests run.
    Promise.resolve().then(()=>hx.sync(s)).then(()=>{
      message='';prev='';retry=0;
    }).catch(e=>{
      retry=Date.now()+1500;message='读取提交失败，正在重试。'+e.message;
    }).finally(()=>{updating=false;});
  }
  async function tick(){
    if(closed||!hx||polling)return;
    polling=true;
    let failed=false;
    try{
      const bad=hx.dirty()||!!document.querySelector('dialog[open]');
      const body={page,pageKey,epoch,writable:!locked&&!document.body.inert,attach:!attached,
        watch:true,refresh,view:document.body.dataset.editor||'detail',hidden:document.hidden,
        stamp:hx.displayed?hx.displayed():hx.stamp(),ready:hx.ready()&&!updating,dirty:bad,editing:hx.busy()||updating,answer:ticket};
      const res=await nativeFetch('/pulse',{method:'POST',headers,body:JSON.stringify(body),signal:AbortSignal.timeout(6000)});
      const r=await res.json();
      if(closed)return;
      if(!r.ok||r.data.other){lock(true);mark.textContent='连接已挂起';text.textContent=r.error||'请使用最新打开的工位页面';closed=true;return;}
      const s=r.data;epoch=s.epoch;attached=true;
      if(s.owner==='closed'){await terminal(s);return;}
      ticket=s.grant||'';
      const mismatch=s.stamp!==hx.stamp(),force=s.refresh!==refresh;
      const ready=hx.ready()&&!updating&&!mismatch;
      lock(!!ticket||s.owner!=='manual'||!ready,!ticket&&s.owner==='ai'&&ready);
      describe(s,bad);
      // Never replace a manual draft or a dialog while recovering a page.
      if(!hx.busy()&&!updating&&!bad&&Date.now()>=retry&&(mismatch||force||retry)){
        refresh=s.refresh;
        pull(s);
      }else if(force&&bad){
        refresh=s.refresh;hx.redraw?.();
      }
      if(s.owner==='ai'&&ready&&!hx.busy()&&!updating){
        const fields=s.requested.length?s.requested:s.changes;
        const id=s.sequence+'|'+JSON.stringify(fields.slice(0,2));
        if(id!==lastWork){await hx.focus(fields,s);lastWork=id;}
      }
    }catch(e){
      if(closed)return;
      failed=true;lock(true);mark.textContent='服务未连接';text.textContent='暂时只读，正在重连。若后台已退出，请从手动入口恢复上次应用的配方。';
    }finally{
      polling=false;
      if(!closed){
        if(failed)reconnectTimer=setTimeout(tick,1200);
        else tick(); // The server paces successful polls and wakes them on changes.
      }
    }
  }
  window.HXShared={writable:()=>!locked&&!closed,writerEpoch:()=>epoch,start(v){hx=v;stream.hidden=true;tick();}};
})();
