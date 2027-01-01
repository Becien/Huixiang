/* Actual, front-image-relative rim editing. Slider values are dimensionless.
The drawing below is reprojected from the current face vertices on every change. */
'use strict'
function makeRimEditor(){
 const names={top:'上缘',inner:'内侧',bottom:'下缘',outer:'外侧'};
 const ink={top:'#8045a0',inner:'#275f9e',bottom:'#147263',outer:'#b34f46'};
 const props={length:'长度',curve:'弧度',angle:'角度'};
 const baseLash={style:'split',weight:0,length:0,angle:0,fan:0,lower:0};
 let info=null,side='both',edge='top',pane='shape',preset=null,guide=null,dials=[],drag=null,updating=false,neverEdited=true;
 function copyOf(x){return x?JSON.parse(JSON.stringify(x)):null}
 const studio=makeLashStudio(()=>guide,()=>info.rim4.lashes.studio,g=>{
    guide=g;changedLashes();preview(true)
 });
 function equivalent(a,b){
    if(a===b)return true;
    if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
    return Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>equivalent(a[k],b[k]));
 }
 function saved(){return {guide:copyOf(guide),side,pane,edge,preset,view:guideEnabled?'trial':socketCam?'socket':'original'}}
 function modified(){
   const original=state?.recipe?.lashGuide||null;
   if(!guide||!original)return guide===original?0:1;
   return equivalent(guide,original)?0:1
 }
 function camera(type){
    if(busy||!state?.ready)return;
    socketCam=type==='socket';guideEnabled=type==='trial';
    resetGuides();
    modeSet(socketCam?'socket':'live');
    if(guideEnabled)requestGuides();
    present();update()
 }
 function restore(q){
    if(!q)return;
    clearTarget();guide=copyOf(q.guide);side=q.side;pane=q.pane;edge=q.edge;preset=q.preset;drag=null;
    if(tab==='rim')camera(q.view);else resetGuides();
    renderDials()
 }
 function chip(label,fn){
    const b=el('button',label);b.type='button';b.onclick=fn;return b
 }
 function chosen(b,v){b.setAttribute('aria-pressed',String(!!v));b.classList.toggle('on',!!v)}
 function edgeKey(prop){return 'rim4.'+edge+'.'+prop}
 function read(which,prop){
    const k=edgeKey(prop);
    return (draft[k]||0)+(which==='both'?0:which==='left'?-1:1)*(draft[k.replace('rim4.','rim4diff.')]||0)
 }
 function assign(k,v){
    const n=Number(v.toFixed(8));if(!n)delete draft[k];else draft[k]=n;
 }
 function write(prop,v){
    const k=edgeKey(prop),d=k.replace('rim4.','rim4diff.');
    const l=side==='right'?read('left',prop):v,r=side==='left'?read('right',prop):v;
    assign(k,.5*(l+r));assign(d,.5*(r-l))
 }
 function shapeEdit(){
    preset=null;
    if(selectedStyles.eye){delete selectedStyles.eye;if(selectedFamily==='eye')selectedFamily=null}
    syncDesign()
 }
 function changedLashes(){
    resetGuides();guideFails=0;
    if(!guideEnabled||!(mode==='live'||(guide?.eyes&&['wire','gray'].includes(mode))))camera('trial')
 }
 function turnPage(p){
    pane=p;sync();
    if(p==='ink'){camera('trial');$('desc').textContent='调整试戴的睫带和尾翼，款式参数可保存。';$('focus').textContent='lashGuide'}
    else {camera('socket');notifyEdge()}
    $('rimBench').scrollTop=0;
 }
 function notifyEdge(action='可调整长度、弧度和角度。'){
    $('desc').textContent=({left:'画面左眼',right:'画面右眼',both:'双眼'})[side]+' · '+names[edge]+'　'+action;
    $('focus').textContent='rim4.'+edge
 }
 function chooseEdge(key){
    clearTarget();edge=key;pane='shape';renderDials();sync();notifyEdge();
 }
 function dial(parent,label,id,get,set,tip,kind='shape'){
    const row=el('div',null,'dial'),title=el('b',label),bar=el('input'),txt=el('input'),reset=el('button','↺','tiny');
    bar.type='range';txt.type='number';bar.id=id;txt.id=id+'_num';reset.type='button';
    bar.min=txt.min='-1';bar.max=txt.max='1';bar.step='0.005';txt.step='0.001';
    bar.setAttribute('aria-label',tip);txt.setAttribute('aria-label',tip+'数值');reset.setAttribute('aria-label','复位'+tip);
    row.title=tip;reset.title='复位 '+tip;row.append(title,bar,txt,reset);parent.append(row);
    function readout(){
        const n=Number(get().toFixed(4));if(document.activeElement!==txt)txt.value=n;
        bar.value=String(n);bar.setAttribute('aria-valuetext',n.toFixed(3));
        title.style.color=n!==0?'#155e52':'';
    }
    function alter(v,pointer=false){
        if(busy||!info||updating||!Number.isFinite(v))return readout();
        v=Math.min(1,Math.max(-1,v));
        if(Math.abs(v-get())<1e-8){txt.value=v;return}
        if(!pointer||!drag?.changed)remember();
        if(pointer&&drag)drag.changed=true;
        if(kind==='shape')shapeEdit();
        set(v);readout();txt.value=Number(v.toFixed(4));
        const axis=id==='rim_form'?'rim4.form':kind==='shape'?edgeKey(id.slice(4)):'lashGuide.'+id.slice(5);
        const control=state.controls.find(c=>c.id===axis);
        if(control){
           explain(control);
           if(id!=='rim_form')$('focus').textContent=axis+' · '+({left:'画面左眼',both:'双眼',right:'画面右眼'})[side]
        }else{
           $('desc').textContent=info.rim4.lashes.styles[guide.style]+'　'+tip+' '+Number(v.toFixed(3));
           $('focus').textContent=axis;
        }
        if(kind==='ink')changedLashes();
        preview(kind==='ink')
    }
    bar.onpointerdown=e=>{drag={pointer:e.pointerId,changed:false}};
    bar.onpointerup=bar.onlostpointercapture=bar.onpointercancel=bar.onchange=()=>{drag=null};
    bar.oninput=()=>alter(bar.valueAsNumber,!!drag);
    txt.onchange=()=>{if(!Number.isFinite(txt.valueAsNumber)){txt.value=get();return}alter(txt.valueAsNumber)};
    reset.onclick=()=>alter(0);
    dials.push(readout)
 }
 function renderDials(){
    if(!info)return;
    dials=[];const sliders=$('rimSliders'),weight=$('rimForm'),inkSliders=$('inkSliders');
    sliders.replaceChildren();weight.replaceChildren();inkSliders.replaceChildren();
    for(const [key,label]of Object.entries(props)){
        dial(sliders,label,'rim_'+key,()=>read(side,key),v=>write(key,v),names[edge]+label)
    }
    dial(weight,'四边特征','rim_form',()=>draft['rim4.form']||0,v=>assign('rim4.form',v),'整体四边特征');
    for(const [k,label]of Object.entries(info.rim4.lashes.axes)){
        dial(inkSliders,label,'lash_'+k,()=>guide?.[k]||0,v=>{guide={...baseLash,...(guide||{}),[k]:v}},label,'ink');
    }
    sync()
 }
 function fromPreset(p){
    if(!info||busy)return;
    remember();shapeEdit();clearTarget();
    for(const k of info.rim4.managed)delete draft[k];
    Object.assign(draft,p.values);preset=p.id;
    preview();
    $('desc').textContent=p.name+'　'+p.help;
    $('focus').textContent='眼眶预设 · 双眼';
    tell('已预演'+p.name+'，可继续调整四边。')
 }
 const pickFile=$('lashInput');
 let permit=null;
 const writer=()=>window.HXShared?.writerEpoch()??null;
 function validRead(t){
    return t&&state?.stamp===t.stamp&&!busy&&!layerLocked()&&!compare&&writer()===t.epoch&&
        (!window.HXShared||HXShared.writable())&&equivalent(t.guide,guide)
 }
 $('lashImport').onclick=()=>{
    if(!info||!state?.ready||busy||layerLocked()||compare)return;
    permit={stamp:state.stamp,epoch:writer(),guide:copyOf(guide)};
    pickFile.value='';pickFile.click()
 };
 pickFile.onchange=async()=>{
    const file=pickFile.files[0],token=permit;permit=null;pickFile.value='';
    if(!file)return;
    try{
       if(!validRead(token))throw Error('当前面部或控制权已更新，请重新选择睫型。');
       if(file.size>500000)throw Error('睫型文件过大。');
       const doc=JSON.parse((await file.text()).replace(/^\uFEFF/,''));
       const raw=doc?.lashGuide??doc?.recipe?.lashGuide;
       if(!raw||!raw.style)throw Error('未找到睫型，支持独立睫型、lashes.json 或带睫型的绘相配方。');
       if(!validRead(token))throw Error('选择期间面部已改变，请重新选择。');
       const check=await api('trial',{stamp:token.stamp,lashes:raw,checkLashes:true});
       if(!validRead(token)||check.stamp!==token.stamp||!check.lashGuide)throw Error('试配已过期，请重新选择。');
       if(equivalent(check.lashGuide,guide)){tell('当前已是这个睫型。');return}
       remember();guide=copyOf(check.lashGuide);
       $('lashBlink').value=0;studio.receive(null);changedLashes();preview(true);
       tell('已载入睫型，保留原有眼眶、五官与体型。')
    }catch(e){tell(e.message,true)}
 };
 $('lashSave').onclick=()=>{
    if(!guide||busy||layerLocked())return;
    const data=JSON.stringify({schema:'huixiang.lash/1',lashGuide:guide},null,2);
    const objectURL=URL.createObjectURL(new Blob([data],{type:'application/json'}));
    const a=el('a');a.href=objectURL;a.download='Lash_'+guide.style+'.lash.json';a.click();
    setTimeout(()=>URL.revokeObjectURL(objectURL),12000);
 };
 function lashStyle(k){
    if(busy||!info)return;
    remember();guide=k?{...baseLash,...(guide||{}),style:k}:null;
    if(guide){
       const defaults=info.rim4.lashes.studio.profiles[k];
       if(defaults)guide.eyes={left:copyOf(defaults),right:copyOf(defaults)};
       else delete guide.eyes;
    }
    $('lashBlink').value=0;studio.receive(null);changedLashes();preview(true);
    $('desc').textContent=k?info.rim4.lashes.styles[k]+'　可单独调整主带、眼尾、分叉与下睫。':'已清除自定睫带。';
    $('focus').textContent='lashGuide.style';
    if(!k)tell('已清除自定款式，回到原试戴设置。')
 }
 function glyph(style){
    const svg=chartNode('svg',{viewBox:'0 0 108 36','aria-hidden':'true'});
    const tint='#543e65';
    const shapes={
      halo:'M10 25 Q34 -4 67 11 L76 5 L74 13 L83 20 L100 16 L78 30 Q49 -4 10 25',
      dew:'M7 25 Q37 -5 59 12 L64 3 L66 14 Q81 18 90 30 L77 26 Q53 1 7 25',
      dash:'M8 18 L19 11 Q45 8 75 11 L104 17 L80 17 L74 29 L74 18 Q42 13 8 18',
      prism:'M5 23 L18 12 L13 6 L23 11 Q36 5 48 10 L55 1 L55 10 L69 14 L79 9 L77 16 L104 14 L82 19 L90 25 L77 22 L72 29 Q47 7 5 23',
      lune:'M7 25 Q32 -3 64 11 L69 4 L69 12 L79 17 L90 13 L85 19 L96 21 L77 30 Q46 -6 7 25',
      flight:'M4 23 Q35 -1 56 11 Q66 12 73 5 L70 13 Q83 18 105 8 Q84 17 76 29 Q53 4 4 23',
      silk:'M5 24 Q35 0 63 12 L72 9 L67 14 L100 19 Q79 19 71 28 Q56 5 5 24',
      bouquet:'M6 25 L16 13 L9 9 L21 11 Q44 2 56 9 L62 2 L61 10 L71 7 L77 3 L74 12 L89 8 L84 15 L104 12 L76 30 Q52 4 6 25',
      swept:'M6 22 Q37 0 72 12 Q80 13 100 2 Q84 13 76 28 L75 18 Q43 6 6 22',
      split:'M6 22 Q28 6 61 11 Q72 11 85 5 Q82 10 78 12 Q88 14 99 11 Q83 20 75 29 L74 18 Q40 7 6 22',
      fan:'M7 23 Q30 5 46 11 Q52 11 63 4 L61 10 Q71 12 81 6 L78 11 Q88 13 98 8 Q93 15 86 20 L74 31 L76 20 Q44 8 7 23',
      level:'M6 21 Q27 5 59 11 Q79 15 102 14 Q91 17 77 28 L77 19 Q41 8 6 21'};
    svg.append(chartNode('path',{d:'M7 22 L24 30 Q53 35 68 29 L79 17',fill:'none',stroke:'#b88e95','stroke-width':1.25}));
    svg.append(chartNode('path',{d:shapes[style],fill:tint}));return svg
 }
 let controlSchema='';
 function init(r,background=false){
    info=r;
    // Measurements are per-stamp; the UI/catalog is not. Leave typed targets,
    // expanded details, preset, focus and scroll intact across exact solves.
    const schema=JSON.stringify([r.rim4.styles.map(s=>[s.id,s.name,s.help]),r.rim4.lashes]);
    if(background&&schema===controlSchema&&dials.length){sync();return}
    controlSchema=schema;if(!background)clearTarget();
    const sets=$('rimPresets'),tabs=$('rimTabs'),looks=$('lashLooks');
    sets.replaceChildren();tabs.replaceChildren();looks.replaceChildren();$('lashOld').replaceChildren();
    for(const item of r.rim4.styles){
       const b=chip(item.name,()=>fromPreset(info.rim4.styles.find(v=>v.id===item.id)));b.dataset.preset=item.id;b.title=item.help;sets.append(b)
    }
    for(const key of ['top','inner','bottom','outer']){
       const b=chip(names[key],()=>chooseEdge(key));b.dataset.edge=key;b.style.setProperty('--tag',ink[key]);tabs.append(b)
    }
    for(const [key,label]of Object.entries(r.rim4.lashes.styles)){
       const b=chip('',()=>lashStyle(key));b.dataset.lash=key;b.append(glyph(key),el('span',label));(r.rim4.lashes.studio.profiles[key]?looks:$('lashOld')).append(b)
    }
    renderDials();draw()
 }
 const metrics=[['wantLength','length_mm'],['wantBow','bow_mm'],['wantAngle','angle_deg']];
 function clearTarget(){
    for(const [id]of metrics)$(id).value=''
 }
 async function fitMeasure(){
    if(!state?.ready||busy||!info)return;
    if(changed(state.native,native).length)return tell('请先检查并应用原生改动，再在新基座上微调。',true);
    let target={edge};
    for(const [id,k]of metrics){
       const input=$(id);
       if(input.validity.badInput)return tell('请输入有效数值。',true);
       if(!input.value)continue;
       if(!Number.isFinite(input.valueAsNumber)||input.validity.rangeUnderflow||input.validity.rangeOverflow)
           return tell('目标应为实际毫米或度数，弦长必须大于零。',true);
       target[k]=input.valueAsNumber
    }
    if(Object.keys(target).length<2)return tell('请填写至少一个目标尺寸。');
    const previous=state.stamp;
    const r=await run('计算眶缘尺寸',async()=>api('rim_target',{stamp:previous,values:norm(draft),side,target}));
    if(!r||previous!==state?.stamp)return;
    if(changed(r.values,draft).length){remember();shapeEdit();draft={...r.values}}
    clearTarget();notifyEdge('已按目标尺寸预演，检查并应用后请复核实测值。');
    tell('已预演'+({left:'画面左眼',right:'画面右眼',both:'双眼'})[side]+names[edge]+'。请确认应用后的实测值。');
    preview()
 }
 $('metricApply').onclick=fitMeasure;
 $('metricInputs').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();fitMeasure()}};
 function draw(){
    if(!info||!state?.ready||tab!=='rim')return;
    const data=compare?state.baseline.Face.v:current||state.mesh.Face.v,
      svg=$('rimChart'),batch=info.applied.rim4,groups=info.rim4.segments;
    svg.replaceChildren();
    const table=el('table'),header=el('tr');
    for(const t of [names[edge],'弦长','弧高','角度'])header.append(el('th',t));
    table.append(header);
    const rows=[];
    let compareEyes=['left','right'].map(which=>{
      const ids=batch[which].ring;
      const points=ids.map(i=>[data[3*i],data[3*i+2]]);
      let lo=[0,1].map(j=>Math.min(...points.map(p=>p[j]))),
          hi=[0,1].map(j=>Math.max(...points.map(p=>p[j])));
      return {points,which,width:hi[0]-lo[0],height:hi[1]-lo[1],cx:(hi[0]+lo[0])*.5,cy:(hi[1]+lo[1])*.5}
    });
    const scale=Math.min(124/Math.max(1,...compareEyes.map(m=>m.width)),74/Math.max(1,...compareEyes.map(m=>m.height)));
    for(const [i,geometry] of compareEyes.entries()){
        const {points,which,cx,cy}=geometry,sign=i===0?-1:1;
        const cxPix=i===0?77:231;
        const plot=([x,z])=>[cxPix+scale*(x-cx),40-scale*(z-cy)];
        const op=side==='both'||side===which?1:.56;
        const all=points.map(plot);
        svg.append(chartNode('polygon',{points:all.map(p=>p.join(',')).join(' '),fill:'#e0e9e5'}));
        for(const region of groups){
            const chosen=region.id===edge,ids=region.stations;
            const line=ids.map(j=>plot(points[j]));
            const d='M'+line.map(p=>p.join(',')).join('L');
            const g=chartNode('path',{d,fill:'none',stroke:ink[region.id],'stroke-width':chosen?4:2,
               'stroke-linecap':'round','stroke-linejoin':'round',opacity:op,'data-edge':region.id});
            const hit=chartNode('path',{d,fill:'none',stroke:'transparent','stroke-width':11,style:'cursor:pointer'});
            const title=chartNode('title',{});title.textContent=region.name;hit.append(title);
            hit.onclick=g.onclick=()=>{if(side!=='both')side=which;chooseEdge(region.id)};
            svg.append(g,hit);
            if(chosen){
                const p=line[0],q=line.at(-1);
                svg.append(chartNode('line',{x1:p[0],y1:p[1],x2:q[0],y2:q[1],stroke:'#455c57','stroke-width':1,'stroke-dasharray':'3 3'}));
                for(const pos of [p,q])svg.append(chartNode('circle',{cx:pos[0],cy:pos[1],r:3,fill:'#fff',stroke:ink[region.id],'stroke-width':1.2}));
                const raw=ids.map(j=>[sign*points[j][0],points[j][1]]),a=raw[0],b=raw.at(-1);
                const x=b[0]-a[0],y=b[1]-a[1],L=Math.hypot(x,y),angle=Math.atan2(y,x)*180/Math.PI;
                const orient=['top','outer'].includes(edge)?1:-1;
                const sag=raw.map(([u,v])=>orient*(-y*(u-a[0])+x*(v-a[1]))/Math.max(L,.0001)).reduce((l,r)=>Math.abs(r)>Math.abs(l)?r:l,0);
                const row=el('tr');if(op===1){row.className='hot';rows.push([L,sag,angle])}
                for(const val of [i===0?'画面左':'画面右',L.toFixed(2),sag.toFixed(2),angle.toFixed(1)+'°'])row.append(el('td',val));
                table.append(row)
            }
        }
        const label=chartNode('text',{x:cxPix,y:96,'font-size':11,'text-anchor':'middle',fill:'#3c5e56'});
        label.textContent=i===0?'画面左眼':'画面右眼';svg.append(label)
    }
    for(const [i,[id]]of metrics.entries()){
       $(id).placeholder=rows.length?(rows.reduce((a,r)=>a+r[i],0)/rows.length).toFixed(i===2?1:2):'';
    }
    $('metricApply').textContent='预演'+({both:'双眼',left:'画面左眼',right:'画面右眼'})[side]+names[edge]+'尺寸';
    $('rimMeasure').replaceChildren(table,el('p','正视投影 · 长度与弧高以毫米计，弧高向外为正。'));
    $('rimRead').textContent=compare?'基座眶孔':current?'草稿 · 26 点实际开边':'已应用 · 26 点实际开边';
 }
 function sync(){
    const active=tab==='rim';
    $('rimBench').hidden=!active;$('items').hidden=active;
    $('search').hidden=active;$('group').hidden=active;
    $('rimBench').inert=busy||!state?.ready||!info;
    $('toRim').disabled=busy||!state?.ready||!info;
    $('face').classList.toggle('socket',mode==='socket');
    if(!active)return;
    $('count').textContent=pane==='ink'?'睫毛造型':'四边 × 三项';
    $('rimInk').hidden=pane!=='ink';$('rimShape').hidden=pane!=='shape';
    $all('#rimPane button').forEach(b=>chosen(b,b.dataset.group===pane));
    $all('#rimTabs button').forEach(b=>chosen(b,b.dataset.edge===edge));
    $all('#rimSide button').forEach(b=>chosen(b,b.dataset.target===side));
    $all('#rimPresets button').forEach(b=>chosen(b,b.dataset.preset===preset));
    $all('[data-lash]').forEach(b=>chosen(b,b.dataset.lash===guide?.style));
    $('rimChart').parentNode.hidden=pane==='ink'&&!!guide?.eyes;
    if(pane==='ink'&&info){studio.sync();if(guide&&!guide.eyes)$('lashClassic').open=true}
    $('rimSym').disabled=side==='both';$('rimInkClear').disabled=!guide;$('lashSave').disabled=!guide;
    chosen($('rimBare'),socketCam);chosen($('rimTry'),!socketCam&&guideEnabled);chosen($('rimOriginal'),!socketCam&&!guideEnabled);
    const diff=Object.keys(props).some(p=>Math.abs(read('left',p)-read('right',p))>.00001);
    $('rimNote').textContent=side==='both'&&diff?'所选边左右不同。显示两眼均值，拖动时仅此项同步至两眼。':(side==='both'?'两眼镜像调整。':'单眼局部调整，四边特征和预设始终用于双眼。')+'上、下缘从眼头朝眼尾计。内外侧从上往下计。两端与邻边相连。';
    updating=true;try{for(const fn of dials)fn()}finally{updating=false}
    draw()
 }
 function useTab(section){
    if(busy||!state?.ready)return;
    if(section==='ink'||section==='shape')pane=section;
    selectTab('rim');sync();
    camera(pane==='ink'?'trial':'socket');
    if(pane==='shape'){view.reset();view.yaw(0);present()}
 }
 $('toRim').onclick=useTab;
 $('rimBare').onclick=()=>camera('socket');$('rimTry').onclick=()=>camera('trial');$('rimOriginal').onclick=()=>camera('original');
 $('rimClose').onclick=lookEyes;
 $all('#rimPane button').forEach(b=>b.onclick=()=>turnPage(b.dataset.group));
 $all('#rimSide button').forEach(b=>b.onclick=()=>{clearTarget();side=b.dataset.target;sync();notifyEdge()});
 $('rimReset').onclick=()=>{remember();shapeEdit();for(const k of Object.keys(props))write(k,0);notifyEdge('已复位这条边的三个参数。');preview()};
 $('rimSym').onclick=()=>{
    if(side==='both')return;
    remember();shapeEdit();const src=side;side='both';
    for(const k of Object.keys(props))write(k,read(src,k));
    side=src;notifyEdge('已把这条边的三个参数同步到另一只眼。');preview()
 };
 $('lashMatch').onclick=()=>{
    if(!guide?.eyes||!info||busy||layerLocked()||compare)return;
    remember();shapeEdit();clearTarget();
    for(const k of Object.keys(draft))if(k.startsWith('rim4.')||k.startsWith('rim4diff.'))delete draft[k];
    Object.assign(draft,info.rim4.lashes.studio.pairedRims[guide.style]);
    $('lashBlink').value=0;changedLashes();preview();
    tell('已套用配套双眼眶，替换两侧四边及左右差，可撤销。')
 };
 $('rimInkClear').onclick=()=>lashStyle(null);
 return {
   init,draw,sync,useTab,saved,restore,modified,
   lashChart:studio.receive,onlyLashes:studio.only,closure:studio.closure,
   current:()=>copyOf(guide),
   load:(r,background)=>{if(!background){info=null;preset=null}if(!background?.newer)guide=copyOf(r.recipe.lashGuide);if(!background&&guide&&!socketCam)guideEnabled=true},
   undoLash:()=>{guide=copyOf(state.recipe.lashGuide);preset=null;resetGuides()},
   clear:()=>{guide=null;preset=null;resetGuides()},
   manual:k=>{if(info&&info.rim4.managed.includes(k))preset=null},
   newGroup:()=>{preset=null},
   presetReset:()=>{preset=null}
 }
}
