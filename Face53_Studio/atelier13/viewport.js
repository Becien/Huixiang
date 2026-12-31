/* 绘相 · CPU Z-buffer, real indexed geometry. No network assets or GPU are required. */
(()=>{
'use strict'
const clamp=(n,a,b)=>Math.max(a,Math.min(n,b)), DEG=Math.PI/180
const hue=[[136,157,173],[64,153,162],[74,197,171],[198,209,107],[236,165,79],[213,81,52]]
function heat(v){
 const a=clamp(v,0,1)*(hue.length-1),j=Math.min(hue.length-2,Math.floor(a)),u=a-j
 return hue[j].map((c,i)=>c*(1-u)+hue[j+1][i]*u)
}
function frame(v){
 let lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity]
 for(let i=0;i<v.length;i++) {let j=i%3;lo[j]=Math.min(lo[j],v[i]);hi[j]=Math.max(hi[j],v[i])}
 return {center:lo.map((x,i)=>.5*(x+hi[i])),extent:Math.max(hi[2]-lo[2],hi[0]-lo[0])*1.18}
}
function normals(a,t){
 const n=new Float32Array(a.length)
 for(let f=0;f<t.length;f+=3){
  const i=t[f]*3,j=t[f+1]*3,k=t[f+2]*3
  let x=a[j]-a[i],y=a[j+1]-a[i+1],z=a[j+2]-a[i+2],u=a[k]-a[i],v=a[k+1]-a[i+1],w=a[k+2]-a[i+2]
  let X=y*w-z*v,Y=z*u-x*w,Z=x*v-y*u
  const g=1/Math.sqrt(Math.max(1e-15,Math.hypot(X,Y,Z)))
  X*=g;Y*=g;Z*=g
  for (let m=f;m<f+3;m++){const b=3*t[m];n[b]+=X;n[b+1]+=Y;n[b+2]+=Z}
 }
 for(let i=0;i<n.length;i+=3){let s=1/Math.max(1e-12,Math.hypot(n[i],n[i+1],n[i+2]));n[i]*=s;n[i+1]*=s;n[i+2]*=s}
 return n
}
const pigment={Face:[237,210,178],PointedEars:[235,204,177],Lashes:[78,60,57],Brows:[99,73,64],DarkCircle:[222,179,153],Fangs:[241,228,205],Eye_L:[233,231,217],Eye_R:[233,231,217]}
function draw(canvas,meshes,o={}){
 let cw=canvas.clientWidth||canvas.width,ch=canvas.clientHeight||canvas.height
 let aa=o.aa||Math.max(1.2,Math.min((window.devicePixelRatio||1)*1.35,1.9))
 let rate=Math.min(aa,1600/Math.max(cw,ch),Math.sqrt(1680000/(cw*ch)))
 const W=Math.max(2,Math.round(cw*rate)),H=Math.max(2,Math.round(ch*rate))
 if(canvas.width!==W||canvas.height!==H){canvas.width=W;canvas.height=H}
 const ctx=canvas.getContext('2d',{alpha:true})
 const im=ctx.createImageData(W,H),pix=im.data,depth=new Float32Array(W*H).fill(-Infinity)
 const id=new Int32Array(W*H).fill(-1)
 const {center,extent}=o.frame||frame(meshes.Face.v)
 const s=Math.min(W,H)*(o.zoom||1)/extent, px=W*.5+(o.dx||0)*rate,py=H*.5+(o.dy||0)*rate
 const c=Math.cos((o.yaw||0)*DEG),r=Math.sin((o.yaw||0)*DEG),p=Math.cos((o.pitch||0)*DEG),k=Math.sin((o.pitch||0)*DEG)
 let cache={}
 for(const [name,m]of Object.entries(meshes)){
  if(!m||m.hidden||!m.v||!m.t)continue
  let a=m.v,t=m.t,n=m.n||normals(a,t),pc=m.rgb||pigment[name]||pigment.Face,xyz=new Float32Array(a.length),rgb=new Float32Array(a.length)
  const look=m.look||null
  for(let i=0;i<a.length;i+=3){
   let x=a[i]-center[0],y=a[i+1]-center[1],z=a[i+2]-center[2],u=x*c+y*r,d=x*r-y*c
   xyz[i]=px+s*u;xyz[i+1]=py-s*(z*p-d*k);xyz[i+2]=d*p+z*k
   let nx=n[i]*c+n[i+1]*r,nd=n[i]*r-n[i+1]*c,ny=n[i+2]*p-nd*k,nz=nd*p+n[i+2]*k
   if(m.color){rgb[i]=m.color[i];rgb[i+1]=m.color[i+1];rgb[i+2]=m.color[i+2];continue}
   if(look){
    let ll=clamp((.388*n[i]-.661*n[i+1]+.646*n[i+2]+.55)/1.4,0,1)
    rgb[i]=ll*ll*(3-2*ll);rgb[i+1]=(1-Math.abs(nz))**3;rgb[i+2]=n[i+2]
    continue
   }
   let light=clamp(-.42*nx+.58*ny+.69*nz,-1.,1.)
   let hot=m.value?heat(m.value[i/3]):pc
   let shine=m.value?.84+.17*light:.77+.225*light+.09*Math.pow(Math.max(0,nz*.91+ny*.35-nx*.13),8)
   let rim=.10*Math.pow(1-Math.max(0,nz),3)*Math.max(0,nx+.32)
   rgb[i]=hot[0]*shine+rim*193
   rgb[i+1]=hot[1]*shine+rim*200+(1-shine)*6
   rgb[i+2]=hot[2]*shine+rim*215+(1-shine)*17
  }
  cache[name]=xyz
  for(let j=0;j<t.length;j+=3){
   const a=3*t[j],b=3*t[j+1],d=3*t[j+2]
   const ax=xyz[a],ay=xyz[a+1],ux=xyz[b]-ax,uy=xyz[b+1]-ay,vx=xyz[d]-ax,vy=xyz[d+1]-ay
   const det=ux*vy-uy*vx
   if(Math.abs(det)<1e-6||(!m.double&&det>=0))continue
   const material=look?look.faces[j/3]:null
   if(look&&!material)continue
   const L=Math.max(0,Math.ceil(ax+Math.min(0,ux,vx)-.5)),R=Math.min(W-1,Math.floor(ax+Math.max(0,ux,vx)-.5))
   const U=Math.max(0,Math.ceil(ay+Math.min(0,uy,vy)-.5)),B=Math.min(H-1,Math.floor(ay+Math.max(0,uy,vy)-.5))
   if(L>R||U>B)continue
   let inv=1/det,dx1=vy*inv,dx2=-uy*inv,dy1=-vx*inv,dy2=ux*inv
   let e0=0,e1=0,e2=0
   if(o.wire){e0=rate*.64*Math.hypot(vx-ux,vy-uy)*Math.abs(inv);e1=rate*.64*Math.hypot(vx,vy)*Math.abs(inv);e2=rate*.64*Math.hypot(ux,uy)*Math.abs(inv)}
   for(let y=U;y<=B;y++){
    let u=dx1*(L+.5-ax)+dy1*(y+.5-ay),v=dx2*(L+.5-ax)+dy2*(y+.5-ay)
    for(let x=L;x<=R;x++,u+=dx1,v+=dx2){
     const w=1-u-v
     if(u<-.000005||v<-.000005||w<-.000005)continue
     let code=y*W+x,Z=xyz[a+2]*w+xyz[b+2]*u+xyz[d+2]*v
     if(Z<=depth[code])continue
     depth[code]=Z
     id[code]=name==='Face'?j/3:-1
     let i=code*4,opacity=o.wire&&(w<e0||u<e1||v<e2)?.61:1
     if(material){
      const uv=look.uv,h=j*2
      const tx=uv[h]*w+uv[h+2]*u+uv[h+4]*v,ty=uv[h+1]*w+uv[h+3]*u+uv[h+5]*v
      const light=rgb[a]*w+rgb[b]*u+rgb[d]*v,edge=rgb[a+1]*w+rgb[b+1]*u+rgb[d+1]*v
      look.paint(material,pix,i,tx,ty,light,edge,rgb[a+2]*w+rgb[b+2]*u+rgb[d+2]*v)
      continue
     }
     pix[i]=(rgb[a]*w+rgb[b]*u+rgb[d]*v)*opacity
     pix[i+1]=(rgb[a+1]*w+rgb[b+1]*u+rgb[d+1]*v)*opacity
     pix[i+2]=(rgb[a+2]*w+rgb[b+2]*u+rgb[d+2]*v)*opacity
     pix[i+3]=255
    }
   }
  }
 }
 // Screen-space depth cue limited to the immediate neighbourhood.
 if(o.ao!==false){
  const h=Math.max(2,Math.round(rate*2.6))
  for(let y=h;y<H-h;y++)for(let x=h;x<W-h;x++){
   const j=y*W+x,base=depth[j]
   if(!isFinite(base))continue
   let shadow=0.
   for(let a=0;a<4;a++){
    const z=depth[j+(a===0?h:a===1?-h:a===2?h*W:-h*W)]-base
    if(z>.35&&z<9)shadow+=Math.min(.041,z*.015)
   }
   let idx=j*4;pix[idx]*=1-shadow;pix[idx+1]*=1-shadow;pix[idx+2]*=1-shadow
  }
 }
 ctx.putImageData(im,0,0)
 if(Number.isInteger(o.point)&&o.point>=0&&cache.Face){
  const v=cache.Face,i=o.point*3
  ctx.beginPath();ctx.arc(v[i],v[i+1],rate*4,0,Math.PI*2);ctx.fillStyle='#f05835';ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=rate*1.5;ctx.stroke()
 }
 return (x,y)=>{
   x*=rate;y*=rate;const j=id[Math.floor(y)*W+Math.floor(x)]
   if(!(j>=0))return -1
   const tri=meshes.Face.t,points=cache.Face
   let ii=-1,d=Infinity
   for(let i=0;i<3;i++){let v=tri[3*j+i],len=(x-points[v*3])**2+(y-points[v*3+1])**2;if(len<d){d=len;ii=v}}
   return ii
 }
}
class View{
 constructor(canvas,cb=()=>{}){
  this.canvas=canvas;this.meshes={};this.o={yaw:0,pitch:0,zoom:1,dx:0,dy:0,point:-1};this.cb=cb
  const blender=!!window.HXManual;
  let drag=null,click=null
  if(blender){canvas.tabIndex=0;canvas.setAttribute('aria-keyshortcuts','Home')}
  canvas.addEventListener('pointerdown',e=>{
   if(blender&&e.pointerType!=='touch'&&e.button!==1){
    if(e.button===0)click={x:e.clientX,y:e.clientY};return;
   }
   canvas.setPointerCapture(e.pointerId);
   if(blender)canvas.focus({preventScroll:true});
   drag={pointer:e.pointerId,x:e.clientX,y:e.clientY,o:{...this.o},kind:blender?(e.ctrlKey?'zoom':e.shiftKey?'pan':'orbit'):(e.shiftKey||e.button!==0?'pan':'orbit')};
   e.preventDefault()
  })
  canvas.addEventListener('pointermove',e=>{
   if(!drag||drag.pointer!==e.pointerId)return
   const dx=e.clientX-drag.x,dy=e.clientY-drag.y
   if(drag.kind==='pan'){this.o.dx=drag.o.dx+dx;this.o.dy=drag.o.dy+dy}
   else if(drag.kind==='zoom'){this.o.zoom=clamp(drag.o.zoom*Math.exp(-dy*.009),.16,12)}
   else {this.o.yaw=((drag.o.yaw-dx*.46+540)%360)-180;this.o.pitch=clamp(drag.o.pitch+dy*.4,-89,89)}
   this.request()
  })
  canvas.addEventListener('pointerup',e=>{
   const start=blender?click:drag;
   if(start&&Math.hypot(e.clientX-start.x,e.clientY-start.y)<4&&this.pick&&this.onpick){
    let i=this.pick(e.offsetX,e.offsetY);this.o.point=i;this.onpick(i);this.request()
   }
   drag=null;click=null
  })
  canvas.addEventListener('pointercancel',()=>{drag=null;click=null})
  canvas.addEventListener('lostpointercapture',()=>{drag=null;click=null})
  canvas.addEventListener('contextmenu',e=>e.preventDefault())
  if(blender){
   canvas.addEventListener('auxclick',e=>{if(e.button===1)e.preventDefault()})
   canvas.addEventListener('keydown',e=>{if(e.key==='Home'){e.preventDefault();this.onreset?this.onreset():this.reset()}})
  }
  canvas.addEventListener('wheel',e=>{
   e.preventDefault();
   const d=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?canvas.clientHeight:1);
   this.o.zoom=clamp(this.o.zoom*Math.exp(-d*.0015),blender ? .16 : .4,blender?12:6);this.request()
  },{passive:false})
  if(!blender)canvas.addEventListener('dblclick',()=>this.reset())
  this.observer=new ResizeObserver(()=>this.request());this.observer.observe(canvas)
 }
 reset(){Object.assign(this.o,{yaw:0,pitch:0,dx:0,dy:0,zoom:1,point:-1});this.request()}
 set(meshes,frame){this.meshes=meshes;if(frame)this.o.frame=frame;this.request()}
 yaw(n){Object.assign(this.o,{yaw:n,pitch:0});this.request()}
 request(){
   if(this.ra)return
   this.ra=requestAnimationFrame(()=>{this.ra=0;if(this.meshes.Face){this.pick=draw(this.canvas,this.meshes,this.o);this.cb(this.o)}})
 }
}
window.HXView={View,draw,frame,normals,heat}
})()
