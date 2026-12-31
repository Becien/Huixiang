// npm packages / browser not required; exercise the real metric projection in mm.
'use strict';
const {readFileSync}=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const w={};vm.runInNewContext(readFileSync(path.join(__dirname,'../Face53_Studio/atelier13/viewport.js'),'utf8'),{window:w});
const grid=w.HXView.gridSpec,close=(a,b)=>assert.ok(Math.abs(a-b)<1e-8);
const cen=[-116,27,873];
for(const zoom of [.25,1,2.5,4])for(const yaw of [0,28,90,-90])for(const pitch of [0,20]){
 const q=yaw*Math.PI/180,t=pitch*Math.PI/180,c=Math.cos(q),r=Math.sin(q),p=Math.cos(t),k=Math.sin(t);
 const px=425,py=337,s=.59*zoom,sp=grid(cen,s,px,py,c,r,p,k);
 function project(a){
  const [x,y,z]=a.map((v,i)=>v-cen[i]);
  return [px+s*(c*x+r*y),py-s*(p*z-k*(r*x-c*y))];
 }
 const z=project([0,0,0]),h=project([100*c,100*r,0]),v=project([-1000*r*k,1000*c*k,1000*p]);
 close(sp.ox,z[0]);close(sp.oy,z[1]);close(h[0]-z[0],sp.step);close(h[1]-z[1],0);
 close(v[0]-z[0],0);close(z[1]-v[1],10*sp.step);
 const pan=grid(cen,s,px+48,py-27,c,r,p,k);
 close(pan.ox-sp.ox,48);close(pan.oy-sp.oy,-27);close(sp.step,pan.step);
}
console.log('PASS metric origin, 100/1000mm grid, pan, zoom, pitch and orbit (32 combinations)');
