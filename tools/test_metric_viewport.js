// Standalone node verification of the real projected, world-fixed reference cube.
'use strict';
const {readFileSync}=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const w={};vm.runInNewContext(readFileSync(path.join(__dirname,'../Face53_Studio/atelier13/viewport.js'),'utf8'),{window:w});
const {cubeProjection,referenceVertices}=w.HXView,close=(a,b)=>assert.ok(Math.abs(a-b)<1e-8);
assert.equal(referenceVertices.length,8);
for(const i of [0,1,2])close(Math.max(...referenceVertices.map(v=>v[i]))-Math.min(...referenceVertices.map(v=>v[i])),1000);
close(Math.min(...referenceVertices.map(v=>v[2])),0);
const cen=[-116,27,873];
for(const zoom of [.25,1,2.5,4])for(const yaw of [0,28,90,-90])for(const pitch of [0,20]){
 const q=yaw*Math.PI/180,t=pitch*Math.PI/180,c=Math.cos(q),r=Math.sin(q),p=Math.cos(t),k=Math.sin(t);
 const px=425,py=337,s=.59*zoom,sp=cubeProjection(cen,s,px,py,c,r,p,k);
 for(let i=0;i<referenceVertices.length;i++){
  const [x,y,z]=referenceVertices[i].map((v,i)=>v-cen[i]);
  close(sp.vertices[i][0],px+s*(c*x+r*y));
  close(sp.vertices[i][1],py-s*(p*z-k*(r*x-c*y)));
 }
 assert.ok(sp.faces.length>=1&&sp.faces.length<=3);
 if(yaw===0&&pitch===0){close(sp.vertices[1][0]-sp.vertices[0][0],1000*s);close(sp.vertices[0][1]-sp.vertices[4][1],1000*s)}
 const pan=cubeProjection(cen,s,px+48,py-27,c,r,p,k);
 for(let i=0;i<referenceVertices.length;i++){close(pan.vertices[i][0]-sp.vertices[i][0],48);close(pan.vertices[i][1]-sp.vertices[i][1],-27)}
}
console.log('PASS world-fixed 1000mm cube, orthographic projection, pan, zoom, pitch and orbit (32 combinations)');
