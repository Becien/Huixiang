/* Local interactive preview. Original UV seam corners and source images from the current native preset.
   The viewport transports accessories only as a preview. Commits replace them with validated Blender coordinates. */
(()=>{
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x))
let shared,cache=new Map()
const STATIC = new Set(['Art/Paint/BodyTone.png','Art/Paint/RibMask.png','Art/Paint/HeadTone.png','Art/Paint/Auricle.png','Art/Neutral/FaceBare.png','Art/ReferenceLocal/RefOption.png'])
const bindingCache=new WeakMap()
function knownTextures(){return [...cache.keys()].filter(k=>STATIC.has(k))}
function from64(s,ctor){
 const b=atob(s),buf=new ArrayBuffer(b.length),out=new Uint8Array(buf);
 for(let i=0;i<b.length;i++)out[i]=b.charCodeAt(i)
 return new ctor(buf)
}
function decodeAtlas(atlas){
 const body=atlas.Body;
 if(body?.encoding==='le-u16-f32/base64'){
   body.indices=from64(body.indices,Uint16Array);body.uv=from64(body.uv,Float32Array);
   body.encoding='decoded';
 }
 return atlas
}
function getAtlas(){
 return shared??=fetch('/viewport_uv.json?token='+window.HXT).then(r=>r.json()).then(decodeAtlas)
}
async function texture(url){
 const img=new Image()
 img.src=url;await img.decode()
 const canvas=document.createElement('canvas');canvas.width=img.width;canvas.height=img.height
 const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(img,0,0)
 const data=ctx.getImageData(0,0,img.width,img.height).data
 return {data,w:img.width,h:img.height}
}
const sample=new Float32Array(4),lightmap=new Float32Array(4),mask=new Float32Array(4)
const srgbToLinear=x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4
const linearToSrgb=x=>x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055
const smoothstep=(a,b,v)=>{const t=clamp((v-a)/(b-a),0,1);return t*t*(3-2*t)}
function bodyPigment(m,x,y,nz,s){
 if(!m.mask||!m.fold_mix||!Number.isFinite(nz))return;
 lookup(m.mask,x,y,mask)
 if(!mask[0])return
 const r=mask[0]/255,g=mask[1]/255,b=mask[2]/255
 const w=r*smoothstep(.07-.12*b,.91-.11*b,-nz)*(.30+.70*g)*m.fold_mix
 if(w<=0)return
 for(let j=0;j<3;j++)s[j]=255*linearToSrgb(srgbToLinear(s[j]/255)*2**(-w*(j===0?.13:j===1?.39:.34)))
}
function lookup(t,u,v,rgba){
 const W=t.w,H=t.h,x=clamp(u*W-.5,0,W-1),y=clamp((1-v)*H-.5,0,H-1)
 const xx=x|0,yy=y|0,f=x-xx,g=y-yy,i=4*(xx+W*yy)
 const A=t.data,b=i+(xx<W-1?4:0),d=i+(yy<H-1?W*4:0),e=d+b-i
 const a0=(1-f)*(1-g),a1=f*(1-g),a2=(1-f)*g,a3=f*g
 for(let s=0;s<4;s++)rgba[s]=A[i+s]*a0+A[b+s]*a1+A[d+s]*a2+A[e+s]*a3
}
function paint(m,p,i,x,y,l,rim,nz){
 const s=sample
 if(m.ref_eye){
   const a=(x-.3473)/.0932,b=(y-.6712)/.0932,g=clamp(1-a*a-b*b,0,1)
   x=m.iris_side+.103*a+(m.iris_side>.5?-.031:.031)*g
   y=.858+.111*b-.018*g
 }
 if(m.src)lookup(m.src,x,y,s)
 else s.fill(255)
 const mode=m.mode
 if(mode===0)bodyPigment(m,x,y,nz,s)
 if(mode===2){
   if(m.emit)lookup(m.emit,x,y,lightmap)
   for(let j=0;j<3;j++)p[i+j]=s[j]+(m.emit?.18*lightmap[j]:0)
   p[i+3]=255;return
 }
 if(mode===6){
   const f=clamp((s[3]/255-.025)/.945,0,1),v=f*f*(3-2*f)
   p[i]*=1-.084*v;p[i+1]*=1-.168*v;p[i+2]*=1-.15*v;return
 }
 const f=.46+.54*l,ink=mode===3||mode===4,level=ink?clamp((s[0]*.25+s[1]*.55+s[2]*.2)/255*1.8+.26,.32,1)*255:0
 for(let j=0;j<3;j++){
  const tint=m.shade_srgb[j]+f*(m.tint_srgb[j]-m.shade_srgb[j])
  const c=ink?level*tint:mode===8?255*m.tint_srgb[j]:mode===9?s[j]:s[j]*tint
  const w=(j===0?.84:j===1?.82:.88)
  p[i+j]=c*(w+(1-w)*l)+(j===0?16:j===1?20:23)*rim
 }
 p[i+3]=255
}
function bind(base,atlas,parts,skin){
 const p=base.Face.v
 const vtx=[...new Set(skin)]
 const binds={}
 for(const name of parts){
  if(name==='Face')continue
  const mesh=base[name],v=mesh.v,near=[]
  let ids=name==='PointedEars'?atlas.anchors:name.startsWith('Eye_')?atlas.rings[name==='Eye_L'?1:0]:vtx
  for(let i=0;i<v.length;i+=3){
   let best=[]
   for(let j of ids){
    let k=3*j
    const d=(p[k]-v[i])**2+(p[k+1]-v[i+1])**2+(p[k+2]-v[i+2])**2
    if(best.length===5&&d>=best[4][0])continue
    best.push([d,k]);best.sort((a,b)=>a[0]-b[0])
    if(best.length>5)best.pop()
   }
   let sum=0
   for(const u of best){u[0]=1/(.012+u[0]);sum+=u[0]}
   near.push(best.map(([u,k])=>[u/sum,k]))
  }
  binds[name]=near
 }
 return binds
}
async function setup(state,data){
 const atlas=await getAtlas()
 const maps={}
 let mats=data.materials
 const paths=new Set(Object.values(mats).flatMap(v=>[v.texture,v.emission,v.rib_mask]).filter(Boolean))
 for(const path of paths){
   const src=data.textures[path]
   if(!cache.has(path)){
     if(!src)throw Error('缺少原生材质缓存 '+path)
     cache.set(path,texture(src).catch(e=>{cache.delete(path);throw e}))
   }
   maps[path]=await cache.get(path)
 }
 const dynamic=[...cache.keys()].filter(k=>!STATIC.has(k)&&!paths.has(k))
 while(cache.size>18&&dynamic.length)cache.delete(dynamic.shift())
 for(const v of Object.values(mats)){v.src=maps[v.texture];v.emit=maps[v.emission];v.mask=maps[v.rib_mask]}
 let views={}
 let parts=['Face','PointedEars','Eye_L','Eye_R','Brows','Lashes','Fangs','DarkCircle'].filter(k=>state.mesh[k]&&data.visible.includes(k))
 for(const name of parts){
  const geo=state.mesh[name]
  let layout=atlas[name]
  if(name==='Face'&&geo.skipRows){
    const [start,end]=geo.skipRows
    const cut=(values,stride)=>values.slice(0,start*stride).concat(values.slice(end*stride))
    layout={indices:cut(layout.indices,3),material:cut(layout.material,1),uv:cut(layout.uv,6)}
  }
  if(layout.indices.length!==geo.t.length||layout.indices.some((x,j)=>x!==geo.t[j]))throw Error('视图 UV 与实际部件三角形不一致 '+name)
  views[name]={faces:layout.material.map(k=>mats[k]),uv:layout.uv,paint}
 }
 let anchors=null;
 const body=atlas.Body,bodyMaterial=mats.AK_BodySkin;
 let bodyLook=null,validatedBody=null;
 if(body&&bodyMaterial)bodyLook={faces:new Array(body.indices.length/3).fill(bodyMaterial),uv:body.uv,paint};
 function attachments(){
   const key=parts.join(',');
   let entries=bindingCache.get(state);
   if(!entries){entries=new Map();bindingCache.set(state,entries)}
   if(!entries.has(key))entries.set(key,bind(state.baseline,atlas,parts,state.skin))
   return entries.get(key)
 }
 return (input,current)=>{
   const obj={},p=state.baseline.Face.v
   if(input.Body&&data.visible.includes('Body')){
     const geo=input.Body;
     if(!bodyLook)throw Error('缺少原生身体 UV');
     if(validatedBody!==geo.t){
       if(body.indices.length!==geo.t.length||body.indices.some((x,j)=>x!==geo.t[j])||body.uv.length!==geo.t.length*2)
         throw Error('原生身体 UV 与当前三角形不一致');
       validatedBody=geo.t;
     }
     obj.Body={v:geo.v,t:geo.t,n:geo.n,look:bodyLook,double:false};
   }
   if(current&&!anchors)anchors=attachments();
   for(const name of parts){
    const geo=input[name]
    let v=geo.v
    if(current){
     v=state.baseline[name].v
     if(name==='Face')v=current
     else {
      const next=new Float64Array(v),rel=anchors[name]
      for(let i=0;i<rel.length;i++)for(const [factor,j] of rel[i]){
        next[i*3]+=factor*(current[j]-p[j])
        next[i*3+1]+=factor*(current[j+1]-p[j+1])
        next[i*3+2]+=factor*(current[j+2]-p[j+2])
      }
      v=next
     }
    }
    obj[name]={v,t:geo.t,look:views[name],double:name!=='Face'}
   }
   return obj
 }
}
window.HXOrbit={setup,knownTextures}
})()
