/* 绘相 · real geometry and source UVs; accelerated shaded pass and CPU fallback. */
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
const normalCache=new WeakMap(),buffers=new WeakMap(),shaders=new WeakMap();
function cachedNormals(v,t){
 let byTopology=normalCache.get(v);if(!byTopology){byTopology=new WeakMap();normalCache.set(v,byTopology)}
 let n=byTopology.get(t);if(!n){n=normals(v,t);byTopology.set(t,n)}
 return n
}
function scratch(canvas,ctx,W,H){
 let b=buffers.get(canvas);
 if(!b||b.W!==W||b.H!==H){
   b={W,H,im:ctx.createImageData(W,H),depth:new Float32Array(W*H),parts:new Map()};buffers.set(canvas,b);
 }
 return b
}
// Reference geometry lives only in the view; world units are millimetres.
// Its eight vertices are fixed in world space: a 1000 mm cube resting at z=0.
const referenceVertices=Object.freeze([[450,-500,0],[1450,-500,0],[1450,500,0],[450,500,0],
 [450,-500,1000],[1450,-500,1000],[1450,500,1000],[450,500,1000]].map(Object.freeze));
const referenceFaces=[[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]];
const referenceColors=['#9ba5ad','#e2e8ec','#b8c4cc','#a0adb8','#aebbc5','#9aa8b3'];
function cubeProjection(center,s,px,py,c,r,p,k){
 const vertices=referenceVertices.map(a=>{
  const x=a[0]-center[0],y=a[1]-center[1],z=a[2]-center[2],d=x*r-y*c;
  return [px+s*(x*c+y*r),py-s*(z*p-d*k),d*p+z*k];
 });
 const faces=referenceFaces.map((indices,i)=>({indices,i,depth:indices.reduce((sum,j)=>sum+vertices[j][2],0)/4}));
 // Orthographic convex cube: visible faces have negative screen-area winding.
 return {vertices,faces:faces.filter(({indices:f})=>{
  const a=vertices[f[0]],b=vertices[f[1]],d=vertices[f[2]];
  return (b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0]) < -1e-6;
 }).sort((a,b)=>a.depth-b.depth)};
}
function backdrop(ctx,W,H,rate,cube,behind=false){
 ctx.save();
 if(behind)ctx.globalCompositeOperation='destination-over';
 function reference(){
  if(!cube)return;
  ctx.lineWidth=1.15*rate;ctx.strokeStyle='#64717d';
  // Draw only visible 3D faces. In CPU destination-over mode paint in reverse order.
  const faces=behind?[...cube.faces].reverse():cube.faces;
  for(const f of faces){
    ctx.beginPath();f.indices.forEach((j,i)=>{const a=cube.vertices[j];if(i===0)ctx.moveTo(a[0],a[1]);else ctx.lineTo(a[0],a[1])});ctx.closePath();
    ctx.fillStyle=referenceColors[f.i];if(behind){ctx.stroke();ctx.fill()}else{ctx.fill();ctx.stroke()}
  }
 }
 if(behind){reference();ctx.fillStyle='#d9d9d9';ctx.fillRect(0,0,W,H)}
 else{ctx.fillStyle='#d9d9d9';ctx.fillRect(0,0,W,H);reference()}
 ctx.restore()
}
/* Shaded pass uses native per-corner UVs and native image slots. The 2-D renderer
   stays available if GL is absent/lost, or the caller needs CPU point picking. */
