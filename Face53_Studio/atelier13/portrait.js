'use strict'
const $=id=>document.getElementById(id), $all=s=>[...document.querySelectorAll(s)]
const el=(tag,text,cl)=>{const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cl)x.className=cl;return x}
const angles=[-90,-60,-35,0,35,60,90],angle=a=>a>0?'+'+a+'°':a+'°'
let state=null, draft={},raw={},native={},tab='basic',busy=false,compare=false,mode='live',current=null,orbit=null,
 seq=0,timer=0,toastTimer=0,undo=[],redo=[],lastDir='',faceFrame,marker=null
let socketCam=false;
const standalone=!!window.HXManual;
const modernView=standalone||!!window.HXShared; // presentation capability, NOT permission to edit
let editor=modernView&&new URLSearchParams(location.search).get('view')!=='face'?'body':'face';
let bodyData=null,bodyFrame=null,bodyRequest=0,bodyPending='',bodyError='',faceTab='basic',bodyTab='body';
const cameras={};
let faceMode='live',bodyMode='live';
let nativeVisual=null,previewOrbit=null,previewEpoch=0,previewSerial=0,previewShown=0,previewPending=null,previewRunning=false,previewTimer=0,previewError='',previewMaterial='';
let committedMaterial='',shadeError='';
let autoTimer=0,autoPromise=null,autoError='',editRevision=0,autoPaused=false,holdVisual=false,waitForNewVisual=false;
const sliderPointers=new Set();
const waitDrag=()=>new Promise(resolve=>{
 const poll=()=>sliderPointers.size?setTimeout(poll,35):resolve();poll()
});
function scheduleAuto(delay=620){
 if(!standalone||layerLocked())return;
 clearTimeout(autoTimer);autoTimer=0;
 if(autoPaused||autoError||!delta())return;
 autoTimer=setTimeout(()=>{if(sliderPointers.size)scheduleAuto(250);else startAuto()},delay);
}
function maybePresent(){
 if(holdVisual){
   if(waitForNewVisual&&nativeVisual?.stamp!==state?.stamp)return;
   if(isBody()&&bodyData?.stamp!==state?.stamp&&!nativeVisual?.mesh.Body)return;
   if(mode==='live'&&!orbit&&!previewOrbit)return;
   holdVisual=false;
 }
 present();
}
function startAuto(){
 clearTimeout(autoTimer);autoTimer=0;
 if(autoPromise)return autoPromise;
 if(!state?.ready||!delta()||layerLocked()||autoPaused||busy||autoError)return Promise.resolve(!delta());
 const stamp=state.stamp,sentRevision=editRevision,values=norm(draft),keys=changed(native,state.native),requestNative=Object.fromEntries(keys.map(k=>[k,native[k]])),lashes=rimWidget.current();
 autoPromise=(async()=>{
  try{
   const rr=await api('apply',{stamp,values,lashes,native:requestNative});
   await waitDrag();
   if(state?.stamp!==stamp)throw Error('当前模型已被其他操作更新。');
   const newer=editRevision!==sentRevision;
   // An acknowledgement is NOT a new workbench. Keep the live rail, its controls,
   // and any edits made while the exact solve was in flight.
   holdVisual=true;waitForNewVisual=newer;
   accept(rr,false,{newer});
   if(newer){if(delta())queueNative();else waitForNewVisual=false;}
   update();maybePresent();return true;
  }catch(e){
   autoError=e.message;holdVisual=false;waitForNewVisual=false;
   tell('自动应用未完成，调整或撤销后会重试。'+e.message,true);update();return false;
  }finally{
   autoPromise=null;update();
   if(!autoError&&delta()&&!autoPaused)scheduleAuto(160);
  }
 })();
 update();
 return autoPromise
}
async function settleAuto(){
 if(!standalone)return !delta();
 clearTimeout(autoTimer);autoTimer=0;
 await waitDrag();
 while(autoPromise||delta()){
   if(autoError){tell('当前调整未通过精确应用，请修改或撤销后重试。'+autoError,true);return false;}
   if(autoPromise){if(!await autoPromise)return false;}
   else if(!await startAuto())return false;
 }
 return true
}
async function replaceAfterAuto(){
 autoPaused=true;clearTimeout(autoTimer);autoTimer=0;
 if(autoPromise)await autoPromise;
 autoPaused=false;autoError='';
}
const materialKey=(n)=>JSON.stringify((state?.nativeControls||[]).filter(c=>c.tab==='色彩'||['Bust.Shade','CustomizeEyeDark','CustomizeYaeba'].includes(c.id)).map(c=>n[c.id]));
function cancelNative(clear=true){
 ++previewEpoch;previewPending=null;clearTimeout(previewTimer);previewTimer=0;
 if(clear){nativeVisual=null;previewOrbit=null;previewMaterial='';previewError='';view.o.aa=undefined;}
}
function queueNative(){
 const r={stamp:state.stamp,epoch:previewEpoch,serial:++previewSerial,native:{...native},values:norm(draft)};
 previewPending=r;previewError='';
 if(!previewRunning&&!previewTimer)previewTimer=setTimeout(drainNative,18);
}
async function drainNative(){
 previewTimer=0;if(previewRunning||!previewPending)return;
 const r=previewPending;previewPending=null;previewRunning=true;
 const key=materialKey(r.native),needs=key!==committedMaterial&&key!==previewMaterial;
 try{
  const result=await api('native_preview',{stamp:r.stamp,native:r.native,values:r.values,material:needs,known:HXOrbit.knownTextures()});
  if(r.epoch!==previewEpoch||r.stamp!==state?.stamp||busy||r.serial<=previewShown)return;
  let mat=key===committedMaterial?null:previewOrbit;
  if(result.surface)mat=await HXOrbit.setup(state,result.surface);
  if(r.epoch!==previewEpoch||r.stamp!==state?.stamp||busy||r.serial<=previewShown)return;
  nativeVisual=result;previewMaterial=key;previewOrbit=mat;previewShown=r.serial;previewError='';
  current=result.mesh.Face.v;delete trialMeshes.draft;
  if(guideEnabled&&!changed(r.native,state.native).length)requestGuides();
  if(view.meshes.Body)view.o.aa=1.0;
  maybePresent();redrawSide();update();
 }catch(e){
  if(r.epoch===previewEpoch&&r.stamp===state?.stamp&&!busy){
   previewError=e.message;update();
  }
 }finally{
  previewRunning=false;
  if(previewPending)previewTimer=setTimeout(drainNative,12);
  else if(nativeVisual&&view.o.aa!==undefined){view.o.aa=undefined;view.request()}
 }
}
function actualMesh(){
 const m={...state.mesh};
 if(nativeVisual?.stamp===state.stamp){
   for(const [name,data] of Object.entries(nativeVisual.mesh))if(m[name])m[name]={...m[name],v:data.v};
 }
 return m
}
function frameCurrent(){
 if(!state?.ready){view.reset();return}
 if(isBody()&&bodyData){const v=nativeVisual?.mesh.Body?.v||bodyData.v;bodyFrame=HXView.frame([...v,...actualMesh().Face.v])}
 else faceFrame=HXView.frame(actualMesh().Face.v);
 view.reset();present();
}
const bodyTabs=['body','bodyColor','edited'],faceTabs=['basic','nativeFace','rim','all','pair','faceColor','edited'];
const layerLocked=()=>standalone&&!!state?.recipe?.lowerFace;
const isBody=()=>modernView&&editor==='body';
const nativeDefault=c=>c.toggle?!!c.initial:c.initial;
const belongsBody=c=>['体型','胸型'].includes(c.tab);
const colorBody=c=>c.tab==='色彩'&&c.group==='肌肤';
async function loadBody(){
 if(!isBody()||!state?.ready||bodyData?.stamp===state.stamp||bodyPending===state.stamp)return;
 const stamp=state.stamp,request=++bodyRequest;bodyError='';bodyPending=stamp;
 try{
  const b=await api('body',{stamp});
  if(request!==bodyRequest||state?.stamp!==b.stamp)return;
  bodyData=b;if(!bodyFrame)bodyFrame=HXView.frame([...b.v,...state.mesh.Face.v]);
  if(isBody()){maybePresent();update();}
 }catch(e){if(request===bodyRequest){bodyError=e.message;update()}}
 finally{if(request===bodyRequest)bodyPending=''}
}
function setEditor(to,first=false){
 if(!modernView||(!first&&to===editor)||busy)return;
 if(!first){
  cameras[editor]={yaw:view.o.yaw,pitch:view.o.pitch,zoom:view.o.zoom,dx:view.o.dx,dy:view.o.dy};
  if(editor==='body'){bodyTab=tab;bodyMode=mode}else{faceTab=tab;faceMode=mode}
 }
 editor=to;
 // Do not inherit an off-screen base frame measured before a height change.
 // Already-visited views deliberately keep their own orbit/pan/zoom.
 if(state?.ready&&!cameras[editor]){
   if(editor==='face')faceFrame=HXView.frame(actualMesh().Face.v);
   else bodyFrame=bodyData?.stamp===state.stamp?HXView.frame([...bodyData.v,...actualMesh().Face.v]):null;
 }
 document.body.dataset.editor=editor;
 document.title=isBody()?'绘相 · 体型':'绘相 · 修脸';
 $('legacyMode').hidden=$('detailLink').hidden=true;
 $('mainTabs').hidden=false;
 $('bodyMode').setAttribute('aria-pressed',String(isBody()));$('faceMode').setAttribute('aria-pressed',String(!isBody()));
 $('specialFace').hidden=isBody();
 $('modeTitle').textContent=isBody()?'体型调整':'修脸与五官';
 $('modeIntro').hidden=false;
 for(const b of $all('#tabs [data-tab]'))b.hidden=!(isBody()?bodyTabs:faceTabs).includes(b.dataset.tab);
 const url=new URL(location.href);url.searchParams.set('view',editor);history.replaceState(null,'',url);
 if(isBody()){
  modeSet(bodyMode);selectTab(bodyTab);loadBody();
 }else{
  modeSet(faceMode);selectTab(faceTab);
 }
 view.reset();if(cameras[editor])Object.assign(view.o,cameras[editor]);
 if(state?.ready)present();
 update();
}
let guideEnabled=false,guideVersion=0,trialMeshes={},guideFails=0,guideQueue=false,waitingGuide=null;
const previewHide=['Eye_L','Eye_R','Brows','Lashes','DarkCircle'];
function resetGuides(){
 ++guideVersion;trialMeshes={};waitingGuide=null;guideFails=0
}
function trialLabel(){
 $('guides').disabled=busy||!state?.ready;
 $('guides').setAttribute('aria-pressed',String(guideEnabled));
 $('guides').querySelector('span').textContent=guideEnabled?'试戴中 · 显示原装':'试戴眉眼';
 $('guideInfo').hidden=!guideEnabled
}
function adorn(geo){
 if(!guideEnabled)return geo;
 const id=compare?'seed':current?'draft':'stage',part=trialMeshes[id];
 if(!part)return geo;
 if(tab==='rim'&&!$('lashStudio').hidden&&!$('rimInk').hidden&&!compare&&part.Study_Lashes){
    const m=part.Study_Lashes;
    const ink=mode==='live'?m:{v:m.v,t:m.t,double:true};
    if($('lashIsolate').checked)return {Study_Lashes:ink};
    if(mode==='wire'||mode==='gray'){
       for(const k of previewHide)delete geo[k];
       geo.Study_Lashes=ink;return geo
    }
 }
 if(part.Study_Lids)tintTestLids(geo.Face,part.Study_Lids,state.roles);
 if(rimWidget.onlyLashes()&&part.Study_Lashes&&!compare){
   delete geo.Lashes;geo.Study_Lashes=part.Study_Lashes;
   if(part.Study_Lids)geo.Study_Lids=part.Study_Lids;
   return geo
 }
 for(const key of previewHide)delete geo[key];
 for(const [tag,mesh] of Object.entries(part))geo[tag]=mesh;
 return geo
}
function requestGuides(){
 if(!guideEnabled||!state?.ready)return;
 const id=compare?'seed':current?'draft':'stage';
 const task={version:++guideVersion,stamp:state.stamp,id,before:compare,lashes:rimWidget.current(),closure:rimWidget.closure()};
 if(id==='draft')task.values=norm(draft);
 if(id!=='draft'&&trialMeshes[id]){present();return}
 waitingGuide=task;
 if(!guideQueue)runGuides()
}
async function runGuides(){
 guideQueue=true;
 while(waitingGuide&&guideEnabled){
  const task=waitingGuide;waitingGuide=null;
  try{
   const req={stamp:task.stamp,before:task.before,lashes:task.lashes};
   if(task.closure&&!task.before)req.closure=task.closure;
   if(task.values)req.values=task.values;
   const data=await api('trial',req);
   if(data.stamp!==state.stamp||task.version!==guideVersion||!guideEnabled)continue;
   for(const m of Object.values(data.parts))m.double=true;
   trialMeshes[task.id]=data.parts;guideFails=0;
   if(!task.before)rimWidget.lashChart(data.lashChart||null);
   present();
   $('guideInfo').textContent='试戴件跟随眼眶。可编辑款支持隔离睫片与线框。设置随配方保存，源件单独导出。'
  }catch(e){
   if(task.version!==guideVersion)continue;
   delete trialMeshes[task.id];present();
   $('guideInfo').textContent='这个角度或组合无法试戴，已显示原装。'+e.message;
   if(guideFails++===0)tell('眉眼试戴失败，已保留原生显示。',true)
  }
 }
 guideQueue=false
}
$('guides').onclick=()=>{
 if(busy||!state?.ready)return;
 guideEnabled=!guideEnabled;resetGuides();
 if(guideEnabled)$('guideInfo').textContent='按当前眶缘生成试戴件…';
 modeSet('live');requestGuides();present();update()
}

