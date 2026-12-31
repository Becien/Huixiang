/* Local interactive preview. Original UV seam corners and source images from the current native preset.
   The viewport transports accessories only as a preview. Commits replace them with validated Blender coordinates. */
(()=>{
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x))
let shared,cache=new Map()
function getAtlas(){
 return shared??=fetch('/viewport_uv.json?token='+window.HXT).then(r=>r.json())
}
async function texture(url){
 const img=new Image()
 img.src=url;await img.decode()
 const canvas=document.createElement('canvas');canvas.width=img.width;canvas.height=img.height
 const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(img,0,0)
 const data=ctx.getImageData(0,0,img.width,img.height).data
 return {data,w:img.width,h:img.height}
}
const sample=new Float32Array(4),lightmap=new Float32Array(4)
function lookup(t,u,v,rgba){
 const W=t.w,H=t.h,x=clamp(u*W-.5,0,W-1),y=clamp((1-v)*H-.5,0,H-1)
 const xx=x|0,yy=y|0,f=x-xx,g=y-yy,i=4*(xx+W*yy)
 const A=t.data,b=i+(xx<W-1?4:0),d=i+(yy<H-1?W*4:0),e=d+b-i
 const a0=(1-f)*(1-g),a1=f*(1-g),a2=(1-f)*g,a3=f*g
 for(let s=0;s<4;s++)rgba[s]=A[i+s]*a0+A[b+s]*a1+A[d+s]*a2+A[e+s]*a3
}
function paint(m,p,i,x,y,l,rim){
 const s=sample
 if(m.ref_eye){
   const a=(x-.3473)/.0932,b=(y-.6712)/.0932,g=clamp(1-a*a-b*b,0,1)
   x=m.iris_side+.103*a+(m.iris_side>.5?-.031:.031)*g
   y=.858+.111*b-.018*g
 }
 if(m.src)lookup(m.src,x,y,s)
 else s.fill(255)
 const mode=m.mode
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
 for(const [path,src]of Object.entries(data.textures)){
  if(!cache.has(path))cache.set(path,texture(src))
  maps[path]=await cache.get(path)
 }
 while(cache.size>9)cache.delete(cache.keys().next().value)
 let mats=data.materials
 for(const v of Object.values(mats)){v.src=maps[v.texture];v.emit=maps[v.emission]}
 let views={}
 let parts=['Face','PointedEars','Eye_L','Eye_R','Brows','Lashes','Fangs','DarkCircle'].filter(k=>state.mesh[k]&&data.visible.includes(k))
 for(const name of parts){
  const geo=state.mesh[name],layout=atlas[name]
  if(layout.indices.length!==geo.t.length||layout.indices.some((x,j)=>x!==geo.t[j]))throw Error('视图 UV 与实际部件三角形不一致 '+name)
  views[name]={faces:layout.material.map(k=>mats[k]),uv:layout.uv,paint}
 }
 const anchors=bind(state.baseline,atlas,parts,state.skin)
 return (input,current)=>{
   const obj={},p=state.baseline.Face.v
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
window.HXOrbit={setup}
})()