const vertexShader=`#version 300 es
in vec3 position,normal;
in vec2 uv_in;
uniform vec3 center;
uniform vec4 orbit;
uniform vec2 xy,bias;
uniform float clipDepth;
out vec2 uv;
out vec3 lighting;
void main(){
 float c=orbit.x,r=orbit.y,p=orbit.z,k=orbit.w;
 vec3 q=position-center;
 float d=dot(q.xy,vec2(r,-c)), h=dot(q.xy,vec2(c,r));
 gl_Position=vec4(h*xy.x+bias.x,(q.z*p-d*k)*xy.y+bias.y,-(d*p+q.z*k)/clipDepth,1.);
 float nd=dot(normal.xy,vec2(r,-c)), nz=nd*p+normal.z*k;
 float l=clamp((dot(normal,vec3(.388,-.661,.646))+.55)/1.4,0.,1.);
 lighting=vec3(l*l*(3.-2.*l),pow(max(0.,1.-abs(nz)),3.),normal.z);
 uv=uv_in;
}`;
const fragmentShader=`#version 300 es
precision highp float;
in vec2 uv;in vec3 lighting;out vec4 outColor;
uniform sampler2D col,emitMap,foldMap;
uniform int mode;uniform float iris,fold,emit;
uniform vec3 tint,shade;
vec3 linearize(vec3 x){return mix(x/12.92,pow((x+.055)/1.055,vec3(2.4)),greaterThan(x,vec3(.04045)));}
vec3 encodeSrgb(vec3 x){return mix(12.92*x,1.055*pow(x,vec3(1./2.4))-.055,greaterThan(x,vec3(.0031308)));}
void main(){
 vec2 st=uv;
 if(iris>0.){
   vec2 ab=(st-vec2(.3473,.6712))/.0932;
   float g=clamp(1.-dot(ab,ab),0.,1.);
   st=vec2(iris+.103*ab.x+(iris>.5?-.031:.031)*g,.858+.111*ab.y-.018*g);
 }
 st.y=1.-st.y;
 vec4 s=texture(col,st);
 if(mode==0 && fold>0.){
   vec3 m=texture(foldMap,st).rgb;
   float w=m.r*smoothstep(.07-.12*m.b,.91-.11*m.b,-lighting.z)*(.30+.70*m.g)*fold;
   if(w>0.)s.rgb=encodeSrgb(linearize(s.rgb)*exp2(-w*vec3(.13,.39,.34)));
 }
 if(mode==2){outColor=vec4(s.rgb+emit*texture(emitMap,st).rgb,1.);return;}
 if(mode==6){float a=smoothstep(.025,.970,s.a);outColor=vec4(vec3(1.)-a*vec3(.084,.168,.15),1.);return;}
 vec3 color=mix(shade,tint,.46+.54*lighting.x);
 if(mode==3||mode==4)color*=clamp(dot(s.rgb,vec3(.25,.55,.2))*1.8+.26,.32,1.);
 else if(mode==8)color=tint;
 else if(mode==9)color=s.rgb;
 else color*=s.rgb;
 outColor=vec4(color*mix(vec3(.84,.82,.88),vec3(1.),lighting.x)+vec3(16.,20.,23.)/255.*lighting.y,1.);
}`
class ShadedPass{
 constructor(){
  this.canvas=document.createElement('canvas');
  const g=this.g=this.canvas.getContext('webgl2',{alpha:true,antialias:false,premultipliedAlpha:false,depth:true,stencil:false,preserveDrawingBuffer:false});
  if(!g)throw Error('WebGL2 unavailable');
  const rendererInfo=g.getExtension('WEBGL_debug_renderer_info');
  const renderer=rendererInfo?g.getParameter(rendererInfo.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER);
  // An emulated GPU can submit very quickly yet rasterize more slowly than the
  // typed-array path. Don't pick SwiftShader/llvmpipe based on JS submission time.
  this.software=/swiftshader|llvmpipe|softpipe|lavapipe|software rasterizer|microsoft basic render|\bwarp\b/i.test(renderer);
  const prog=this.prog=g.createProgram();
  for(const [type,source] of [[g.VERTEX_SHADER,vertexShader],[g.FRAGMENT_SHADER,fragmentShader]]){
    const sh=g.createShader(type);g.shaderSource(sh,source);g.compileShader(sh);
    if(!g.getShaderParameter(sh,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(sh));
    g.attachShader(prog,sh);g.deleteShader(sh);
  }
  g.linkProgram(prog);if(!g.getProgramParameter(prog,g.LINK_STATUS))throw Error(g.getProgramInfoLog(prog));
  g.useProgram(prog);this.a={};this.u={};this.parts=new Map();this.textures=new Map();
  for(const key of ['position','normal','uv_in']){this.a[key]=g.getAttribLocation(prog,key);g.enableVertexAttribArray(this.a[key])}
  for(const key of ['center','orbit','xy','bias','clipDepth','col','emitMap','foldMap','mode','iris','emit','fold','tint','shade'])this.u[key]=g.getUniformLocation(prog,key);
  g.uniform1i(this.u.col,0);g.uniform1i(this.u.emitMap,1);g.uniform1i(this.u.foldMap,2);
  this.white={data:new Uint8Array([255,255,255,255]),w:1,h:1};
  g.enable(g.DEPTH_TEST);g.depthFunc(g.LESS);g.cullFace(g.BACK);
 }
 tex(source,slot,active){
   const g=this.g,src=source||this.white;let t=this.textures.get(src);
   g.activeTexture(g.TEXTURE0+slot);
   if(!t){
     t=g.createTexture();this.textures.set(src,t);g.bindTexture(g.TEXTURE_2D,t);
     g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);
     g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.LINEAR);
     g.texImage2D(g.TEXTURE_2D,0,g.RGBA,src.w,src.h,0,g.RGBA,g.UNSIGNED_BYTE,src.data);
     if(g.getError()!==g.NO_ERROR)throw Error('Native texture upload failed');
   }else g.bindTexture(g.TEXTURE_2D,t);
   active.add(src);
 }
 mesh(name,m){
  const g=this.g,t=m.t;let b=this.parts.get(name);
  if(!b){
    b={uv:g.createBuffer(),pn:g.createBuffer()};this.parts.set(name,b);
  }
  const look=m.look;
  if(b.layout!==look.uv || b.tri!==t){
    b.layout=look.uv;b.tri=t;b.v=null;b.data=new Float32Array(t.length*6);
    g.bindBuffer(g.ARRAY_BUFFER,b.uv);g.bufferData(g.ARRAY_BUFFER,look.uv instanceof Float32Array?look.uv:new Float32Array(look.uv),g.STATIC_DRAW);
  }
  if(b.faces!==look.faces){
    b.faces=look.faces;b.ranges=[];
    // Preserve source triangle order (including transparent overlays).
    for(let i=0;i<b.faces.length;){const mat=b.faces[i];let e=i+1;while(e<b.faces.length&&b.faces[e]===mat)e++;
      if(mat)b.ranges.push([i*3,(e-i)*3,mat]);i=e;
    }
  }
  if(b.v!==m.v || b.n!==m.n){
    b.v=m.v;b.n=m.n;
    const n=m.n||cachedNormals(m.v,t),v=m.v,data=b.data;
    let rad=0;
    for(let i=0;i<t.length;i++){
      const j=t[i]*3,h=i*6;data[h]=v[j];data[h+1]=v[j+1];data[h+2]=v[j+2];
      data[h+3]=n[j];data[h+4]=n[j+1];data[h+5]=n[j+2];
      rad=Math.max(rad,Math.abs(v[j]),Math.abs(v[j+1]),Math.abs(v[j+2]));
    }
    b.maxAbs=rad;
    g.bindBuffer(g.ARRAY_BUFFER,b.pn);g.bufferData(g.ARRAY_BUFFER,data,g.DYNAMIC_DRAW);
  }
  return b
 }
 render(ctx,W,H,states,center,s,px,py,c,r,p,k,direct=false){
  const g=this.g,u=this.u,src=this.canvas;
  if(g.isContextLost())throw Error('WebGL context lost');
  if(W!==src.width||H!==src.height){src.width=W;src.height=H;g.viewport(0,0,W,H)}
  g.clearColor(0,0,0,0);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
  g.uniform3fv(u.center,center);g.uniform4f(u.orbit,c,r,p,k);
  g.uniform2f(u.xy,2*s/W,2*s/H);g.uniform2f(u.bias,2*px/W-1,1-2*py/H);
  const parts=states.map(([name,m])=>[this.mesh(name,m),m]),active=new Set();
  const radius=4*(1+Math.max(...center.map(Math.abs),...parts.map(([b])=>b.maxAbs)));g.uniform1f(u.clipDepth,radius);
  for(const [b,m]of parts){
    if(m.double)g.disable(g.CULL_FACE);else g.enable(g.CULL_FACE);
    g.bindBuffer(g.ARRAY_BUFFER,b.pn);g.vertexAttribPointer(this.a.position,3,g.FLOAT,false,24,0);g.vertexAttribPointer(this.a.normal,3,g.FLOAT,false,24,12);
    g.bindBuffer(g.ARRAY_BUFFER,b.uv);g.vertexAttribPointer(this.a.uv_in,2,g.FLOAT,false,0,0);
    for(const [start,count,mat]of b.ranges){
      if(mat.mode===6){g.enable(g.BLEND);g.blendFuncSeparate(g.ZERO,g.SRC_COLOR,g.ZERO,g.ONE)}else g.disable(g.BLEND);
      g.uniform1i(u.mode,mat.mode);g.uniform1f(u.iris,mat.ref_eye?mat.iris_side:0);
      g.uniform1f(u.fold,mat.mask?mat.fold_mix:0);g.uniform1f(u.emit,mat.emit ? .18 : 0);
      g.uniform3fv(u.tint,mat.tint_srgb);g.uniform3fv(u.shade,mat.shade_srgb);
      this.tex(mat.src,0,active);this.tex(mat.emit,1,active);this.tex(mat.mask,2,active);
      g.drawArrays(g.TRIANGLES,start,count);
    }
  }
  for(const [src,t] of this.textures)if(!active.has(src)){g.deleteTexture(t);this.textures.delete(src)}
  if(direct){
    if(!src.isConnected){
      src.setAttribute('aria-hidden','true');src.className='hxShadeLayer';
      Object.assign(src.style,{position:'absolute',inset:'0',width:'100%',height:'100%',pointerEvents:'none'});
      ctx.canvas.after(src);
    }
    src.hidden=false;
  }else {src.hidden=true;ctx.drawImage(src,0,0)}
 }
}