const limits={'lid.lowerHeight':[-.75,1],'rim.lower.25.depth':[-1,.75],'eye.growth':[-.5,.5],'curve.lower.88.z':[-1,.5],'corner.outer.y':[-.75,1]}
let presentedStamp=null;
const view=new HXView.View($('face'),o=>{
 $('face').dataset.drawnStamp=presentedStamp||'';
 $('angle').textContent=angle(Math.round(o.yaw))+'　俯仰 '+angle(Math.round(o.pitch))+'　'+o.zoom.toFixed(1)+'×'
 $all('#angles button').forEach(b=>b.classList.toggle('on',+b.dataset.angle===Math.round(o.yaw)&&Math.abs(o.pitch)<.5))
})
function tell(s,error=false){
 $('toast').dataset.kind=error?'error':'notice';$('toast').textContent=s;$('toast').hidden=false;$('toast').style.background=error?'#873e28':'#173f36'
 clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,error?8300:3800)
}
function message(s,path='',isError=false){
 $('message').dataset.kind=isError?'error':'notice'
 $('message').textContent=s;lastDir=path;$('copy').hidden=!path
}
function clearTransientError(){
 if($('message').dataset.kind==='error')message('')
 if($('toast').dataset.kind==='error'){clearTimeout(toastTimer);$('toast').hidden=true}
}
async function api(op,args={}){
 const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+window.HXT},
  body:JSON.stringify({op:'hx_'+op,...args})})
 let r=await res.json()
 if(!res.ok||!r.ok)throw Error(r.error||'本机服务异常')
 return r.data
}
function norm(obj){return Object.fromEntries(Object.entries(obj).filter(([,v])=>v!==0))}
const changed=(a,b)=>[...new Set([...Object.keys(a),...Object.keys(b)])].filter(k=>(a[k]??0)!==(b[k]??0))
function delta(){
 const base=state?.recipe?.values||{}
 return changed(base,draft).length+changed(state?.native||{},native).length+rimWidget.modified()
}
function update(){
 const ready=state?.ready, count=delta(), isNative=!!changed(state?.native||{},native).length,locked=layerLocked()
 if(ready && window.HXManual)HXManual.note(count?{view:'portrait',base:state.recipe,draft:{values:draft,native,eye:rimWidget.saved(),editor}}:null)
 $('ready').textContent=busy?'正在处理':!ready?'尚未载入':count?'未应用草稿':'本机已验证'
 $('ready').style.color=count?'var(--rust)':''
 $('edited').textContent=(!count?'已同步':(count-rimWidget.modified())+' 项'+(rimWidget.modified()?' + 睫片':'')+'待应用')
 $('todo').textContent=!ready?'请先载入基座。':isNative?'原生改动要重建基座。请应用后观察实际外形。':
 count?'当前为形体预演。应用后会校正面壳及眉眼、耳朵和口腔。':'当前显示已提交的几何。可继续调整或导出。'
 $('note').textContent=compare?'本次普通基座':count?(isNative?'原生改动待重建':'定型预演 · 附件近似'):mode==='live'?'实际提交 · 快速着色':'实际提交 · 素面'
 $all('.commit').forEach(b=>b.disabled=busy||!ready||count>0)
 $('lashFile').disabled=busy||!ready||count>0||!state?.recipe?.lashGuide;
 $('lashFile').title=count?'请先检查并应用':!state?.recipe?.lashGuide?'请选择一款睫毛并应用':'另存当前中立睫片和参考头模';
 if(count||$('lashResult').dataset.stamp!==state?.stamp)$('lashResult').hidden=true;
 $('open').disabled=busy;$('apply').disabled=busy||!ready||!count
 $('undo').disabled=busy||!undo.length;$('redo').disabled=busy||!redo.length
 $('discard').disabled=busy||!count;$('zero').disabled=busy||(!Object.keys(norm(draft)).length&&!rimWidget.current())
 $('compare').disabled=busy||!ready;$('half').disabled=busy
 $('items').inert=busy;syncDesign();trialLabel();rimWidget.sync();
 if(modernView){
   $('bodyMode').disabled=$('faceMode').disabled=busy;
   $('applyQuick').hidden=standalone;$('apply').hidden=standalone;
   const resetGroup=isBody()?(tab==='bodyColor'?colorBody:belongsBody):null;
   $('zero').textContent=resetGroup?(tab==='bodyColor'?'肤色默认':'体型默认'):'定型归零';
   if(resetGroup)$('zero').disabled=busy||!ready||!state.nativeControls.some(c=>resetGroup(c)&&native[c.id]!==nativeDefault(c));
   $('modeIntro').textContent=locked?'已应用保眼修形，当前体型和基础五官只读。进入「修脸 → 保眼修脸」先保存配方，再整层归零并等待自动更新，方可重调。':
      isBody()?'调整身高、比例、四肢、胸型与肤色，滑动后即时预演，停手后自动精确更新。':'基础五官、面部定型、眼眶与睫片。最后可进入「保眼修脸」固定眉眼后精修。';
   for(const b of $all('#items input,#items button'))b.disabled=locked;
   $('rimBench').inert=locked||$('rimBench').inert;
   for(const el of $all('.faceGuide > *'))if(el.id!=='specialFace')el.inert=locked;
   if(locked){
     $('apply').disabled=$('half').disabled=$('undo').disabled=$('redo').disabled=$('discard').disabled=$('zero').disabled=$('fitReview').disabled=true;
     $('export').textContent='原样导出';
     $('todo').textContent='已固定保护基准；体型和基础五官仅供查看。保存和原样导出保留当前精修。';
   }else $('export').textContent='导出 FBX';
   $('applyQuick').disabled=$('apply').disabled;$('save').disabled=busy||!ready;
   if($('newModel'))$('newModel').disabled=busy;
   for(const b of $all('#tabs [data-tab]'))b.disabled=busy;
   if(autoError)$('note').textContent='自动应用失败 · '+autoError;
   else if(previewError)$('note').textContent='预演未完成：'+previewError;
   else if(count)$('note').textContent=(nativeVisual?'实时形变':'正在计算形变…')+(autoPromise?' · 后台精确更新中':previewPending||previewRunning?' · 更新中':' · 待自动核对');
   else if(isBody())$('note').textContent=bodyError?'全身预览读取失败：'+bodyError:!ready||bodyData?.stamp!==state?.stamp?'正在读取全身…':mode==='live'?(orbit?'原生材质 · 全身实时着色':'正在读取原生材质…'):'已应用全身 · 几何预览';
   $('hint').textContent='中键旋转 · Shift+中键平移 · 滚轮/Ctrl+中键缩放 · Home 重置';
   $('todo').textContent=locked?$('todo').textContent:!ready?'请先等待底模载入。':count?(autoError?'自动精确应用未通过。请修改参数或撤销，当前草稿保留。':autoPromise?'后台正在生成并验证精确网格，仍可继续拖动。':'模型已实时预演，停手后自动精确验证。'):'当前模型已验证，可继续修改或保存。';
   $('ready').textContent=busy?'正在处理':autoError?'待修正':autoPromise?'后台应用中':count?'自动更新中':'已同步';
   if(!standalone){
     $('modeIntro').textContent=isBody()?'查看全身体型、胸型与肤色。接管后可调整，检查并应用后提交。':'查看五官、眼眶与脸型。接管后的草稿需检查并应用。';
     $('ready').textContent=busy?'正在处理':!ready?'载入中':count?'未应用草稿':'已同步';
     $('todo').textContent=count?'当前为草稿。接管界面仍须检查并应用。':'当前显示已提交的模型。';
     if(count)$('note').textContent='联机草稿 · 应用后同步原生形体';
     $('applyQuick').disabled=$('apply').disabled=busy||!ready||!count;
   }
   for(const id of ['save','export'])$(id).disabled=busy||!ready||(!standalone&&count>0);
 }
 if(modernView&&!count&&state?.ready){
   if(mode==='live'&&!orbit) $('note').textContent=bodyError||shadeError||'正在读取原生材质…';
   else if(isBody()&&!bodyError && bodyData?.stamp===state.stamp)$('note').textContent='全身 · '+({live:'原生材质',gray:'形体',wire:'线框'}[mode]||'');
 }
 if(socketCam)$('note').textContent+=' · 眼眶开口'
 const chestPose=(count&&nativeVisual?.stamp===state?.stamp)?nativeVisual.chestPose:state?.health?.chestPose;
 if(isBody()&&chestPose?.limited)$('note').textContent+=' · 极端组合保护：实际胸骨幅度 '+Math.round(chestPose.gain*100)+'%';
 if(!isBody()&&guideEnabled&&mode==='live')$('note').textContent+=' · 眉眼试戴'
 for(const b of $all('#disp button,#angles button'))b.disabled=busy||!ready
}
async function run(label,task){
 if(busy)return
 clearTransientError();busy=true;seq++;clearTimeout(timer);if(standalone)cancelNative(false);$('what').textContent=label;$('wait').hidden=false;update()
 try{return await task()}
 catch(e){tell(e.message,true);message(e.message,'',true);if(delta())$('half').hidden=false}
 finally{busy=false;$('wait').hidden=true;update();if(standalone&&state?.ready&&delta()&&!layerLocked())preview()}
}
function modeSet(tag){
 socketCam=tag==='socket';
 if(isBody()&&!['live','gray','wire'].includes(tag))tag='live';
 if(tag==='live'&&shadeError&&state?.ready&&!orbit){shadeError='';requestSurface(state)}
 mode=tag;$all('#disp button').forEach(b=>b.classList.toggle('on',b.dataset.mode===tag))
 $('hint').textContent=tag==='heat'?'蓝灰为低响应　橙红为高响应　双击复位':'拖动旋转　滚轮缩放　Shift 拖动平移　双击复位'
 view.o.wire=tag==='wire';view.o.clay=tag==='gray'||tag==='wire'||tag==='socket';
 update()
}
function present(){
 if(!state?.ready||holdVisual)return
 const base=state.baseline,actual=standalone?actualMesh():state.mesh
 const visual=nativeVisual?.stamp===state.stamp?nativeVisual:null;
 const shader=visual&&previewOrbit?previewOrbit:orbit;
 // A pending shader is not a clay material. Never display geometry painted in
 // another mode/stamp under the selected shading button.
 const waiting=modernView && ((mode==='live'&&!shader)||(isBody()&&bodyData?.stamp!==state.stamp&&!(visual?.mesh.Body&&bodyData?.t)));
 $('orbit').classList.toggle('hx-view-pending',!!waiting);
 if(waiting){presentedStamp=null;if(isBody())loadBody();return;}
 presentedStamp=state.stamp;
 if(isBody()){
   if(bodyData?.stamp!==state.stamp&&!(visual?.mesh.Body&&bodyData?.t)){loadBody();return;}
   const b={v:visual?.mesh.Body?.v||bodyData.v,t:bodyData.t};
   view.o.ao=false;view.o.wire=mode==='wire';
   if(mode==='live'&&shader){
     view.set(shader({...actual,Body:b},visual?null:current),bodyFrame);return;
   }
   const g={Body:{...b,rgb:[197,200,197]},Face:{v:current||actual.Face.v,t:state.skin,rgb:[203,205,200]}};
   for(const k of ['PointedEars','Eye_L','Eye_R','DarkCircle','Brows','Lashes','Fangs'])if(actual[k]&&(!visual||visual.visible.includes(k)))g[k]={...actual[k],double:true};
   view.set(g,bodyFrame);return;
 }
 const v=compare?base.Face.v:(current||actual.Face.v)
 if(!v)return
 rimWidget.draw()
 view.o.ao=mode!=='live'
 if(mode==='live'&&(compare?orbit:shader)){
   const draw=compare?orbit:shader;
   view.set(adorn(draw(compare?base:actual,compare||visual?null:current)),faceFrame)
   return
 }
 const geo={Face:{v,t:state.skin},PointedEars:{...(compare?base.PointedEars:actual.PointedEars),double:true}}
 if(mode==='socket'||(current&&!compare&&!visual))delete geo.PointedEars
 if(standalone&&visual&&mode!=='socket'&&mode!=='heat'){
   for(const k of ['Eye_L','Eye_R','Brows','Lashes','DarkCircle','Fangs'])
      if(actual[k]&&visual.visible.includes(k))geo[k]={...actual[k],double:true};
 }
 if(mode==='heat'&&!compare){
   const q=base.Face.v,amp=new Float32Array(v.length/3)
   for(let i=0;i<v.length;i+=3)amp[i/3]=Math.hypot(q[i]-v[i],q[i+1]-v[i+1],q[i+2]-v[i+2])
   const peak=Math.max(...amp)
   geo.Face.value=amp.map(n=>n/Math.max(peak,.001))
   $('hint').textContent='相对普通基座　蓝灰 0 mm　→　橙红 '+peak.toFixed(3)+' mm'
 }
 const overlay=tab==='rim'&&!$('lashStudio').hidden&&!$('rimInk').hidden&&(mode==='gray'||mode==='wire');
 view.set(overlay?adorn(geo):geo,faceFrame)
}
function dataList(){
 if(modernView){
   const n=state.nativeControls.map(c=>({...c,isNative:true,name:c.label,description:c.group+'，从低到高为 '+c.low+' → '+c.high+'。'}));
   if(tab==='body')return n.filter(belongsBody);
   if(tab==='bodyColor')return n.filter(colorBody);
   if(tab==='nativeFace')return n.filter(c=>c.tab==='脸部');
   if(tab==='faceColor')return n.filter(c=>c.tab==='色彩'&&!colorBody(c));
   if(tab==='edited'){
     const edited=n.filter(c=>native[c.id]!==nativeDefault(c));
     return isBody()?edited.filter(c=>belongsBody(c)||colorBody(c)):
       [...state.controls.filter(c=>draft[c.id]||state.recipe.values[c.id]),...edited.filter(c=>!belongsBody(c)&&!colorBody(c))];
   }
 }
 if(tab==='native')return state.nativeControls.map(c=>({...c,isNative:true,name:c.label,tab:c.tab,description:c.group+'，从低到高为 '+c.low+' → '+c.high+'。'}))
 if(tab==='basic')return state.controls.filter(c=>c.primary)
 if(tab==='pair')return state.controls.filter(c=>c.id.startsWith('balance.'))
 if(tab==='edited')return [...state.controls.filter(c=>draft[c.id]||state.recipe.values[c.id]),...state.nativeControls.filter(c=>state.native[c.id]!==native[c.id]).map(c=>({...c,isNative:true,name:c.label,description:c.group}))]
 return state.controls
}
function selectTab(k,background=false){
 tab=k;$all('#tabs button').forEach(b=>b.classList.toggle('on',b.dataset.tab===tab));
 if(!background)$('search').value=''
 if(!state?.ready)return
 rimWidget.sync();if(tab==='rim')return
 const list=dataList(),group=$('group'),groups=[...new Set(list.map(c=>c.tab))],which=background?group.value:'';
 if(JSON.stringify([...group.options].map(o=>o.value))!==JSON.stringify(['',...groups]))
   group.replaceChildren(new Option('所有部位',''),...groups.map(k=>new Option(k,k)));
 group.value=groups.includes(which)?which:'';
 items(background,background);if(modernView)update()
}
function draftStep(){
 return {draft:{...draft},native:{...native},styling:JSON.parse(JSON.stringify(selectedStyles)),family:selectedFamily,eyeSettings:rimWidget.saved(),notice:[$('desc').textContent,$('focus').textContent]}
}
function remember(){
 undo.push(draftStep())
 if(undo.length>80)undo.shift()
 redo=[]
}
function historyStep(from,to){
 if(from.length===0||busy)return
 to.push(draftStep())
 let x=from.pop();draft=x.draft;native=x.native;marker=null;groupDrag=null
 selectedStyles=x.styling;selectedFamily=x.family;rimWidget.restore(x.eyeSettings);syncDesign();refresh()
 $('desc').textContent=x.notice[0];$('focus').textContent=x.notice[1]
}
function explain(c){
 $('desc').textContent=c.name+'　'+c.description
 $('focus').textContent=c.id
 if(limits[c.id])$('desc').textContent+='　单轴建议 '+limits[c.id].join(' 至 ')+'，组合时可扩至完整范围。'
}
function editPair(multiplier){
 if(busy||!state?.ready)return
 const keys=state.controls.map(c=>c.id).filter(k=>k.startsWith('balance.')&&draft[k])
 if(!keys.length)return
 remember()
 for(const key of keys){
   if(multiplier===0)delete draft[key]
   else draft[key]*=multiplier
 }
 refresh()
}
function lookEyes(){
 if(busy||!state?.ready)return
 const m=state.mesh,face=$('face')
 const frame=HXView.frame([...m.Eye_L.v,...m.Eye_R.v])
 const unit=Math.min(face.clientWidth,face.clientHeight)
 const scale=Math.min(.86*face.clientWidth,.90*face.clientHeight)/frame.extent
 const zoom=Math.max(1,Math.min(5.,scale*faceFrame.extent/Math.max(1,unit)))
 const f=unit*zoom/faceFrame.extent
 Object.assign(view.o,{yaw:0,pitch:0,zoom,dx:(faceFrame.center[0]-frame.center[0])*f,dy:(frame.center[2]-faceFrame.center[2])*f})
 present();view.request()
}
function eyePanel(){
 const b=el('div',null,'pairBox'),note=el('div','按正面画面区分左右。负值反向，零位保留原来的双眼比例。','pairNote')
 b.append(note)
 const strip=el('div',null,'pairActions')
 for(const [id,label,act] of [['pairZoom','眼部近景',lookEyes],['pairSwap','反转左右',()=>editPair(-1)],['pairZero','清除差异',()=>editPair(0)]]){
  const x=el('button',label);x.id=id;x.onclick=act;strip.append(x)
 }
 b.append(strip)
 return b
}
function removeGroup(key){
 rimWidget.manual(key);
 for(const f of Object.keys(selectedStyles)){
   if(!selectedStyles[f].managed.includes(key))continue;
   delete selectedStyles[f];if(f===selectedFamily)selectedFamily=Object.keys(selectedStyles).at(-1)||null
 }
 syncDesign()
}
let railLayout='',railPaint=[];
function items(preserve=false,background=false){
 if(tab==='rim'){rimWidget.sync();return}
 if(!state?.ready)return
 let list=dataList(),key=$('search').value.trim().toLowerCase(),grp=$('group').value
 if(key&&tab==='basic')list=state.controls
 list=list.filter(c=>(!grp||c.tab===grp)&&(!key||(c.name+' '+c.tab+' '+c.id).toLowerCase().includes(key)))
 const box=$('items'),was=box.scrollTop;
 const layout=JSON.stringify([editor,tab,list.map(c=>[c.id,c.name,c.tab,c.min,c.max,c.initial,c.toggle])]);
 if(preserve&&layout===railLayout){
   for(const paint of railPaint)paint(background);
   return;
 }
 const active=box.contains(document.activeElement)?document.activeElement:null;
 const focusKey=active?.closest('[data-field]')?.dataset.field,role=active?.type,editText=active?.value;
 box.replaceChildren();railLayout=layout;railPaint=[];

 $('count').textContent=list.length+' 项'
 if(!list.length)box.append(el('p',tab==='edited'?'尚无改动。':'此分区没有符合条件的控制。','muted'))
 if(tab==='native')box.append(el('p','在此调整身高、胸型、四肢、基础五官与颜色。点击「应用」后才会重建实际形体。联机模式可用「全身」查看。','muted'))
 if(tab==='pair')box.append(eyePanel())
 const order=new Set(list.map(c=>c.tab))
 for(const part of order){
  box.append(el('div',part,'cat'))
  for(const c of list.filter(v=>v.tab===part)){
   let key=c.id,rawNative=!!c.isNative,values=()=>rawNative?native:draft
   const val=()=>values()[key]??0
   let init=rawNative?c.initial:0,lo=rawNative?c.min:-1,hi=rawNative?c.max:1
   let line=el('div',null,'control'),head=el('div',null,'t'),title=el('label',c.name)
   let slider=el('input'),num=el('input'),reset=el('button','↺')
   reset.title='恢复此项默认值';reset.setAttribute('aria-label','重置'+c.name)
   head.append(title);if(c.added&&tab!=='pair')head.append(el('small','新增'))
   title.title=c.description;title.htmlFor=slider.id='field-'+c.id
   line.dataset.field=c.id;line.onpointerenter=line.onfocusin=()=>explain(c)
   if(c.toggle){
    slider.type='checkbox';slider.checked=!!val();head.append(slider,reset);line.append(head)
    railPaint.push(()=>{slider.checked=!!val()});
    slider.onchange=()=>{explain(c);remember();values()[key]=slider.checked;preview()}
   }else{
    const minStep=rawNative?1:.001
    for(let v of [slider,num]){v.min=lo;v.max=hi;v.step=minStep;v.setAttribute('aria-label',c.name+(v===num?'数值':''))}
    let span=limits[key]
    if(span){slider.min=Math.min(val(),span[0]);slider.max=Math.max(val(),span[1]);num.title='数字框可输入完整范围，组合需复核。'}
    slider.type='range';num.type='number';num.className='number'
    function paint(keepTyping=false){
      let n=Number(val());if(!keepTyping||document.activeElement!==num)num.value=rawNative?n:Number(n.toFixed(4));slider.value=n
      if(span){slider.min=Math.min(+slider.min,n);slider.max=Math.max(+slider.max,n);slider.value=n}
      let a=100*(n-slider.min)/(slider.max-slider.min),b=100*(init-slider.min)/(slider.max-slider.min)
      slider.style.setProperty('--l',Math.min(a,b)+'%');slider.style.setProperty('--r',Math.max(a,b)+'%')
      title.classList.toggle('mark',n!==init)
      num.style.color=limits[key]&&(n<limits[key][0]||n>limits[key][1])?'var(--rust)':''
    }
    slider.onpointerdown=()=>{remember();marker=key}
    slider.oninput=()=>{explain(c);if(marker!==key){remember();marker=key}removeGroup(key);values()[key]=Number(slider.value);paint();preview()}
    slider.onchange=()=>marker=null
    num.onchange=()=>{explain(c);let n=num.valueAsNumber;if(!isFinite(n))return paint();remember();removeGroup(key);values()[key]=Math.max(lo,Math.min(hi,rawNative?Math.round(n):n));paint();preview()}
    paint();railPaint.push(paint);head.append(num,reset);line.append(head,slider)
   }
   reset.onclick=()=>{explain(c);remember();removeGroup(key);values()[key]=c.toggle?!!init:init;refresh()}
   if(tab==='pair')line.append(el('div',c.description,'pairHint'))
   box.append(line)
  }
 }
 if(layerLocked())for(const b of box.querySelectorAll('input,button'))b.disabled=true;
 if(preserve&&focusKey){
   const row=[...box.querySelectorAll('[data-field]')].find(r=>r.dataset.field===focusKey);
   const target=row&&[...row.querySelectorAll('input,button')].find(e=>e.type===role);
   if(target){if(background&&role==='number')target.value=editText;target.focus({preventScroll:true})}
 }
 box.scrollTop=preserve?was:0
}
function preview(lashOnly=false){
 if(layerLocked())return;
 clearTransientError()
 $('half').hidden=true;update()
 let id=++seq;clearTimeout(timer)
 if(standalone){editRevision++;autoError='';if(delta()){if(lashOnly===true&&!changed(state.native,native).length)requestGuides();else queueNative();scheduleAuto();return}cancelNative();current=null;holdVisual=false;waitForNewVisual=false;requestGuides();present();redrawSide();update();return}
 if(!changed(draft,state.recipe.values).length){current=null;requestGuides();present();redrawSide();return}
 timer=setTimeout(async()=>{
   try{let data=await api('draft',{stamp:state.stamp,values:norm(draft)})
     if(id!==seq||state.stamp!==data.stamp)return
     current=data.xyz;delete trialMeshes.draft;requestGuides();present();redrawSide()
   }catch(e){if(id===seq)tell(e.message,true)}
 },34)
}
function refresh(){items(true);preview()}
function details(){
 const h=state.health, r=h.stored
 const res=[['人体骨骼',h.bones],['面壳顶点',h.vertices],['颈环共用点',h.seam_points],['边长比',r.edge.map(x=>x.toFixed(2)).join(' – ')],['折角变化 P95',r.hinge95.toFixed(2)+'°'],['眼缘最大间距',h.rim_max_mm.toFixed(5)+' mm'],['新增相交对',Object.values(h.added).reduce((v,w)=>v+w,0)]]
 $('report').replaceChildren(...res.flatMap(([k,v])=>[el('dt',k),el('dd',v)]))
 $('passed').textContent=h.cold_read?'已重开核对':'等待核对'
 $('memo').textContent='对照本次普通基座。UV、骨权和网格索引已复核。'
}
function accept(r,reframe=false,background=null){
 if(!r.ready)return
 if(r.recipe?.lowerFace&&!standalone){draft={...raw};native={...(state?.native||{})};detailExit=true;location.replace('/lower?token='+encodeURIComponent(window.HXT));return}
 resetGuides()
 orbit=null;shadeError='';
 if(modernView){cancelNative();window.HXManual?.setCommitted(!!r.manualUnsaved);if(reframe||!state){bodyFrame=null;faceFrame=null;holdVisual=false;waitForNewVisual=false;}}
 rimWidget.load(r,background);
 seq++;state=r;if(!modernView||reframe||!bodyData)bodyData=null;bodyPending='';++bodyRequest;raw=r.recipe.values;
 if(!background?.newer){native={...r.native};draft={...raw}}
 if(!background){undo=[];redo=[];marker=null}
 compare=false;current=null;
 r.skin=[];r.roles.forEach((v,i)=>{if(v===10)r.skin.push(...r.mesh.Face.t.slice(i*3,i*3+3))})
 if(!modernView||!faceFrame)faceFrame=HXView.frame(r.baseline.Face.v)
 committedMaterial=materialKey(r.native)
 $('name').textContent=({Base:'原始基座'})[r.label]||r.label
 $('hint2').textContent='身高参数 '+r.native.CustomizeHeight+'　·　定型 '+Object.keys(raw).length+' 项'+(r.recipe.lashGuide?' + 睫片':'')+'　·　'+('配方 '+r.recipe.version)
 $('half').hidden=true
 if(!background){$('desc').textContent='选择一个控制查看作用范围。';$('focus').textContent=''}
 selectTab(tab,!!background);details();if(isBody())loadBody();present();update();message('');reloadDesign(r.stamp,!!background);requestGuides()
 requestSurface(r);
}
function requestSurface(r){
 api('surface',modernView?{stamp:r.stamp,known:HXOrbit.knownTextures()}:{stamp:r.stamp}).then(v=>HXOrbit.setup(r,v)).then(loaded=>{
    if(state?.stamp===r.stamp){orbit=loaded;maybePresent();update()}
 }).catch(error=>{if(state?.stamp===r.stamp){shadeError='原生材质载入失败：'+error.message;if(mode==='live'){modeSet('gray');maybePresent()}message(shadeError+'；可重选着色重试。','',true);update()}})
}
function guardReplace(){
 if(standalone)return HXManual.guardReplace()
 return !delta()||confirm('载入会替换当前草稿。继续载入吗？')
}
async function loadStart(args,origin){
 if(!guardReplace())return
 $('loadDialog').close()
 if(origin&&state?.ready&&$('blendOnly').checked){
   origin='blend';args={...args,stamp:state.stamp,amount:Number($('ratio').value)/100}
 }
 await run('正在重建普通基座和面部权重',async()=>{
  let r=await api(origin||'start',args);accept(r,true);view.reset()
 })
}
async function loadFile(file){
 if(!file)return
 try{if(file.size>490000)throw Error('请选择绘相的参数 JSON。')
 let recipe=JSON.parse(await file.text());await loadStart({recipe},'import')
 }catch(e){$('loadDialog').close();tell(e.message,true)}
 $('import').value=''
}
async function applyCurrent(){
 const keys=changed(native,state.native),values=norm(draft),grp=$('group').value,k=$('search').value,scroll=$('items').scrollTop
 const rr=await api('apply',{stamp:state.stamp,values,lashes:rimWidget.current(),native:Object.fromEntries(keys.map(k=>[k,native[k]]))})
 accept(rr);$('group').value=grp;$('search').value=k;items();$('items').scrollTop=scroll
 tell('已应用并核对实际网格。');return rr
}
$('apply').onclick=()=>run('复核皮面、附件和骨骼，写盘后重新打开',applyCurrent);
async function manualLoad(file,lease=null){
 if(busy||!guardReplace())return;
 await replaceAfterAuto();await run('正在载入完整配方',async()=>{
   if(file.size>500000)throw Error('请选择不超过 500 KB 的完整绘相 JSON。');
   const text=await file.text(),raw=JSON.parse(text.replace(/^\uFEFF/,'')),recipe=raw.recipe||raw;
   const legacy=recipe?.ordinary?.native_preset?.huixiang_chest_revision!==3;
   if(lease&&!lease.valid())throw Error('载入期间工位或提交已改变，请重新选择 JSON。');
   const r=await api('manual_import',lease?{text,stamp:lease.stamp}:{text});accept(r,true);view.reset();tell(legacy?'旧配方已迁移：废弃控件原值归档，体积合并至0–150，局部凸起换算到0–6mm；旧胸骨位置换算到双向范围。':'完整体型、五官、颜色和精修配方已载入。');
 });
}
async function manualNew(){
 if(busy||!guardReplace())return;
 await replaceAfterAuto();await run('正在建立原始底模',async()=>{accept(await api('start',{source:'Base'}),true);view.reset()});
}
function manualSave(){
 if(busy||!state?.ready)return;
 return HXManual.saveFile({
  name:state.label==='Base'?'绘相配方':state.label,
  prepare:async()=>{
    if(!await settleAuto())return;
    return run('正在准备完整配方',async()=>({stamp:state.stamp,recipe:await api('manual_recipe',{stamp:state.stamp})}));
  },
  markSaved:stamp=>api('manual_saved',{stamp})
 });
}
$('half').onclick=()=>{
 remember();resetDesignSelection()
 for(const k of changed(raw,draft)){draft[k]=((draft[k]||0)+(raw[k]||0))/2}
 for(const k of changed(native,state.native)){native[k]=typeof native[k]==='boolean'?state.native[k]:Math.round((native[k]+state.native[k])/2)}
 refresh()
}
$('discard').onclick=()=>{remember();$('desc').textContent='已恢复当前提交。';$('focus').textContent='';resetDesignSelection();rimWidget.undoLash();draft={...raw};native={...state.native};refresh()}
$('zero').onclick=()=>{
 if(layerLocked())return;
 remember();
 if(isBody()){
  const scope=tab==='bodyColor'?colorBody:belongsBody;
  for(const c of state.nativeControls.filter(scope))native[c.id]=nativeDefault(c);
  $('desc').textContent='已将本组原生控制恢复默认值，其他分区草稿保留。请检查后应用。';$('focus').textContent='';refresh();return;
 }
 $('desc').textContent='已复位定型控制和自定睫片。';$('focus').textContent='';resetDesignSelection();rimWidget.clear();draft={};refresh()
}
$('undo').onclick=()=>historyStep(undo,redo);$('redo').onclick=()=>historyStep(redo,undo)
$('group').onchange=()=>items();$('search').oninput=()=>items()
$all('[data-tab]').forEach(b=>b.onclick=()=>b.dataset.tab==='rim'?rimWidget.useTab():selectTab(b.dataset.tab))
$all('[data-mode]').forEach(b=>b.onclick=()=>{
 modeSet(b.dataset.mode);present()
})
for(const a of angles){
 let b=el('button',angle(a));b.dataset.angle=a
 b.onclick=()=>view.yaw(a)
 $('angles').append(b)
}
$('compare').onpointerdown=e=>{e.target.setPointerCapture(e.pointerId);compare=true;requestGuides();present();update()}
$('compare').onpointerup=$('compare').onpointercancel=$('compare').onlostpointercapture=()=>{compare=false;requestGuides();present();update()}
$('open').onclick=async()=>{
 let st=await run('读取本机配方',async()=>api('state'))
 if(!st)return
 $('userLib').replaceChildren(...[...st.user,...st.examples].map(name=>new Option(name,name)))
 $('blendOnly').checked=false;$('blendOnly').disabled=!state?.ready;$('blendRange').hidden=true
 $('loadLocal').disabled=!$('userLib').options.length;$('loadDialog').showModal()
}
$('blendOnly').onchange=()=>$('blendRange').hidden=!$('blendOnly').checked
$('ratio').oninput=()=>$('ratioText').textContent=$('ratio').value+'%'
$all('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close())
$all('[data-source]').forEach(b=>b.onclick=()=>loadStart({source:b.dataset.source}))
$('loadLocal').onclick=()=>loadStart({name:$('userLib').value},'load')
$('import').onchange=e=>loadFile(e.target.files[0])
$('drop').ondragover=e=>e.preventDefault()
$('drop').ondrop=e=>{e.preventDefault();loadFile(e.dataTransfer.files[0])}
$('lashCopy').onclick=async()=>{
 const folder=$('lashResult').dataset.folder
 if(!folder)return
 try{await navigator.clipboard.writeText(folder);tell('睫片位置已复制')}catch{tell(folder)}
}
$('lashFile').onclick=async()=>{
 if(busy||!state?.ready||delta()||!state.recipe.lashGuide)return
 await run('另存睫片并在 Blender 中复开核对',async()=>{
   const r=await api('lash_source',{stamp:state.stamp})
   if(r.stamp!==state.stamp||!r.verified)throw Error('当前提交已改变，请重新打开。')
   $('lashResult').dataset.stamp=r.stamp;$('lashResult').dataset.folder=r.folder
   $('lashPath').textContent=(r.studio?r.triEquivalent+' 三角面当量 · 含修形与合睑键':r.quads+' 个四边面')+' · 未绑骨\n'+r.file
   $('lashResult').hidden=false
   message('睫片已另存并复核。'+r.file,r.folder)
   tell('已另存 '+r.quads+' 个四边面。素体保持原样。')
   $('lashResult').scrollIntoView({block:'nearest'})
 })
}
$('save').onclick=()=>{
 $('compatSave').textContent=state.recipe.version==='13.1'?'此配方兼容绘相 13.1。':state.recipe.version==='13.2-preview'?'含左右差异，使用绘相双眼或新版载入。':state.recipe.version==='13.3'?'含鼻唇或眼眶新控制，使用绘相 13.3 或更新版本载入。':'四边眼眶和自定睫带参数需要绘相 13.4。试戴网格不写入配方。'
 $('filename').value='';$('saveDialog').showModal();$('filename').focus()
}
$('storeFile').onclick=()=>{
 let name=$('filename').value.trim();if(!name)return $('filename').focus()
 $('saveDialog').close()
 return run('正在保存配方',async()=>{
  let r=await api('save',{stamp:state.stamp,name});message(r.file,r.file);tell('已保存 '+r.name)
 })
}
$('download').onclick=()=>{
 let b=new Blob([JSON.stringify(state.recipe,null,2)],{type:'application/json'}),a=el('a')
 a.href=URL.createObjectURL(b);a.download=($('filename').value.trim()||'Portrait')+'.hx.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);$('saveDialog').close()
}
const nsPortrait='http://www.w3.org/2000/svg';
let eyeReport=null,selectedStyles={},selectedFamily=null,groupDrag=null,fitTicket=0,fitPlan=null;
function chartNode(tag,attrs){
 const obj=document.createElementNS(nsPortrait,tag);
 for(const [k,v] of Object.entries(attrs))obj.setAttribute(k,v);
 return obj;
}
function quickIcon(key){
 const paths={
  almond:['M4 15 Q20 -1 45 14','M4 15 Q25 29 45 14'],
  lifted:['M3 17 Q20 4 46 8','M3 17 Q27 27 46 8'],
  down:['M4 13 Q25 -1 46 19','M4 13 Q26 27 46 19'],
  level:['M3 12 Q21 9 46 12','M3 12 Q25 24 46 12'],
  wide:['M5 14 Q24 -7 44 14','M5 14 Q24 33 44 14']};
 const svg=chartNode('svg',{viewBox:'0 0 50 28','aria-hidden':'true'});
 svg.append(chartNode('circle',{cx:24,cy:key==='down'?14:key==='level'?13:12.5,r:key==='level'?4:6,fill:'#91afa6'}));
 paths[key].forEach((d,i)=>svg.append(chartNode('path',{d,stroke:'currentColor',fill:'none','stroke-linecap':'round','stroke-width':i?1.25:2.55})));
 return svg;
}
function syncDesign(){
 const applied=selectedFamily?selectedStyles[selectedFamily]:null;
 $all('.lookSet button').forEach(b=>{
  const chosen=Object.values(selectedStyles).some(t=>t.id===b.dataset.kind);
  b.classList.toggle('on',chosen);b.setAttribute('aria-pressed',String(chosen));
  b.disabled=busy||!state?.ready
 });
 $('profileSee').disabled=busy||!state?.ready;$('takeWeight').disabled=busy||!state?.ready||!applied;
 const pct=applied?.pct??100;
 $('takeWeight').value=String(pct);$('strengthValue').value=pct+'%';
 $('takeWeight').setAttribute('aria-label',(applied?.label||'预设')+'调整强度');
 if(applied)$('lookHelp').textContent=applied.label+'　'+applied.about+' 这组的强度可独立调整。';
 else if(eyeReport)$('lookHelp').textContent='先选眼型或轮廓，再调该组强度。修改组内滑块后转为手调。'
}
function applyGroup(v,save=true){
 if(busy||!state?.ready||!v)return;
 const previous=selectedStyles[v.family];
 const pct=save?(previous?.pct??100):Number($('takeWeight').value);
 const w=pct/100;
 if(save)remember();
 if(v.family==='eye')rimWidget.newGroup();
 const original=previous?previous.initial:Object.fromEntries(v.managed.map(k=>[k,draft[k]??0]));
 selectedStyles[v.family]={...v,initial:original,pct};selectedFamily=v.family;
 for(const k of v.managed){
   let n=Number(((1-w)*(original[k]||0)+w*(v.values[k]||0)).toFixed(6));
   if(Math.abs(n)<1e-7)delete draft[k];else draft[k]=n
 }
 if(save)selectTab('edited');refresh();
 $('desc').textContent=v.label+'　'+v.about;$('focus').textContent='调整强度 · '+Math.round(100*w)+'%';
 if(save){
   if(v.family==='eye')lookEyes();else {view.reset();view.yaw(90)}
 }
 syncDesign();
}
function redrawSide(){
 const home=$('sideGraph');if(!home||!eyeReport||!state?.ready)return;
 const a=eyeReport.applied,b=eyeReport.source;
 const coords=id=>[a.center[1]-current[id*3+1],a.center[2]-current[id*3+2]];
 const path=current?a.sectionIds.map(coords):a.section;
 const mm=(path[18][0]+path[19][0])/2;
 const lead=path[8][0]-mm,drop=path[29][1]-(path[18][1]+path[19][1])/2;
 const origin=58,pts=[...path,...b.section],hi=Math.max(...pts.map(p=>p[1])),lo=Math.min(...pts.map(p=>p[1]));
 const sc=Math.min(1.12,110/(hi-lo),44/Math.max(1,...pts.map(p=>Math.abs(p[0]))));
 const compact=p=>[origin-p[0]*sc,8+(p[1]-lo)*sc];
 const svg=chartNode('svg',{viewBox:'0 0 240 125','aria-label':'侧颜剖面。灰线为基座，实线为当前侧面鼻尖、唇缝与颏底',role:'img'});
 for(const i of [8,18,29]){
    const [x,y]=compact(path[i]);
    svg.append(chartNode('path',{d:'M6 '+y+' H94',stroke:'#d3dfd8','stroke-width':.7,'stroke-dasharray':'2 3'}));
 }
 for(const [set,color] of [[b.section,'#bacac4'],[path,current?'#b56b36':'#166b5b']]){
   svg.append(chartNode('polyline',{points:set.map(p=>compact(p).join(',')).join(' '),stroke:color,fill:'none','stroke-linejoin':'round','stroke-width':set===path?1.85:1.18}));
 }
 for(const [i,p] of [[8,'鼻尖'],[18,'唇缝'],[29,'颏底']]){
  const [cx,cy]=compact(path[i]);
  const point=chartNode('circle',{cx,cy,r:2.4,fill:'#995333'});
  const tag=chartNode('title',{});tag.textContent=p;point.append(tag);svg.append(point);
 }
 for(const [label,y,num] of [['鼻尖超出唇线',20,lead],['唇线至颏底',73,drop]]){
    const title=chartNode('text',{x:106,y,'font-size':11,fill:'#4f675f'});
    const v=chartNode('text',{x:105,y:y+21,'font-size':16,'font-family':'Consolas, monospace',fill:current?'#995333':'#16443d'});
    title.textContent=label;v.textContent=num.toFixed(1)+' mm';svg.append(title,v)
 }
 home.replaceChildren(svg,el('div',current?'橙线为草稿，提交后复核附件和轮廓。':'绿线为已提交轮廓，灰线为同一基座。','_sub'));
}
function shapeReport(r){
 const here=$('lookGuide');here.replaceChildren();
 const a=r.applied,b=r.source;
 const line=el('div',null,'numbers');
 for(const [k,x,label] of [['eyeChinPct','眼至颏 / 脸宽','%'],['lipsToChin','唇至颏',' mm']]){
   const s=el('div',x);s.append(el('b',a[k].toFixed(1)+label));line.append(s)
 }
 const svg=chartNode('svg',{viewBox:'0 0 244 57',role:'img','aria-label':'同一正交投影下的左右眼眶，灰色为基础，绿色为已提交'});
 const span=Math.max(1,...[a,b].flatMap(q=>q.eyes.flatMap(e=>e.boundary.map(p=>Math.abs(p[1])))));
 const maxWidth=Math.max(1,...[a,b].flatMap(q=>q.eyes.map(i=>i.span)));
 const amount=Math.min(24/span,103/maxWidth);
 svg.append(chartNode('path',{d:'M10 28.5 H234',stroke:'#cbd9d2','stroke-dasharray':'3 4'}));
 for(const [i,cur]of [b,a].entries())for(const eye of cur.eyes){
   const z=eye.side==='image_left'?-1:1;
   const pts=eye.boundary.map(([x,y])=>[122+z*(11+x*amount),28.5-y*amount].join(',')).join(' ');
   svg.append(chartNode('polygon',{points:pts,fill:'none',stroke:i?'#1b6655':'#b1bfc0','stroke-width':i?1.6:1.25,'stroke-linejoin':'round'}))
 }
 here.append(line,svg,el('div','已提交的原生眶缘 · 灰色为当前基座。外角倾斜 '+a.eyes.map(e=>e.tilt.toFixed(1)+'°').join(' / ')+'。','_sub'));
 const plot=el('div');plot.id='sideGraph';here.append(plot);redrawSide();
 const old=new Map($all('.lookSet button').map(b=>[b.dataset.kind,b]));
 for(const type of r.presets){
   if(old.has(type.id)){old.delete(type.id);continue}
   const b=el('button');b.type='button';b.title=type.about;b.dataset.kind=type.id;
   if(type.family==='eye')b.append(quickIcon(type.id));
   b.append(el('span',type.label));b.onclick=()=>applyGroup(eyeReport?.presets.find(v=>v.id===type.id));
   $(type.family==='eye'?'eyeLooks':'profileLooks').append(b)
 }
 for(const b of old.values())b.remove();
 $('lookHelp').textContent='图标为示意，选择后可预演与撤销。实测值跟随检查通过的网格更新。';
 syncDesign();
}
function reloadDesign(stamp,background=false){
 if(!background){
   eyeReport=null;selectedStyles={};selectedFamily=null;
   $('takeWeight').value='100';$('strengthValue').value='100%';
   $('eyeLooks').replaceChildren();$('profileLooks').replaceChildren();
   $('lookGuide').textContent='正在读取原生眶缘…';
 }
 const marker=state.recipe.ordinary.native_preset.huixiang_finish;
 $('fitStatus').textContent=marker?(marker.mode==='flat'?'平胸设计':'已调整一次'):state.pending_fit?'等待定稿':'原样保留';
 $('fitSummary').textContent=marker?'本配方已记录定稿。再次导出保留现有数值，调整明细可回查。':'定稿时基础体积、前突程度及下缘阴影 × 1.2；外扩程度、胸骨和局部凸起原样保留。平胸设计保留原值。原样导出适合基座与旧配方。';
 api('review',{stamp}).then(answer=>{
   if(state.stamp===stamp){eyeReport=answer;shapeReport(answer);rimWidget.init(answer,background)}
 }).catch(e=>{if(state.stamp===stamp)$('lookGuide').textContent='该基座暂时不能测量。'+e.message})
}
$('profileSee').onclick=()=>{modeSet('live');view.reset();view.yaw(90);present()};
// Store the actual preset origin and strength in history. Key presses are
// independent actions while a drag contributes a single undo step.
$('takeWeight').onpointerdown=e=>{groupDrag={id:e.pointerId,changed:false}};
$('takeWeight').onpointercancel=$('takeWeight').onpointerup=$('takeWeight').onlostpointercapture=()=>{groupDrag=null};
$('takeWeight').onchange=()=>{groupDrag=null};
$('takeWeight').oninput=()=>{
 if(!selectedFamily||busy)return;
 const selected=selectedStyles[selectedFamily];
 if(!selected||selected.pct===Number($('takeWeight').value))return;
 if(!groupDrag||!groupDrag.changed)remember();
 if(groupDrag)groupDrag.changed=true;
 applyGroup(selected,false)
};
function resetDesignSelection(){selectedStyles={};selectedFamily=null;groupDrag=null;syncDesign()}
const finishInfo={
 'flat':'基础体积为零，保持当前所有值。',
 'flat-by-design':'标记为平胸设计，保留原值，随配方保存。',
 'automatic':'仅基础体积、前突程度和下缘阴影乘 1.2，取整、限制各自范围（体积最多150）。外扩、胸骨与局部凸起不变。',
 'finalized':'此配方已完成定稿，不会再次放大。下表显示记录中的调整。',
 'manual-after-finish':'定稿后有手动调整。优先保留现在的数值，不会重复放大。',
 'restored':'恢复为上次定稿前的胸型。其他控制保持不变。',
 'untouched':'当前配方没有定稿记录。',
 'exact':'导出当前提交的精确配方。'
};
async function recalcFit(){
 const token=++fitTicket,mode=$('fitMode').value,stamp=state.stamp;
 $('sendFit').disabled=true;$('applyFit').disabled=true;
 $('fitPanel').textContent='计算中…';fitPlan=null;
 try{
  const raw=await api('finish',{stamp,mode:mode==='exact'?'auto':mode,commit:false});
  if(token!==fitTicket||stamp!==state.stamp||!$('fitDialog').open)return;
  const p=raw.finish;
  if(mode==='exact')Object.assign(p,{reason:'exact',after:p.before,capped:[],changed:false});
  fitPlan={stamp,mode};
  const table=el('table'),hdr=el('tr');for(const col of ['胸型','定稿前','结果'])hdr.append(el('th',col));
  table.append(hdr);
  const sample=p.reason==='finalized'?p.record:p;
  for(const [id,x] of Object.entries(sample.before)){
   const name=state.nativeControls.find(item=>item.id===id)?.label||id;
   const tr=el('tr');tr.dataset.changed=x!==sample.after[id]?'true':'false';
   tr.append(el('td',name),el('td',x),el('td',sample.after[id]));table.append(tr)
  }
  $('fitPanel').replaceChildren(table);
  $('fitMemo').textContent=(finishInfo[p.reason]||'')+(p.capped.length?'　已达上限 '+p.capped.join('、'):'');
  $('applyFit').disabled=!p.changed;$('sendFit').disabled=false;
  $('sendFit').textContent=p.changed?'应用并导出 FBX':'按当前值导出 FBX'
 }catch(e){if(token===fitTicket){$('fitPanel').textContent=e.message;$('fitMemo').textContent='可选择原样导出。'}}
}
function openFit(){
 if(busy||!state?.ready||delta())return;
 const record=state.recipe.ordinary.native_preset.huixiang_finish;
 $('fitMode').value=record?.mode==='flat'?'flat':record||state.pending_fit?'auto':'exact';$('fitDialog').showModal();recalcFit()
}
async function commitFit(send){
 if(!fitPlan||state.stamp!==fitPlan.stamp||busy||delta())return;
 const {stamp,mode}=fitPlan;$('fitDialog').close();++fitTicket;
 await run(send?'复核定稿并导出模型':'按配方重新生成基座',async()=>{
   if(mode!=='exact'){
     const q=await api('finish',{stamp,mode,commit:true});
     if(q.finish.changed)accept(q);
   }
   if(send){
     const o=await api('export',{stamp:state.stamp,purpose:'exact'});
     message('已导出至 '+o.folder,o.folder);$('info').scrollIntoView({block:'nearest'});
     const counts=o.bodyLOD?.triangles
     const detail=counts?` 身体三角面 Hero ${counts.Hero}，Field ${counts.Field}，Lite ${counts.Lite}。`:''
     tell((mode==='exact'?'已原样导出骨架模型与配方。':'已导出骨架模型与配方。')+detail)
   }else tell('定稿参数已经应用，衣服与发型请按新身体核验。')
 })
}
$('fitMode').onchange=recalcFit;
$('fitDismiss').onclick=()=>{$('fitDialog').close();fitTicket++;fitPlan=null};
$('sendFit').onclick=()=>commitFit(true);
$('applyFit').onclick=()=>commitFit(false);
$('fitReview').onclick=openFit;
$('export').onclick=async()=>{
 if(standalone&&!await settleAuto())return;
 if(layerLocked())return run('原样导出已提交整身',async()=>{const o=await api('export',{stamp:state.stamp,purpose:'exact'});message('已导出至 '+o.folder,o.folder);tell('已原样导出整身。')});
 return openFit();
};
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(lastDir);tell('位置已复制')}catch{tell(lastDir)}}
let detailExit=false
function enterDetail(e){
 if(standalone){
   e.preventDefault();if(busy)return;
   const target=e.currentTarget.href;
   settleAuto().then(ok=>{if(ok){HXManual.navigating();location.assign(target)}});
 }else if(busy||delta()){e.preventDefault();tell('请先检查并应用本轮草稿，保眼修脸从已提交状态开始。',true)}
}
$('detailLink').onclick=enterDetail
$('specialDetail').onclick=enterDetail
window.addEventListener('beforeunload',e=>{if(!detailExit&&delta()){e.preventDefault();e.returnValue=true}})
const rimWidget=makeRimEditor();
if(standalone){
 document.addEventListener('pointerdown',e=>{if(e.target.matches('input[type=range]'))sliderPointers.add(e.pointerId)},true);
 const endSlider=e=>{if(sliderPointers.delete(e.pointerId)&&delta())scheduleAuto(100)};
 document.addEventListener('pointerup',endSlider,true);document.addEventListener('pointercancel',endSlider,true);
 window.addEventListener('blur',()=>{if(sliderPointers.size){sliderPointers.clear();scheduleAuto(150)}});
 document.addEventListener('change',e=>{if(e.target.matches('input')&&delta())scheduleAuto(180)});
 HXManual.installFiles({load:manualLoad,newModel:manualNew,canUse:()=>!busy});
 $('save').onclick=manualSave;
}
if(modernView){
 $('resetView').hidden=false;$('resetView').onclick=frameCurrent;view.onreset=frameCurrent;
 $('applyQuick').onclick=()=>$('apply').click();
 $('bodyMode').onclick=()=>setEditor('body');
 $('faceMode').onclick=()=>setEditor('face');
 setEditor(editor,true);
}
run('载入本机 Base，首次启动会生成权重',async()=>{
 const saved=await window.HXManual?.restore()
 let r=saved?await api('import',{recipe:saved.base}):await api('state');
 if(!r.ready)r=await api('start',{source:'Base'});accept(r)
 if(saved){
   const previous=saved.draft?.editor||(saved.draft&&(changed(saved.base.values,saved.draft.values).length||state.nativeControls.some(c=>!belongsBody(c)&&!colorBody(c)&&state.native[c.id]!==saved.draft.native?.[c.id]))?'face':'body');
   if(['body','face'].includes(previous)&&previous!==editor){busy=false;setEditor(previous);busy=true}
   const migrated=saved.base?.ordinary?.native_preset?.huixiang_chest_revision!==3;
   if(saved.draft){
     draft={...saved.draft.values};native={...state.native};
     const old=saved.draft.native||{};
     for(const c of state.nativeControls)if(Object.hasOwn(old,c.id))native[c.id]=old[c.id];
     if(migrated){
       const base=saved.base.ordinary.native_preset;
       const rev=base.huixiang_chest_revision;
       const val=(id)=>old[id]??base.values[id];
       const total=val('CustomizeBoobs')+2*val('CustomizeSuperBoobs')+4*val('CustomizeHyperBoobs');
       const round=x=>{const n=Math.floor(x);return x-n===.5?n+(n%2):Math.round(x)};
       const f=Math.min(1,Math.max(0,total/50));
       const mm=rev===2?(val('CustomizeNipple')??0)*.1:Math.max(0,(val('CustomizeNipple')??50)-50)*.06*f*f*(2-f)*native.CustomizeHeight/160;
       native.CustomizeBoobs=Math.min(150,total);native.CustomizeNipple=Math.min(100,round(mm*100/6));
       if(rev===2)for(const axis of ['Horizontal','Vertical']){const k='ChestPose.'+axis;if(Object.hasOwn(state.native,k))native[k]=round(50+(old[k]??base.chestpose[axis])/2)}
     }
     rimWidget.restore(saved.draft.eye);refresh()
   }
   HXManual.restored();tell(migrated?'恢复了旧版配方与草稿；废弃参数归档、体积与局部长度及胸骨位置换算。':saved.draft?'已恢复未应用草稿，请检查后应用。':'已恢复上次提交。')
 }
})
