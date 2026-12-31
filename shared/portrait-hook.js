;(() => {
 const c=el('canvas'),badge=el('span','已提交 · 全身形体'),button=el('button','全身','glass');
 c.id='liveBody';badge.id='liveBodyNote';button.id='liveBodyMode';c.hidden=badge.hidden=true;
 $('orbit').append(c,badge);$('disp').after(button);
 const bodyView=new HXView.View(c,o=>{badge.textContent='当前全身　'+Math.round(o.yaw)+'° · 已应用形体';});
 let bodyStamp='',full=false,syncing=false,bodyJob=0;
 async function showBody(on){
   if(!on){++bodyJob;c.hidden=badge.hidden=true;full=false;button.textContent='全身';button.classList.remove('selected');return;}
   if(!state?.ready)return;
   button.classList.add('selected');button.textContent='看脸';full=true;
   const rev=state.stamp;
   if(!c.hidden&&bodyStamp===rev)return;
   const n=++bodyJob;
   const data=await api('body',{stamp:rev});
   if(n!==bodyJob||!full||state.stamp!==rev)return;
   const model={Body:{v:data.v,t:data.t,rgb:[197,200,197]},Face:{v:state.mesh.Face.v,t:state.skin,rgb:[203,205,200]}};
   for(const id of ['PointedEars','Eye_L','Eye_R','Brows','Lashes']){
     if(state.mesh[id])model[id]={...state.mesh[id],double:true};
   }
   c.hidden=badge.hidden=false;
   const frame=HXView.frame([...data.v,...state.mesh.Face.v]);
   const ratio=Math.max(.1,c.clientWidth/Math.max(1,c.clientHeight));
   frame.extent*=Math.max(.77,Math.min(1,ratio**.48));
   bodyView.set(model,frame);bodyStamp=rev;c.dataset.stamp=rev;
 }
 button.onclick=()=>showBody(!full).catch(e=>tell(e.message,true));
 $('disp').addEventListener('click',()=>showBody(false));
 $('angles').addEventListener('click',ev=>{const b=ev.target.closest('[data-angle]');if(full&&b)bodyView.yaw(+b.dataset.angle);});
 $('tabs').addEventListener('click',ev=>{const b=ev.target.closest('[data-tab]');if(b)showBody(b.dataset.tab==='native').catch(e=>tell(e.message,true));});
 const old=accept;accept=(r)=>{old(r);if(full&&r?.ready&&!r.recipe.lowerFace)showBody(true).catch(e=>tell(e.message,true));};
 function focus(items,s){
    for(const e of document.querySelectorAll('.hx-pulse'))e.classList.remove('hx-pulse');
    if(!items.length||!state?.ready)return;
    let q=items.find(x=>x.zone==='native')||items[0];
    if(q.zone==='rim'||q.zone==='lash'){showBody(false);rimWidget.useTab();return;}
    selectTab(q.zone==='native'?'native':'all');
    const row=Array.from(document.querySelectorAll('[data-field]')).find(el=>el.dataset.field===q.key);
    if(row){row.classList.add('hx-pulse');$('items').scrollTop+=row.getBoundingClientRect().top-$('items').getBoundingClientRect().top-36;}
    return showBody(q.zone==='native');
 }
 HXShared.start({
   busy:()=>busy||syncing,ready:()=>!!state?.ready&&!busy&&!syncing,
   dirty:()=>!!(state?.ready&&delta()),stamp:()=>state?.stamp||null,
   label:q=>state?.nativeControls?.find(c=>c.id===q.key)?.label||state?.controls?.find(c=>c.id===q.key)?.name||q.key,
   async sync(s){
     if(s.detail){detailExit=true;location.replace('/lower?token='+encodeURIComponent(window.HXT));return;}
     syncing=true;
     try{const r=await api('state');if(r.ready)accept(r);}
     finally{syncing=false;}
   },focus
 });
})();
