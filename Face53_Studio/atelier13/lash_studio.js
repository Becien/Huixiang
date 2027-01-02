/* Studio blades are edited in the same temple-local coordinates as Python.
   The SVG draws the actual returned rails and their controls, never a second
   model of the eyelid. Camera and selection are deliberately not recipe data. */
'use strict'
function tintTestLids(face,lids,roles){
 // Sample the visible side of the real skin at the socket. The opening has
 // no UV surface of its own, so continue the neighbouring colours across it.
 if(!face?.look||!lids||lids.tintSource===face.look)return;
 const {v,t,look}=face,n=HXView.normals(v,t),samples=new Map();
 for(let k=0;k<t.length;k++){
    const tri=Math.floor(k/3),id=t[k],mat=look.faces[tri];
    if(!mat||roles[tri]!==10||samples.has(id))continue;
    const i=id*3,x=n[i],y=n[i+1],z=n[i+2];
    const l=Math.min(1,Math.max(0,(.388*x-.661*y+.646*z+.55)/1.4));
    const rgb=new Uint8ClampedArray(4);
    look.paint(mat,rgb,0,look.uv[k*2],look.uv[k*2+1],l*l*(3-2*l),(1-Math.abs(y))**3,z);
    samples.set(id,[v[i],v[i+1],v[i+2],rgb[0],rgb[1],rgb[2]]);
 }
 const pts=lids.v,skin=Array.from(samples.values());
 for(let i=0;i<pts.length;i+=3){
    let r=0,g=0,b=0,sum=0;
    for(const p of skin){
       const d=(p[0]-pts[i])**2+(p[1]-pts[i+1])**2+(p[2]-pts[i+2])**2;
       if(d>1156)continue;
       const w=1/((d+3)*(d+3));r+=p[3]*w;g+=p[4]*w;b+=p[5]*w;sum+=w
    }
    if(sum>0){lids.color[i]=r/sum;lids.color[i+1]=g/sum;lids.color[i+2]=b/sum}
 }
 lids.tintSource=face.look
}
function makeLashStudio(read, catalog, change){
 const box=$('lashStudio'),plot=$('lashPlot'),fields=$('lashFields');
 const copy=x=>JSON.parse(JSON.stringify(x));
 const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
 const round=x=>Number(x.toFixed(5));
 const names={upper:'上副睫',under:'内副睫',lower:'下副睫'};
 let scope='both',section='upper',index=0,charts=null,key='',drag=null,buttons=[],focus='';
 const side=()=>scope==='both'?'right':scope;
 const sides=()=>scope==='both'?['left','right']:[scope];
 const cfg=()=>read()?.eyes?.[side()];
 const pick=(o,path)=>path.split('.').reduce((a,k)=>a?.[k],o);
 function set(o,path,v){const a=path.split('.'),last=a.pop();for(const k of a){if(o?.[k]==null)return;o=o[k]}o[last]=v}
 const allowed=()=>!!cfg()&&!busy&&!compare&&!layerLocked()&&(!window.HXShared||HXShared.writable());
 function mark(b,on){b.setAttribute('aria-pressed',String(on));b.classList.toggle('on',on)}
 function button(txt,fn,cl){const b=el('button',txt,cl);b.type='button';b.onclick=fn;return b}
 function commit(mutator,first=true,force=false){
    if(!allowed())return;
    const g=copy(read());
    for(const s of sides())mutator(g.eyes[s],s);
    if(JSON.stringify(g)===JSON.stringify(read()))return;
    if(first)remember();
    if(force)key='';
    change(g);sync();
 }
 function edit(values,first=true,force=false){
    commit(d=>{
        for(const [path,value] of Object.entries(values))set(d,path,value);
        if('start' in values)d.start=round(Math.min(d.start,d.end-.12));
        if('end' in values)d.end=round(Math.max(d.end,d.start+.12));
        const t=d.tufts[index];
        if(t&&Math.hypot(t.dx,t.dz)<.025)t.dz=t.kind==='upper'?.025:-.025;
    },first,force)
 }
 function row(label,path,limits,tip){
    const part=el('label',null,'dial'),name=el('b',label),bar=el('input'),txt=el('input');
    const [a,b]=limits;bar.type='range';txt.type='number';
    bar.dataset.lashField=path;txt.dataset.lashNumber=path;
    for(const q of [bar,txt]){
        q.min=a;q.max=b;q.step=.001;q.setAttribute('aria-label',label+(q===txt?'数值':''));
    }
    part.title=tip||label;let changing=false;
    function refresh(){
       const x=pick(cfg(),path);if(!Number.isFinite(x))return;
       bar.value=x;if(document.activeElement!==txt)txt.value=Number(x.toFixed(4));
       part.classList.toggle('lsActive',path===focus);
    }
    const reset=button('↺',()=>{
       const p=catalog().profiles[read().style],m=cfg().tufts[index];
       const fallback=m?catalog().defaults[m.kind]?.[path.split('.').pop()]:undefined;
       const v=(m&&path.startsWith('tufts.')&&m.kind!==p.tufts[index]?.kind)?fallback:pick(p,path)??fallback;
       if(Number.isFinite(v))edit({[path]:v});
    },'tiny');
    reset.title='复位'+label;reset.setAttribute('aria-label',reset.title);
    part.append(name,bar,txt,reset);fields.append(part);buttons.push(refresh);
    bar.oninput=()=>{focus=path;edit({[path]:round(bar.valueAsNumber)},!changing);changing=true;refresh()};
    bar.onchange=bar.onpointerup=bar.onpointercancel=()=>{changing=false};
    txt.onchange=()=>{
       const v=txt.valueAsNumber;if(Number.isFinite(v))edit({[path]:round(clamp(v,a,b))});
       txt.value=pick(cfg(),path);
    };
    refresh()
 }
 function checkbox(label,path){
    const b=el('input');b.type='checkbox';b.dataset.lashField=path;
    const wrapper=el('label',null,'lsCheck');wrapper.append(b,document.createTextNode(label));
    b.onchange=()=>edit({[path]:b.checked},true,true);
    b.checked=!!pick(cfg(),path);fields.append(wrapper);
 }
 function newTuft(kind){
    if(sides().some(s=>read().eyes[s].tufts.length>=catalog().maxTufts)){tell('已达到单侧副睫数量上限。',true);return}
    const slot=cfg().tufts.length;
    commit(d=>{
       const t=copy(catalog().defaults[kind]);
       const points=Array.from({length:19},(_,i)=>.12+i*.045);
       const gap=x=>Math.min(.42,...d.tufts.filter(p=>p.kind===kind&&p.enabled).map(p=>Math.abs(x-p.at)));
       points.sort((a,b)=>gap(b)-gap(a)||Math.abs(a-.7)-Math.abs(b-.7));
       t.at=round(points[0]);d.tufts.push(t)
    },true,true);
    index=slot;key='';sync()
 }
 function drawFields(){
    fields.replaceChildren();buttons=[];
    const d=cfg(),c=catalog(),l=c.limits;
    if(section==='upper'){
       row('内缘弧高','arch',l.arch,'沿内缘中部抬高或压低，保留眼头和尾钩。');
       row('眼内覆盖','seat',l.seat,'正值沿局部法线向眼孔内移动。只移动睫带，不改变皮肤眼眶。');
       ['近内角','内段','中央','外段','近眼尾'].forEach((name,i)=>row(name,'upper.'+i,l.upper));
       for(const [name,k] of [['眼头延伸','toe'],['翼尖外展','wingX'],['翼尖高低','wingZ'],['转折位置','pivot'],['尾钩长度','hook'],['脊线前凸','relief']])row(name,k,l[k]);
    }else if(section==='lower'){
       checkbox('显示下睫主带，关闭后仍可保留短束','showLower');
       if(d.showLower){
          row('起点','start',l.start);row('止点','end',l.end);
          ['内段','中央','外段'].forEach((name,i)=>row(name,'lower.'+i,l.lower))
       }
    }else{
       const add=el('div',null,'lsAdd');
       for(const [kind,name] of Object.entries(names)){
          const b=button('＋'+name,()=>newTuft(kind));b.dataset.addTuft=kind;add.append(b);
       }
       fields.append(add);
       const list=el('div',null,'lsList');
       d.tufts.forEach((item,i)=>{
         const b=button((item.enabled?'':'◌ ')+(i+1)+' '+names[item.kind],()=>{index=i;focus='';sync()});
         b.dataset.tuft=i;mark(b,i===index);list.append(b)
       });
       fields.append(list);
       const t=d.tufts[index];if(!t)return;
       const prefix='tufts.'+index+'.';
       const shape=el('div',null,'pills');
       for(const [type,name] of Object.entries(c.sections)){
          const b=button(name,()=>edit({[prefix+'section']:type},true,true));
          b.dataset.sectionShape=type;mark(b,t.section===type);shape.append(b)
       }
       fields.append(shape);
       const remove=button('移除这束',()=>{commit(p=>p.tufts.splice(index,1),true,true)},'link');
       remove.id='lashRemove';fields.append(remove);checkbox('显示选中副睫',prefix+'enabled');
       for(const [name,k] of [['根部位置','at'],['向外伸展','dx'],['垂直伸展','dz'],['根部宽度','width'],['弯曲','bend'],['前翘','lift']])row(name,prefix+k,c.tuftLimits[k]);
    }
    fields.append(el('p','宽度和位移以当前眼孔宽度为单位。外展正值向太阳穴，高低正值向上。','lsUnits'))
 }
 let transform=null;
 function frame(chart){
    const all=[...chart.rim,...chart.paths.flatMap(p=>p.path)];
    const minX=Math.min(-.21,...all.map(p=>p[0]))-.048,maxX=Math.max(1.46,...all.map(p=>p[0]))+.048;
    const minZ=Math.min(-.32,...all.map(p=>p[1]))-.055,maxZ=Math.max(.54,...all.map(p=>p[1]))+.055;
    const s=Math.min(352/(maxX-minX),207/(maxZ-minZ));
    return {scale:s,x:(maxX+minX)*.5,z:(minZ+maxZ)*.5,sign:side()==='left'?-1:1}
 }
 function map([x,z]){const f=transform;return [178+(x-f.x)*f.scale*f.sign,106-(z-f.z)*f.scale]}
 function local(e){
    const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(plot.getScreenCTM().inverse()),f=transform;
    return [f.x+(p.x-178)/f.scale*f.sign,f.z-(p.y-106)/f.scale]
 }
 function draw(){
    const chart=charts?.[side()];
    if(!chart||!cfg()||box.hidden)return;
    if(!drag||!transform)transform=frame(chart);
    const part=document.createDocumentFragment();
    function path(points,fill,stroke='none',dashed=false){
       const p=chartNode('path',{d:'M'+points.map(x=>map(x).join(' ')).join(' L')+(dashed?'':' Z'),fill,stroke,'stroke-width':1});
       if(dashed)p.setAttribute('stroke-dasharray','3 2');
       part.append(p);return p
    }
    path(chart.rim,'#fff','#92b5ad');
    const primary=chart.paths.filter(k=>!k.id.startsWith('tufts.'));
    for(const group of chart.paths){
       const tuft=group.id.startsWith('tufts.');
       const selected=tuft&&section==='tufts'&&group.id==='tufts.'+index;
       const shape=path(group.path,selected?'#b36931':tuft?'#715375':'#45324f');
       if(tuft){shape.dataset.part=group.id;shape.style.cursor='pointer'}
    }
    for(const a of primary)path(a.path.slice(0,a.path.length/2),'none','#319280',true);
    for(const node of chart.nodes){
       const id=node.id;
       if(section==='tufts'? !id.startsWith('tufts.'+index+'.'):
          section==='lower'? !(id.startsWith('lower.')||['start','end'].includes(id)):
          !(id.startsWith('upper.')||['wing','hook','toe','arch','seat'].includes(id)))continue;
       if(node.origin)path([node.origin,node.pos],'none','#cb8452',true);
       const [x,y]=map(node.pos);
       const h=chartNode('g',{'data-control':id,'aria-label':id});
       h.append(chartNode('circle',{cx:x,cy:y,r:9,fill:'transparent'}));
       const selected=drag?.node.id===id||focus===id;
       h.append(chartNode('circle',{cx:x,cy:y,r:selected?5.5:4.6,fill:selected?'#fdca65':node.origin?'#ea9960':'#218374',stroke:'#ffffff','stroke-width':1.4}));
       part.append(h)
    }
    plot.replaceChildren(part)
 }
 function nearest(poly,point,stops){
    let best=Infinity,result=0;
    for(let j=1;j<poly.length;j++){
      const a=poly[j-1],b=poly[j],dx=b[0]-a[0],dy=b[1]-a[1];
      const u=clamp(((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy||1),0,1);
      const dist=Math.hypot(a[0]+u*dx-point[0],a[1]+u*dy-point[1]);
      if(dist<best){best=dist;result=stops?stops[j-1]*(1-u)+stops[j]*u:(j-1+u)/(poly.length-1)}
    }
    return result
 }
 plot.onpointerdown=e=>{
    if(!allowed()||drag||e.button!==0)return;
    if($('lashBlink').valueAsNumber){$('lashOpen').click();return}
    const hit=e.target.closest('[data-control]')?.dataset.control;
    if(!hit){
       const a=e.target.dataset.part;
       if(a){section='tufts';index=Number(a.split('.')[1]);sync()}
       return
    }
    const chart=charts?.[side()],node=chart?.nodes.find(p=>p.id===hit);
    if(!node)return;
    e.preventDefault();plot.setPointerCapture(e.pointerId);sliderPointers.add(e.pointerId);
    focus=hit;drag={node,chart,id:e.pointerId,point:local(e),base:copy(cfg()),changed:false};
    draw()
 };
 plot.onpointermove=e=>{
    if(!drag||drag.id!==e.pointerId||!allowed())return;
    const {node,chart,base}=drag,field=node.id;
    const [x,z]=local(e),dx=x-drag.point[0],dz=z-drag.point[1],v={};
    if(!drag.changed&&Math.hypot(dx,dz)<.002)return;
    const coord=[node.pos[0]+dx,node.pos[1]+dz];
    const put=(key,value)=>{
       const a=key.split('.');
       const range=a[0]==='tufts'?catalog().tuftLimits[a[2]]:catalog().limits[a[0]];
       v[key]=round(clamp(value,...range))
    };
    if(node.axis){
       const [a,b]=node.axis;
       put(field,pick(base,field)+(a*dx+b*dz)/(a*a+b*b))
    }else if(field==='wing'){
       put('wingX',base.wingX+dx/(1+.32*read().length));put('wingZ',base.wingZ+dz)
    }else if(field==='start'||field==='end'){
       put(field,nearest(chart.rim.slice(0,15),coord,chart.lowerU))
    }else if(field==='hook'){
       put(field,nearest(node.line,coord))
    }else if(field.endsWith('.root')){
       const low=node.kind==='lower';
       put('tufts.'+index+'.at',nearest(low?chart.rim.slice(0,15):chart.upperRail,coord,low?chart.lowerU:null))
    }else if(field.endsWith('.tip')){
       const t=base.tufts[index],prefix='tufts.'+index+'.';
       put(prefix+'dx',t.dx+dx/node.scale[0]);put(prefix+'dz',t.dz+dz/node.scale[1])
    }else return;
    edit(v,!drag.changed);drag.changed=true;
 };
 function end(e){
    if(!drag||e.pointerId!==drag.id)return;
    sliderPointers.delete(drag.id);drag=null;draw();
    if(standalone&&delta())scheduleAuto(200)
 }
 plot.onpointerup=plot.onpointercancel=plot.onlostpointercapture=end;
 function sync(){
    const d=cfg();
    box.hidden=!d;
    if(!d){$('lashBlink').value=0;$('lashIsolate').checked=false;charts=null;key='';plot.replaceChildren();return}
    const split=read().eyes.left.tufts.map(t=>t.kind).join()!==read().eyes.right.tufts.map(t=>t.kind).join();
    if(section==='tufts'&&scope==='both'&&split){scope='right';tell('两眼副睫排布不同，已切换到画面右眼，可选择另一眼单独调整。')}
    index=Math.min(index,Math.max(0,d.tufts.length-1));
    const k=[read().style,scope,section,index,d.showLower,d.tufts.map(t=>t.kind+t.enabled+t.section).join(',')].join('|');
    if(k!==key){key=k;drawFields()}
    $all('#lashSides button').forEach(b=>mark(b,b.dataset.eye===scope));
    $all('#lashSections button').forEach(b=>mark(b,b.dataset.section===section));
    $('lashMirror').disabled=scope==='both';
    $('lashEyeTitle').textContent=({both:'双眼联调 · 图示右眼',left:'画面左眼',right:'画面右眼'})[scope]+(charts?.[side()]?' · '+charts[side()].width.toFixed(1)+' mm':'');
    $('lashHint').textContent=({upper:'虚线为内缘。中央点调弧高，靠外点调覆盖，橙点改翼尖。',lower:'拖两端改覆盖，拖中间三点改粗细。',tufts:'点选副睫，绿点移根部，橙点拉梢端。'})[section];
    $('lashOnly').disabled=$('lashIsolate').checked;
    $('lashWire').textContent=mode==='wire'?'切回着色':'看睫片线框';
    if($('lashBlink').valueAsNumber>0)$('lashHint').textContent='合睑 '+Math.round($('lashBlink').valueAsNumber*100)+'% · 仅预览，点图恢复睁眼。';
    for(const b of buttons)b();
    draw()
 }
 $all('#lashSides button').forEach(b=>b.onclick=()=>{scope=b.dataset.eye;focus='';sync()});
 $all('#lashSections button').forEach(b=>b.onclick=()=>{section=b.dataset.section;focus='';sync()});
 $('lashResetPart').onclick=()=>{
    const names=section==='upper'?['upper','arch','seat','toe','wingX','wingZ','pivot','hook','relief']:section==='lower'?['lower','showLower','start','end']:['tufts'];
    const defaults=catalog().profiles[read().style];
    commit(d=>{for(const k of names)d[k]=copy(defaults[k])},true,true)
 };
 $('lashMirror').onclick=()=>{
    if(!allowed()||scope==='both')return;
    const g=copy(read()),to=scope==='left'?'right':'left';
    g.eyes[to]=copy(cfg());remember();change(g);sync()
 };
 $('lashZoom').onclick=()=>lookEyes();
 $('lashOnly').onchange=()=>{present();update()};
 $('lashIsolate').onchange=()=>{
    if(!guideEnabled){guideEnabled=true;resetGuides()}
    if(['socket','heat'].includes(mode))modeSet('live');
    requestGuides();present();update()
 };
 $('lashWire').onclick=()=>{
    if(!guideEnabled){guideEnabled=true;resetGuides()}
    modeSet(mode==='wire'?'live':'wire');requestGuides();present();update()
 };
 function blink(){
    if(!cfg()||busy||compare)return;
    resetGuides();guideEnabled=true;modeSet('live');requestGuides();sync();trialLabel()
 }
 $('lashBlink').oninput=blink;
 $('lashOpen').onclick=()=>{$('lashBlink').value=0;blink()};
 return {sync,closure:()=>cfg()?$('lashBlink').valueAsNumber:0,receive:data=>{charts=data;sync()},only:()=>!!cfg()&&$('lashOnly').checked};
}