const pigment={Face:[237,210,178],PointedEars:[235,204,177],Lashes:[78,60,57],Brows:[99,73,64],DarkCircle:[222,179,153],Fangs:[241,228,205],Eye_L:[233,231,217],Eye_R:[233,231,217]}
function draw(canvas,meshes,o={}){
 let cw=canvas.clientWidth||canvas.width,ch=canvas.clientHeight||canvas.height
 // During an actual drag or wheel gesture trade temporary supersampling for latency.
 // The stationary pass always restores the original full backing resolution.
 let aa=o.aa||(o.moving ? .82 : Math.max(1.2,Math.min((window.devicePixelRatio||1)*1.35,1.9)))
 let rate=Math.min(aa,1600/Math.max(cw,ch),Math.sqrt(1680000/(cw*ch)))
 const W=Math.max(2,Math.round(cw*rate)),H=Math.max(2,Math.round(ch*rate))
 if(canvas.width!==W||canvas.height!==H){canvas.width=W;canvas.height=H}
 const ctx=canvas.getContext('2d',{alpha:true})
 const {center,extent}=o.frame||frame(meshes.Face.v)
 const s=Math.min(W,H)*(o.zoom||1)/extent, px=W*.5+(o.dx||0)*rate,py=H*.5+(o.dy||0)*rate
 const c=Math.cos((o.yaw||0)*DEG),r=Math.sin((o.yaw||0)*DEG),p=Math.cos((o.pitch||0)*DEG),k=Math.sin((o.pitch||0)*DEG)
 const cube=o.referenceCube?cubeProjection(center,s,px,py,c,r,p,k):null;
 const entries=Object.entries(meshes).filter(([_,m])=>m&&!m.hidden&&m.v&&m.t);
// Standalone draw() originally returned a CPU vertex picker; keep that contract
 // unless the caller (e.g. View) explicitly opts out of picking.
 const needPick=o.pick!==false;
 const useGL=!o.cpuOnly&&!needPick&&!o.wire&&!o.clay&&!(o.point>=0)&&entries.length&&entries.every(([_,m])=>m.look&&!m.color&&!m.value);
 if(useGL){
   let pass=shaders.get(canvas);
   if(pass===undefined){try{pass=new ShadedPass()}catch(e){pass=null}shaders.set(canvas,pass)}
   if(pass&&(!pass.software||o.forceGL)){
     try{
       backdrop(ctx,W,H,rate,cube);pass.render(ctx,W,H,entries,center,s,px,py,c,r,p,k,!!o.layered&&canvas.isConnected);canvas.dataset.renderer='webgl2';canvas.dataset.shading=pass.software?'software-webgl-test':'native-webgl';return ()=>-1
     }catch(e){pass.canvas.remove();shaders.set(canvas,null)}
   }
 }
 const former=shaders.get(canvas);if(former)former.canvas.hidden=true;
 canvas.dataset.renderer='cpu';canvas.dataset.shading=useGL&&former?.software?'software-gpu-fallback':'cpu';
 const b=scratch(canvas,ctx,W,H),im=b.im,pix=im.data,depth=b.depth;pix.fill(0);depth.fill(-Infinity);
 const id=needPick?(b.id??=new Int32Array(W*H)):null;if(id)id.fill(-1);
 let cache={};
 for(const [name,m]of entries){
  let a=m.v,t=m.t,n=m.n||cachedNormals(a,t),pc=o.clay?[201,201,201]:m.rgb||pigment[name]||pigment.Face;
  let part=b.parts.get(name);
  if(!part||part.xyz.length!==a.length){part={xyz:new Float32Array(a.length),rgb:new Float32Array(a.length)};b.parts.set(name,part)}
  const {xyz,rgb}=part;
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
   if(o.clay){rgb[i]=rgb[i+1]=rgb[i+2]=201*shine+rim*200;continue}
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
     if(id)id[code]=name==='Face'?j/3:-1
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
 ctx.putImageData(im,0,0);backdrop(ctx,W,H,rate,cube,true)
 if(Number.isInteger(o.point)&&o.point>=0&&cache.Face){
  const v=cache.Face,i=o.point*3
  ctx.beginPath();ctx.arc(v[i],v[i+1],rate*4,0,Math.PI*2);ctx.fillStyle='#f05835';ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=rate*1.5;ctx.stroke()
 }
 return (x,y)=>{
   if(!id)return -1;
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
  this.canvas=canvas;this.meshes={};this.o={yaw:0,pitch:0,zoom:1,dx:0,dy:0,point:-1,layered:true};this.cb=cb
  const cubeToggle=canvas.parentElement?.querySelector('[data-reference-cube]');
  if(cubeToggle){
   const sync=()=>{this.o.referenceCube=cubeToggle.checked;this.request()};
   cubeToggle.addEventListener('change',sync);sync();
  }
  const blender=!!(window.HXManual||window.HXShared);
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
   this.interactive()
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
   this.o.zoom=clamp(this.o.zoom*Math.exp(-d*.0015),blender ? .16 : .4,blender?12:6);this.interactive()
  },{passive:false})
  if(!blender)canvas.addEventListener('dblclick',()=>this.reset())
  this.observer=new ResizeObserver(()=>this.request());this.observer.observe(canvas)
 }
 reset(){Object.assign(this.o,{yaw:0,pitch:0,dx:0,dy:0,zoom:1,point:-1});this.request()}
 set(meshes,frame){
   const previous=this.meshes,wasEditing=this.lastSet&&performance.now()-this.lastSet<160&&previous.Face;
   this.meshes=meshes;if(frame)this.o.frame=frame;this.lastSet=performance.now();
   if(wasEditing)this.interactive();else this.request()
 }
 interactive(){
   this.o.moving=true;clearTimeout(this.idle);this.request();
   this.idle=setTimeout(()=>{this.o.moving=false;this.request()},140)
 }
 yaw(n){Object.assign(this.o,{yaw:n,pitch:0});this.request()}
 paint(){
   this.ra=0;
   // The separate lash view keeps the face camera but has no face to pick.
   if(!this.meshes.Face&&!(this.o.frame&&this.meshes.Study_Lashes))return;
   this.o.pick=!!(this.meshes.Face&&this.onpick);
   this.pick=draw(this.canvas,this.meshes,this.o);
   this.cb(this.o)
 }
 request(){
   // A hidden observer tab can lose RAF indefinitely. Draw before acknowledging
   // the new stamp, even when the host application has focus.
   if(document.hidden&&window.HXShared){
     if(this.ra)cancelAnimationFrame(this.ra);
     this.paint();return;
   }
   if(!this.ra)this.ra=requestAnimationFrame(()=>this.paint())
 }
}
window.HXView={View,draw,frame,normals,heat,cubeProjection,referenceVertices}
})()
