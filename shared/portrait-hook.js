/* Ownership/field-focus adapter only. Rendering and cameras belong to portrait.js. */
;(() => {
 let syncing=false;
 function focus(items){
   for(const e of document.querySelectorAll('.hx-pulse'))e.classList.remove('hx-pulse');
   if(!items.length||!state?.ready)return;
   const q=items.find(x=>x.zone==='native')||items.find(x=>x.zone==='lash')||items[0];
   const spec=q.zone==='native'&&state.nativeControls.find(c=>c.id===q.key);
   const which=spec?(belongsBody(spec)||colorBody(spec)?'body':'face'):'face';
   const pane=spec?(colorBody(spec)?'bodyColor':belongsBody(spec)?'body':spec.tab==='色彩'?'faceColor':'nativeFace'):'all';
   if(editor!==which)setEditor(which);
   if(q.zone==='rim'||q.zone==='lash'){rimWidget.useTab(q.zone==='lash'?'ink':'shape');return;}
   if(tab!==pane)selectTab(pane);
   const row=[...document.querySelectorAll('[data-field]')].find(el=>el.dataset.field===q.key);
   if(row){row.classList.add('hx-pulse');$('items').scrollTop+=row.getBoundingClientRect().top-$('items').getBoundingClientRect().top-36;}
 }
 const file=el('input');file.type='file';file.hidden=true;file.accept='.json,application/json';document.body.append(file);
 $('open').textContent='载入 JSON';$('open').title='载入完整的绘相配方';
 let lease=null;
 $('open').onclick=()=>{
   if(busy||!HXShared.writable())return;
   const stamp=state?.stamp,epoch=HXShared.writerEpoch();
   lease={stamp,valid:()=>HXShared.writable()&&HXShared.writerEpoch()===epoch&&state?.stamp===stamp};
   file.click();
 };
 file.onchange=async()=>{
   const f=file.files[0],permit=lease;file.value='';lease=null;
   if(!f)return;
   if(!permit?.valid()){tell('工位或提交已改变，请重新选择 JSON。',true);return;}
   await manualLoad(f,permit);
 };
 HXShared.start({
   busy:()=>busy||syncing,ready:()=>!!state?.ready&&!busy&&!syncing&&$('face').dataset.drawnStamp===state.stamp&&!$('orbit').classList.contains('hx-view-pending'),
   displayed:()=>$('orbit').classList.contains('hx-view-pending')?null:$('face').dataset.drawnStamp||null,
   dirty:()=>!!(state?.ready&&delta()),stamp:()=>state?.stamp||null,
   label:q=>state?.nativeControls?.find(c=>c.id===q.key)?.label||state?.controls?.find(c=>c.id===q.key)?.name||q.key,
   async sync(s){
     // Body / face selection stays local to this page, including protected edits.
     syncing=true;
     try{const r=await api('state');if(r.ready)accept(r);}
     finally{syncing=false;}
   },
   redraw(){
     if(!state?.ready||busy||syncing)return;
     if(isBody()&&bodyError&&!bodyPending)loadBody();
     view.request();
   },focus
 });
})();
