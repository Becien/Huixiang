'use strict'
;(()=>{
const manual=!!window.HXManual
const $=s=>document.getElementById(s), obj=(tag,label,cl)=>{const e=document.createElement(tag);if(label!=null)e.textContent=label;if(cl)e.className=cl;return e}
const clip=(x,l=-1,h=1)=>Math.min(h,Math.max(l,x))
const clean=o=>Object.fromEntries(Object.entries(o||{}).filter(([,v])=>v!==0))
const labels={Base:'原始 Base'}
const groups={cheek:['颊面与鼻形',['innerCheek','outerCheek','cheekWidth','noseLift','noseBase','nosePoint']],mouth:['口唇',['lipWidth','cornerDepth','lipLift','lipForward','chinFold']],jaw:['下颌与颏底',['chinLength','jawTurn','chinReach','chinRound','underChin']]}
const active=['Eye_L','Eye_R','DarkCircle','Brows','Lashes']
const angles=[-90,-60,-45,-35,-20,0,20,35,45,60,90],seven=[0,-35,35,-60,60,-90,90]
const format=x=>(x>0?'+':'')+x+'°'
let stage=null,desc={},tab='all',mode='trial',draft={},back=[],forward=[],pending=null,rebuild=null,tryOn=null,holding=false
let timer=0,noticeTimer=0,busy=false,serial=0,stampTicket=0,picture=null,lastPath='',move=null,diagnostic=null,dirtyPreview=false
let targetWidth='',controls=new Map(),lastFocus=null,limit=1
const files=new Map()
let autoTimer=0,autoPromise=null,autoError='',editRevision=0,autoPaused=false;
let previewPending=null,previewBusy=false,previewVersion=0,previewShown=0,previewTimer=0;
const sliderPointers=new Set();
const waitDrag=()=>new Promise(resolve=>{const check=()=>sliderPointers.size?setTimeout(check,35):resolve();check()});
function scheduleAuto(ms=620){
 if(!manual)return;
 clearTimeout(autoTimer);autoTimer=0;
 if(autoPaused||autoError||!dirty())return;
 autoTimer=setTimeout(()=>sliderPointers.size?scheduleAuto(250):startAuto(),ms)
}
function startAuto(){
 clearTimeout(autoTimer);autoTimer=0;
 if(autoPromise)return autoPromise;
 if(!stage||!dirty()||busy||autoPaused||autoError)return Promise.resolve(!dirty());
 const stamp=stage.stamp,revision=editRevision,values=clean(draft);
 autoPromise=(async()=>{
   try{
    const answer=await api('lower',{stamp,values,replace:true,commit:true});
    await waitDrag();
    if(stage?.stamp!==stamp)throw Error('当前精修已被其他操作更新。');
    const newer=revision!==editRevision,keep={draft:{...draft},back,forward,targetWidth,move};
    ++previewVersion;previewPending=null;clearTimeout(previewTimer);previewTimer=0;
    await adopt(answer,false,{...keep,newer});
    if(newer&&dirty())queuePrediction(false);
    return true
   }catch(e){autoError=e.message;alertText('自动应用未通过，修改或撤销后重试。'+e.message,true);return false}
   finally{autoPromise=null;loading();if(!autoError&&dirty()&&!autoPaused)scheduleAuto(160)}
 })();
 loading();return autoPromise
}
async function settleAuto(){
 if(!manual)return !dirty();
 clearTimeout(autoTimer);autoTimer=0;await waitDrag();
 while(autoPromise||dirty()){
   if(autoError){alertText('当前精修尚未通过精确应用，请修改或撤销。'+autoError,true);return false}
   if(autoPromise){if(!await autoPromise)return false;}
   else if(!await startAuto())return false;
 }
 return true
}
function queuePrediction(edit=true){
 if(!stage)return;
 if(edit){editRevision++;autoError='';scheduleAuto()}
 previewPending={stamp:stage.stamp,version:previewVersion,serial:++serial,values:clean(draft)};
 dirtyPreview=dirty();loading();
 if(!dirtyPreview){++previewVersion;previewPending=null;pending=null;diagnostic=null;limit=stage.corner_limit;show();return}
 if(!previewBusy&&!previewTimer)previewTimer=setTimeout(drainPrediction,18)
}
async function drainPrediction(){
 previewTimer=0;if(previewBusy||!previewPending)return;
 const q=previewPending;previewPending=null;previewBusy=true;
 try{
   const a=await api('lower',{stamp:q.stamp,values:q.values,replace:true});
   if(q.version!==previewVersion||q.stamp!==stage?.stamp||q.serial<=previewShown||busy)return;
   previewShown=q.serial;usePrediction(a);
 }catch(e){if(q.version===previewVersion&&q.stamp===stage?.stamp){dirtyPreview=false;alertText(e.message,true)}}
 finally{previewBusy=false;if(previewPending)previewTimer=setTimeout(drainPrediction,12)}
}
async function replaceAfterAuto(){
 autoPaused=true;clearTimeout(autoTimer);autoTimer=0;
 if(autoPromise)await autoPromise;
 autoPaused=false;autoError='';
}
const view=new HXView.View($('canvas'),o=>{
 if(picture!==null)return
 $('pose').textContent=format(Math.round(o.yaw))+'　俯仰 '+Math.round(o.pitch)+'°　'+o.zoom.toFixed(2)+'×'
 mark('angleList','angle',Math.round(o.pitch)===0?Math.round(o.yaw):999)
})
view.o.ao=false
function mark(id,key,value){for(const b of $(id).children)b.setAttribute('aria-pressed',String(b.dataset[key]===String(value)))}
function alertText(s,error=false){
 const t=$('toast');t.textContent=s;t.hidden=false;t.classList.toggle('error',error)
 clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>t.hidden=true,error?8800:3800)
}
async function api(op,args={}){
 const r=await fetch('/api',{method:'POST',headers:{Authorization:'Bearer '+window.HXT,'Content-Type':'application/json'},body:JSON.stringify({op:'hx_'+op,...args})})
 const result=await r.json()
 if(!r.ok||!result.ok)throw Error(result.error||'本地绘相服务没有响应。')
 return result.data
}
const altered=()=>stage?Object.keys(desc).filter(k=>(stage.detail_values[k]||0)!==(draft[k]||0)):[],dirty=()=>altered().length>0
function loading(){
 const waiting=busy||!stage,activeDraft=dirty(),saved=!!Object.keys(stage?.detail_values||{}).length
 if(stage && window.HXManual)HXManual.note(activeDraft?{view:'lower',base:stage.recipe,draft:{values:draft}}:null)
 $('wait').hidden=!busy
 $('sliders').inert=waiting;$('groups').inert=waiting
 $('undo').disabled=waiting||!back.length;$('redo').disabled=waiting||!forward.length
 $('reset').disabled=waiting||!Object.keys(draft).length
 $('discard').disabled=waiting||!activeDraft;$('compare').disabled=waiting||picture!==null
 $('open').disabled=busy;$('commit').disabled=waiting||!activeDraft;if(manual)$('commit').hidden=true
 $('exactExport').disabled=waiting||(activeDraft&&!manual);$('save').disabled=waiting||(activeDraft&&!manual);if($('newModel'))$('newModel').disabled=busy;$('shoot').disabled=$('seven').disabled=waiting||activeDraft
 $('thumbs').inert=waiting;$('looks').inert=waiting;$('angleList').inert=waiting;$('center').disabled=waiting
 $('modeHint').textContent=manual?(saved?'已应用保眼修形：体型与基础五官可查看但暂不可修改。需重调时，请先保存配方，再整层归零，等待自动更新完成。':'这里只精修脸型。可切换到体型或修脸；未应用的专项草稿会留待返回。'):(saved?'已应用保眼修形。请先保存配方、整层归零并应用，再返回综合定型。':'这里只精修脸型，体型请返回综合定型。');
 $('status').textContent=busy?'处理中':!stage?'载入底脸':manual&&autoError?'待修正':manual&&autoPromise?'后台应用中':activeDraft?(manual?'自动更新中':'草稿 '+altered().length+' 项'):saved?'已应用 · 复开通过':'已固定起点'
 $('status').style.color=activeDraft?'var(--rust)':''
 $('live').textContent=holding?'保护基准':picture!==null?'Blender 实拍':manual&&autoError?'自动应用未通过':!activeDraft?'实际提交':dirtyPreview?'正在预演…':manual?'实时精修 · 自动核对':'草稿 · 待校正'
 $('resultTitle').textContent=activeDraft?'未校正草稿':'实际提交'
 $('compare').classList.toggle('on',holding)
 $('compare').hidden=$('center').hidden=picture!==null;$('exitPhoto').hidden=picture===null
 $('hint').textContent=picture===null?(manual?'中键旋转 · Shift+中键平移 · 滚轮/Ctrl+中键缩放 · Home 重置':'拖动旋转　滚轮缩放　Shift 拖动平移'):'实拍来自已提交网格，点角度继续核对'
}
async function run(text,task){
 if(busy)return
 busy=true;serial++;clearTimeout(timer);$('waitText').textContent=text;$('toast').hidden=true;holding=false;loading()
 try{return await task()}
 catch(e){alertText(e.message,true);if(dirty()&&dirtyPreview)requestDraft()}
 finally{busy=false;loading()}
}
function remember(){
 back.push({...draft});if(back.length>100)back.shift();forward=[];move=null
}
function step(from,to){if(!from.length||busy)return;to.push(draft);draft={...from.pop()};redraw()}
function modify(key,value,sliding){
 if(!Number.isFinite(value)||!stage||busy)return
 value=Number(clip(value).toFixed(6))
 if((draft[key]||0)===value){sync();return}
 if(!sliding||move!==key){remember();move=sliding?key:null}
 if(value===0)delete draft[key];else draft[key]=value
 $('help').textContent=desc[key].name+'　'+desc[key].description
 if(key==='lipWidth'){targetWidth='';if($('width'))$('width').value=''}
 sync();requestDraft()
}
function showLimit(){
 const tip=$('boundNote')
 const current=draft.cornerDepth||0,exceeded=current>limit+0.0009999
 if(tip){
    tip.textContent=(exceeded?'超过边长余量。':'')+'当前正向上限约 '+limit.toFixed(3)+'。'+(limit<1?'减小口宽可以留出更多后绕余量。':'')+'应用时仍需检查口内穿插。'
    tip.classList.toggle('warn',exceeded)
 }
 $('limitBox').hidden=!exceeded
 $('limitBox').textContent=exceeded?'嘴角后绕超过约 '+limit.toFixed(3)+' 的边长上限，请减小口宽或后绕量。':''
}
function sync(){
 for(const [k,[r,num,holder]]of controls){
    let v=draft[k]||0
    r.value=v
    if(document.activeElement!==num)num.value=+v.toFixed(4)
    holder.classList.toggle('changed',!!v)
 }
 loading()
}
function makeFields(){
 if(!stage)return
 const pane=$('sliders'),scroll=pane.scrollTop;pane.replaceChildren();controls.clear()
 mark('groups','group',tab)
 for(const [group,[name,items]]of Object.entries(groups)){
    if(tab!=='all'&&tab!==group)continue
    pane.append(obj('h3',name,'fieldGroup'))
    for(const k of items){
       if(!desc[k])continue
       const text=desc[k].name
       let wrap=obj('div',null,'field'),top=obj('div',null,'fieldHead'),label=obj('label',text),range=obj('input'),num=obj('input'),clear=obj('button','↺')
       wrap.title=desc[k].description;label.htmlFor=range.id='field_'+k
       range.type='range';num.type='number';num.id='number_'+k
       num.setAttribute('aria-label',text+'数值');range.setAttribute('aria-label',text)
       clear.setAttribute('aria-label','复位'+text)
       range.min=num.min=-1;range.max=num.max=1;range.step=.005;num.step=.001
       top.append(label,num,clear);wrap.append(top,range)
       let dragging=false
       range.onpointerdown=()=>{move=null;dragging=true}
       range.onchange=range.onpointerup=range.onpointercancel=range.onlostpointercapture=()=>{move=null;dragging=false}
       range.oninput=()=>modify(k,range.valueAsNumber,dragging)
       num.onchange=()=>{const n=num.valueAsNumber;modify(k,n,false);num.value=draft[k]||0}
       clear.onclick=()=>modify(k,0,false)
       wrap.onfocusin=wrap.onmouseenter=()=>{$('help').textContent=text+'　'+desc[k].description}
       controls.set(k,[range,num,wrap])
       if(k==='lipWidth'){
          let row=obj('div',null,'setTarget'),unit=obj('label','目标口宽 mm'),ask=obj('input'),set=obj('button','按尺寸')
          const [lo,hi]=stage.width_range_mm,a=Math.ceil(lo*1000)/1000,b=Math.floor(hi*1000)/1000
          unit.htmlFor=ask.id='width';ask.type='number';ask.step=.001;ask.min=a;ask.max=b;ask.value=targetWidth
          ask.placeholder=(diagnostic||stage.measurements).lip_width_mm.toFixed(3);ask.oninput=()=>targetWidth=ask.value
          set.id='useWidth';set.onclick=applyTarget
          ask.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();applyTarget()}}
          row.append(unit,ask,set);wrap.append(row,obj('p','请输入 '+a.toFixed(3)+' 到 '+b.toFixed(3)+' 毫米。','rangeHint'))
       }
       if(k==='cornerDepth'){
          const hint=obj('div',null,'boundNote');hint.id='boundNote'
          wrap.append(hint)
       }
       pane.append(wrap)
    }
 }
 pane.scrollTop=scroll;showLimit();sync()
}
async function applyTarget(){
 let value=$('width').valueAsNumber
 if(!Number.isFinite(value))return alertText('请填写目标唇宽。',true)
 const v={...draft};delete v.lipWidth
 const answer=await run('计算唇缝与口内形状',()=>api('lower',{stamp:stage.stamp,values:v,width_mm:value,replace:true}))
 if(!answer||stage.stamp!==answer.stamp)return
 remember();draft=answer.detail_values;targetWidth='';$('width').value='';sync();usePrediction(answer);if(manual)queuePrediction()
 if((draft.cornerDepth||0)>limit+0.0009999){
    alertText('目标口宽与嘴角后绕组合超限。请收窄唇缝，或将后绕调到约 '+limit.toFixed(3)+' 以下。',true)
 }else alertText('唇宽预演为 '+answer.measurements.lip_width_mm.toFixed(3)+' mm。请检查后应用。')
}
function requestDraft(){
 $('toast').hidden=true;exitPhoto(false);if(manual){queuePrediction();return}pending=null;diagnostic=null
 let id=++serial;clearTimeout(timer);dirtyPreview=dirty();loading()
 if(!dirtyPreview){limit=stage.corner_limit;showLimit();targetWidth='';if($('width')){$('width').value='';$('width').placeholder=stage.measurements.lip_width_mm.toFixed(3)}show();return}
 timer=setTimeout(async()=>{
   try{
     const a=await api('lower',{stamp:stage.stamp,values:clean(draft),replace:true})
     if(id!==serial||a.stamp!==stage.stamp)return
     usePrediction(a)
   }catch(e){if(id===serial){dirtyPreview=false;$('live').textContent='预演失败';alertText(e.message,true)}}
 },42)
}
function usePrediction(a){
 exitPhoto(false)
 dirtyPreview=false;limit=a.corner_limit;showLimit()
 pending=dirty()?{...stage.mesh,Face:{...stage.mesh.Face,v:a.face},Fangs:{...stage.mesh.Fangs,v:a.fangs}}:null
 diagnostic=pending?a.measurements:null
 if($('width'))$('width').placeholder=(diagnostic||stage.measurements).lip_width_mm.toFixed(3)
 show()
}
function show(){
 if(!stage)return
 const selected=holding?stage.baseline:pending||stage.mesh,q=selected.Face.v
 const obj={Face:{v:q,t:stage.skin,rgb:[247,219,202]},PointedEars:{...selected.PointedEars,double:true}}
 let draw=obj;view.o.wire=mode==='wire'
 if((mode==='native'||mode==='trial')&&rebuild){
    draw=rebuild(selected,null)
    if(mode==='trial'&&tryOn){for(const k of active)delete draw[k];Object.assign(draw,tryOn)}
 }else if(mode==='heat'){
    const base=stage.baseline.Face.v,v=new Float32Array(q.length/3)
    for(let i=0;i<q.length;i+=3)v[i/3]=Math.min(1,Math.hypot(q[i]-base[i],q[i+1]-base[i+1],q[i+2]-base[i+2])/6)
    obj.Face.value=v
 }
 view.set(draw,stage.frame)
 if(mode==='heat')$('help').textContent='位移色阶从蓝灰 0 mm 到红色 6 mm。只比较形状变化。'
 mark('looks','look',mode)
 const m=diagnostic||stage.measurements
 drawSection(pending?.Face.v||stage.mesh.Face.v)
 numbers(m)
 loading()
}
function el(tag,props){
 const element=document.createElementNS('http://www.w3.org/2000/svg',tag)
 for(const [k,v]of Object.entries(props))element.setAttribute(k,String(v))
 return element
}
function drawSection(q){
 const svg=$('curve');svg.replaceChildren()
 const base=stage.baseline.Face.v
 const reference=[base[605*3+1],base[605*3+2]]
 const z0=reference[1]+(((stage.anchor_measurements.orbital_level_mm-reference[1])*.42)||15.)
 const h=Math.max(78,z0-stage.anchor_measurements.chin_height_mm+12)
 const scale=Math.min(2.45,201/h)
 const map=(y,z)=>[35+(y-reference[0])*scale,12+(z0-z)*scale]
 function trace(v){
   let d=''
   for(let i=0;i<stage.skin.length;i+=3){
      const ids=stage.skin.slice(i,i+3),pts=[]
      for(let j=0;j<3;j++){
        const a=3*ids[j],b=3*ids[(j+1)%3],u=v[a],w=v[b]
        if((u<0)===(w<0))continue
        const t=-u/(w-u),y=v[a+1]+t*(v[b+1]-v[a+1]),z=v[a+2]+t*(v[b+2]-v[a+2])
        if(y>reference[0]+92||z>z0+2)continue
        pts.push(map(y,z).map(s=>s.toFixed(3)))
      }
      if(pts.length===2)d+='M'+pts[0].join(' ')+'L'+pts[1].join(' ')
   }
   return d
 }
 for(let y=18;y<=216;y+=26)svg.append(el('path',{d:'M12 '+y+'H278',stroke:'#e7eae7','stroke-width':1}))
 svg.append(el('path',{d:trace(base),stroke:'#ac9181','stroke-width':3,'stroke-linecap':'round',fill:'none',opacity:.72}))
 svg.append(el('path',{d:trace(q),stroke:'#196457','stroke-width':1.85,'stroke-linecap':'round',fill:'none'}))
 const marker=(index,txt,dx,dy)=>{
   let [x,y]=map(q[index*3+1],q[index*3+2]);if(y<0||y>220)return
   svg.append(el('circle',{cx:x,cy:y,r:3.4,fill:'#fcfdfb',stroke:'#186255','stroke-width':1.8}))
   const text=el('text',{x:x+dx,y:y+dy,'font-size':12,fill:'#355b54'});text.textContent=txt;svg.append(text)
 }
 marker(605,'鼻尖',15,0);marker(101,'唇线',15,1);marker(964,'颏底',12,16)
}
function numbers(m){
 const a=stage.anchor_measurements
 const rows=[['lip_width_mm','唇缝横宽'],['corner_depth_mm','嘴角后绕'],['nose_to_mouth_mm','鼻尖至唇的高度差'],['lip_setback_mm','鼻尖到唇后退'],['lip_to_chin_mm','唇线至颏底高度差'],['chin_to_neck_rise_mm','颏底向颈前回升']]
 const table=$('measures');table.replaceChildren()
 for(const [k,title]of rows){
    const tr=obj('tr')
    for(const v of [title,a[k].toFixed(2),m[k].toFixed(2)])tr.append(obj('td',v))
    table.append(tr)
 }
 if(Number.isFinite(a.nose_cheek_angle_deg)&&Number.isFinite(m.nose_cheek_angle_deg)){
    const tr=obj('tr')
    tr.title='正交转头时，鼻尖到达同高远颊边界的角度。左右取平均，鼻线贴片不参与。'
    for(const text of ['鼻颊交接角',a.nose_cheek_angle_deg.toFixed(2)+'°',m.nose_cheek_angle_deg.toFixed(2)+'°'])tr.append(obj('td',text))
    table.append(tr)
 }
 const proof=stage.proof,area=$('evidence');area.replaceChildren()
 const labels=proof?[['两眼开边',proof.eye_rim_vertices+' 点 · 0 位移'],['眉睫与眼面','逐点相同'],['全部保护区',proof.locked_face_vertices+' 点'],['最大校正量',proof.draft_peak_mm.toFixed(3)+' mm']]:[['两眼开边','两侧各 26 点'],['眉睫、眼面和耳廓','固定起点'],['共用颈口','20 点']]
 for(const [k,v]of labels){let row=obj('div',null,'stat');row.append(obj('span',k),obj('b',v));area.append(row)}
 $('proofTag').textContent=dirty()?'上次提交':proof?'复开相同':'当前起点'
 $('proofHint').textContent=dirty()?'实测更新到当前草稿，锁定结果仍对应最后一次提交。':proof?'已核对眼缘及独立眼部件、颈口和身体。':'从已提交的底脸调整。归零本层会恢复到这个起点。'
}
function photoMode(){return mode==='trial'?'trial':mode==='clay'?'clay':'native'}
function photoKey(yaw){return photoMode()+'_'+yaw}
function thumbs(){
 const list=$('thumbs');list.replaceChildren()
 for(const a of seven){
    const url=files.get(photoKey(a)),b=obj('button')
    b.title=format(a)+' 实拍';b.setAttribute('aria-label',b.title)
    if(url){const im=obj('img');im.alt=b.title;im.src=url;b.append(im)}
    else b.textContent=format(a)
    b.classList.toggle('on',picture===a)
    b.onclick=()=>photo(a);list.append(b)
 }
}
function exitPhoto(doShow=true){
 if(picture!==null){
   picture=null;$('canvas').hidden=false;$('still').hidden=true;thumbs();view.request()
   if(doShow)show()
 }
}
function displayPhoto(yaw){
 picture=yaw;$('canvas').hidden=true;$('still').hidden=false;$('still').src=files.get(photoKey(yaw))
 $('pose').textContent=format(yaw)+'　·　'+({trial:'试戴眉眼',native:'原装',clay:'素面'})[photoMode()]
 mark('angleList','angle',yaw);thumbs();loading()
}
async function take(yaw){
 if(files.has(photoKey(yaw)))return
 const answer=await api('render',{stamp:stage.stamp,yaw,size:896,trial:photoMode()==='trial',clay:photoMode()==='clay'})
 if(answer.stamp===stage.stamp)files.set(photoKey(yaw),answer.image)
}
async function photo(yaw){
 if(dirty())return alertText('请先应用或放弃草稿，再拍摄实际面部。',true)
 if(busy||!stage)return
 if(files.has(photoKey(yaw)))return displayPhoto(yaw)
 await run('Blender 正在拍摄 '+format(yaw),async()=>{await take(yaw);displayPhoto(yaw)})
}
$('seven').onclick=()=>run('开始拍摄',async()=>{
 for(const [i,yaw] of seven.entries()){
    $('waitText').textContent='七个机位　'+(i+1)+'/7　'+format(yaw)
    await take(yaw);thumbs()
 }
 displayPhoto(0);alertText('七个角度已拍好。')
})
$('shoot').onclick=()=>photo(picture===null?Math.round(view.o.yaw):picture)
$('exitPhoto').onclick=()=>{const a=picture;exitPhoto();view.yaw(a)}
function redraw(){targetWidth='';if($('width'))$('width').value='';sync();requestDraft()}
$('undo').onclick=()=>step(back,forward);$('redo').onclick=()=>step(forward,back)
$('discard').onclick=()=>{remember();draft={...stage.detail_values};redraw()}
$('reset').onclick=()=>{remember();draft={};redraw()}
$('center').onclick=()=>view.reset()
for(const b of $('groups').children)b.onclick=()=>{tab=b.dataset.group;makeFields();$('sliders').scrollTop=0}
for(const b of $('looks').children)b.onclick=()=>{
 mode=b.dataset.look
 exitPhoto(false);thumbs();show()
 if(mode==='trial'&&(!rebuild||!tryOn))alertText('未取得试戴显示数据，请使用实拍或重新载入。',true)
}
for(const a of angles){
 const b=obj('button',a===0?'正面':format(a));b.dataset.angle=a
 b.onclick=()=>{if(picture===null)view.yaw(a);else photo(a)}
 $('angleList').append(b)
}
$('compare').onpointerdown=e=>{
 if(busy||picture!==null||!stage)return
 e.currentTarget.setPointerCapture(e.pointerId);holding=true;show()
}
$('compare').onpointerup=$('compare').onpointercancel=$('compare').onlostpointercapture=()=>{holding=false;show()}
window.addEventListener('blur',()=>{if(holding){holding=false;show()}})
function safeLeave(){return !busy&&(manual?HXManual.guardReplace():(!dirty()||confirm('载入其他配方将放弃尚未应用的草稿。继续吗？')))}
async function adopt(r,resetView=true,carry=null){
 const ticket=++stampTicket
 if(!r.ready)throw Error('本机没有可用的面部。')
 holding=false;draft=carry?.newer?carry.draft:{...r.detail_values};back=carry?.back||[];forward=carry?.forward||[];move=carry?.move||null;
 const previousPreview=carry?.newer?pending:null;pending=previousPreview;diagnostic=null;targetWidth=carry?.newer?carry.targetWidth:'';dirtyPreview=!!carry?.newer
 stage=r;if(manual)HXManual.setCommitted(!!r.manualUnsaved);limit=r.corner_limit;files.clear();desc=Object.fromEntries(r.detail_catalog.controls.map(c=>[c.id,c]))
 r.skin=[];r.roles.forEach((v,i)=>{if(v===10)r.skin.push(...r.mesh.Face.t.slice(i*3,i*3+3))})
 r.frame=resetView||!view.o.frame?HXView.frame(r.baseline.Face.v):view.o.frame
 const known=new Set(Object.values(groups).flatMap(g=>g[1]))
 if(Object.keys(desc).some(k=>!known.has(k)))throw Error('页面和控制表版本不符。')
 $('name').textContent=labels[r.label]||r.label
 $('name').title=$('name').textContent;$('total').textContent=Object.keys(desc).length+' 项 · 固定眉眼'
 $('revision').textContent=r.recipe.version+'　/　'+Object.keys(r.detail_values).length+' 项修形'
 $('output').hidden=true;lastPath=''
 if(resetView)view.reset()
 rebuild=null;tryOn=null;exitPhoto(false)
 makeFields();thumbs();if(!carry?.newer)show();else queuePrediction(false)
 let [mesh,preview]=await Promise.allSettled([
    api('surface',{stamp:r.stamp}).then(x=>HXOrbit.setup(r,x)),
    api('trial',{stamp:r.stamp})
 ])
 if(stage.stamp!==r.stamp||ticket!==stampTicket)return
 if(mesh.status==='fulfilled')rebuild=mesh.value
 if(preview.status==='fulfilled'){
    tryOn=preview.value.parts
    for(const p of Object.values(tryOn))p.double=true
 }
 if(!rebuild||!tryOn){
    mode='clay';alertText('材质预演未能加载，已显示素面。可拍摄真实结果。',true)
 }
 if(!carry?.newer||!dirty())show()
}
async function applyDetail(){
 const a=await api('lower',{stamp:stage.stamp,values:clean(draft),replace:true,commit:true})
 await adopt(a,false)
 alertText(a.proof?'已复开。眼眶与眉睫逐点一致。':'已恢复本轮修形前的底脸。')
}
$('commit').onclick=()=>run('固定眉眼，检查网格并复开',applyDetail)
$('open').onclick=async()=>{
 let lib=await run('检查可用配方',()=>api('state'))
 if(!lib)return
 $('library').replaceChildren(...[...lib.user,...lib.examples].sort().map(k=>new Option(k,k)))
 $('load').disabled=!$('library').options.length; $('chooser').showModal()
}
async function load(op,args){
 $('chooser').close();if(!safeLeave())return
 if(manual)await replaceAfterAuto();await run('重新生成底脸并校验坐标',async()=>{
    await api(op,args);await adopt(await api('lower_state'))
 })
}
$('base').onclick=()=>load('start',{source:'Base'})
$('load').onclick=()=>load('load',{name:$('library').value})
$('file').onchange=async e=>{
 const f=e.target.files[0];e.target.value='';if(!f)return
 try{
    if(f.size>500000)throw Error('仅支持小于 500 KB 的绘相 JSON 配方。')
    await load('import',{recipe:JSON.parse(await f.text())})
 }catch(err){$('chooser').close();alertText(err.message,true)}
}
$('exactExport').onclick=async()=>{
 if(manual&&!await settleAuto())return;
 return run('原样导出已提交整身', async()=>{
 if(!stage||dirty())throw Error('精确网格尚未准备好。')
 const out=await api('export',{stamp:stage.stamp,purpose:'exact'})
 lastPath=out.folder;$('outText').textContent='整身文件夹 '+lastPath;$('output').hidden=false;alertText('已原样导出整身')
})}
$('save').onclick=()=>{
 $('label').value=''
 $('saveInfo').textContent=stage.recipe.lowerFace?'保存底脸、修形增量、保护基准摘要与眼睫设置。请使用绘相 13.5 研究版重载。':'未应用下庭增量。此配方按原有格式保存。'
 $('saving').showModal()
}
$('download').onclick=()=>{
 const text=JSON.stringify(stage.recipe,null,2)+'\n',url=URL.createObjectURL(new Blob([text],{type:'application/json;charset=utf-8'}))
 const a=obj('a');a.download=($('label').value.trim()||'绘相面部').replace(/[\\/<>:?"*|]/g,'_')+'.hx.json'
 a.href=url;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000)
 $('saving').close()
}
$('store').onclick=()=>{
 const name=$('label').value.trim()
 if(!/^[\p{L}\p{N}_-]{1,60}$/u.test(name)){$('saveInfo').textContent='请输入由文字、数字、横线或下划线组成的新名称。';return}
 $('saving').close()
 run('另存到本机',async()=>{
    const result=await api('save',{stamp:stage.stamp,name})
    lastPath=result.file;$('outText').textContent='已保存到 '+lastPath;$('output').hidden=false;alertText('已保存 '+name)
 })
}
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(lastPath);alertText('已复制完整路径。')}catch(e){alertText(lastPath)}}
for(const b of document.querySelectorAll('[data-close]'))b.onclick=()=>b.closest('dialog').close()
let manualLeaving=false
const stashKey='HXManualLowerDraft'
if(manual){
 document.addEventListener('pointerdown',e=>{if(e.target.matches('input[type=range]'))sliderPointers.add(e.pointerId)},true);
 const endSlider=e=>{if(sliderPointers.delete(e.pointerId)&&dirty())scheduleAuto(100)};
 document.addEventListener('pointerup',endSlider,true);document.addEventListener('pointercancel',endSlider,true);
 document.addEventListener('change',e=>{if(e.target.matches('input')&&dirty())scheduleAuto(180)});
 window.addEventListener('blur',()=>{if(sliderPointers.size){sliderPointers.clear();scheduleAuto(150)}});
 $('toBody').hidden=false;$('full').textContent='修脸';
 $('center').title='重置视图 (Home)';view.onreset=()=>$('center').click();
 HXManual.installFiles({
  canUse:()=>!busy,
  load:async file=>{
   if(!safeLeave())return;
   await replaceAfterAuto();await run('正在载入完整配方',async()=>{
    if(file.size>500000)throw Error('请选择不超过 500 KB 的完整绘相 JSON。');
    await api('manual_import',{text:await file.text()});
    // Loading a complete file is not a face-only operation: land in the
    // ordinary body stage so the entire reconstructed character is visible.
    manualLeaving=true;HXManual.navigating();
    location.assign('/portrait?token='+encodeURIComponent(window.HXT)+'&view=body');
   });
  },
  newModel:async()=>{
   if(!safeLeave())return;
   await replaceAfterAuto();await run('正在建立原始底模',async()=>{
    await api('start',{source:'Base'});manualLeaving=true;HXManual.navigating();
    location.assign('/portrait?token='+encodeURIComponent(window.HXT)+'&view=body');
   });
  }
 });
 $('save').onclick=()=>{
   if(busy||!stage)return;
   HXManual.saveFile({
      name:stage.label==='Base'?'绘相配方':stage.label,
      prepare:async()=>{
       if(!await settleAuto())return;
       return run('正在准备完整配方',async()=>({stamp:stage.stamp,recipe:await api('manual_recipe',{stamp:stage.stamp})}));
      },
      markSaved:stamp=>api('manual_saved',{stamp})
   });
 };
 $('full').href='/portrait?token='+encodeURIComponent(window.HXT)+'&view=face';
}
function backToEditor(e){
 if(busy||!stage){e.preventDefault();alertText('请等待当前操作完成。',true);return}
 if(manual){
   e.preventDefault();
   const url=e.currentTarget.href;
   settleAuto().then(ok=>{
    if(!ok)return;
    manualLeaving=true;HXManual.navigating();sessionStorage.removeItem(stashKey);location.assign(url);
   });
   return;
 }
 if(dirty()){e.preventDefault();alertText('请先应用或放弃草稿。',true);return}
 if(stage.recipe.lowerFace){e.preventDefault();alertText('已应用保眼修形；调整体型会改变当前保护基准。请先另存配方，再整层归零、检查并应用，最后返回综合定型。',true)}
}
$('full').onclick=backToEditor
$('toBody').onclick=backToEditor
window.addEventListener('beforeunload',e=>{if(!manualLeaving&&dirty()){e.preventDefault();e.returnValue=true}})
run('载入初始面部',async()=>{
 const saved=await window.HXManual?.restore()
 if(saved)await api('import',{recipe:saved.base})
 let r=await api('lower_state')
 if(!r.ready){await api('start',{source:'Base'});r=await api('lower_state')}
 await adopt(r)
 if(saved){
   if(saved.draft){draft={...saved.draft.values};redraw()}
   HXManual.restored();alertText(saved.draft?'已恢复未应用草稿，请检查后应用。':'已恢复上次提交。')
 }else if(manual){
   const pending=sessionStorage.getItem(stashKey);
   if(pending){
      sessionStorage.removeItem(stashKey);
      const old=JSON.parse(pending);
      if(JSON.stringify(old.base)===JSON.stringify(stage.recipe)){
        draft={...old.draft};redraw();alertText('继续上次尚未应用的专项草稿。');
      }else alertText('底模已改变。旧专项草稿不自动套用到新基准，可从恢复工作找回原副本。',true);
   }
 }
})
})();
