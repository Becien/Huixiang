// Isolated Chromium integration. Pass the manual server URL over stdin only.
'use strict';
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
async function main(){
 const url=fs.readFileSync(0,'utf8').trim(),out=process.argv[2];
 const browser=await chromium.launch({headless:true,executablePath:process.env.HX_TEST_CHROME||undefined,
   args:['--enable-unsafe-swiftshader','--use-angle=swiftshader','--disable-dev-shm-usage']});
 const p=await browser.newPage({viewport:{width:1440,height:944},deviceScaleFactor:1});
 const errors=[];
 p.on('pageerror',e=>{errors.push(e.message);console.error('JS '+e.message.slice(0,180))});
 p.setDefaultTimeout(95000);
 const wait=async fn=>p.waitForFunction(fn,null,{timeout:135000});
 const click=async k=>p.locator(k).click({timeout:11000});
 const shot=async n=>p.screenshot({path:path.join(out,n+'.png'),animations:'disabled'});
 const drag=async(selector,dx,dy)=>{
   const e=p.locator(selector);await e.scrollIntoViewIfNeeded();
   const b=await e.boundingBox();assert(b);
   await p.mouse.move(b.x+b.width/2,b.y+b.height/2);
   await p.mouse.down();await p.mouse.move(b.x+b.width/2+dx,b.y+b.height/2+dy,{steps:5});await p.mouse.up();
 };
 try{
   if(process.env.HX_LASH_LIVE==='1'){await liveCheck(p,JSON.parse(url),out);assert.equal(errors.length,0);return}
   await p.goto(url,{waitUntil:'domcontentloaded'});
   await wait(()=>typeof view!=='undefined'&&!!view.meshes.Body?.look&&!busy&&!!orbit);
   await click('#faceMode');await click('#toRim');await click('#rimPane [data-group=ink]');
   if(process.env.HX_LASH_GALLERY==='1'){
      await study(p,out,assert);assert.equal(errors.length,0);return
   }
   await click('[data-lash="flight"]');
   await wait(()=>document.querySelector('[data-control="wing"]')&&view.meshes.Study_Lashes);
   await click('#lashZoom');
   await p.waitForTimeout(430);await shot('editor');
   const get=()=>p.evaluate(()=>rimWidget.current());
   const colourBefore=await p.evaluate(()=>view.canvas.toDataURL());
   await click('#lashIsolate');
   await click('#lashWire');
   await wait(()=>mode==='wire'&&Object.keys(view.meshes).join()==='Study_Lashes');
   await p.waitForTimeout(310);await shot('wire');
   const inkOnly=await p.evaluate(()=>view.canvas.toDataURL());
   assert(inkOnly!==colourBefore&&inkOnly.length<colourBefore.length*.85,'isolated view did not redraw');
   await p.locator('#face').screenshot({path:path.join(out,'mesh.png')});
   await click('#lashWire');
   await click('#lashIsolate');
   await wait(()=>mode==='live'&&!!view.meshes.Face);
   for(const a of [35,60,90,0]){
      await click('[data-angle="'+a+'"]');await p.waitForTimeout(260);
      const b=await p.locator('#face').boundingBox();
      await p.screenshot({path:path.join(out,'angle'+a+'.png'),clip:{x:b.x,y:b.y+.25*b.height,width:b.width,height:b.height*.50}})
   }
   const before=await get();
   const blink=async val=>{
     await p.locator('#lashBlink').fill(String(val));
     await p.waitForFunction(v=>!guideQueue&&document.getElementById('lashBlink').valueAsNumber===v&&
       !!view.meshes.Study_Lids===!!v,val);
     await p.waitForTimeout(150)
   };
   await blink(.5);await shot('half');await blink(1);await shot('closed');
   await blink(0);assert.deepEqual(await get(),before);
   await click('#lashSides [data-eye=right]');
   for(const [field,pixels] of [['arch',-4],['seat',3]]){
      const original=await get();
      await wait(()=>!guideQueue&&!busy);
      await drag('[data-control="'+field+'"]',0,pixels);
      const edited=await get();
      assert.deepEqual(edited.eyes.left,original.eyes.left);
      assert.notEqual(edited.eyes.right[field],original.eyes.right[field]);
      await click('#undo');
      assert.deepEqual((await get()).eyes,original.eyes);
   }
   await wait(()=>!guideQueue&&!busy);
   await drag('[data-control="wing"]',-12,-8);
   const after=await get();assert.deepEqual(before.eyes.left,after.eyes.left);
   assert.notEqual(before.eyes.right.wingX,after.eyes.right.wingX);
   await click('#undo');assert.deepEqual((await get()).eyes.right,before.eyes.right);
   await click('#redo');assert.deepEqual((await get()).eyes.right,after.eyes.right);
   await click('#lashSections [data-section=lower]');
   await wait(()=>!guideQueue&&!busy);
   await drag('[data-control=start]',12,0);
   assert.notEqual((await get()).eyes.right.start,after.eyes.right.start);
   await click('#lashSections [data-section=tufts]');
   await click('[data-add-tuft=upper]');
   let cur=await get();assert.equal(cur.eyes.right.tufts.length,after.eyes.right.tufts.length+1);
   await wait(()=>!!document.querySelector('[data-control$=".tip"]'));
   await drag('[data-control$=".tip"]',5,-5);
   assert.notEqual((await get()).eyes.right.tufts.at(-1).dx,cur.eyes.right.tufts.at(-1).dx);
   await click('[data-section-shape=diamond]');assert.equal((await get()).eyes.right.tufts.at(-1).section,'diamond');
   await shot('tufts');
   await click('#lashRemove');
   assert.equal((await get()).eyes.right.tufts.length,after.eyes.right.tufts.length);
   await click('#lashMirror');
   cur=await get();assert.deepEqual(cur.eyes.left,cur.eyes.right);
   await click('#lashOnly');
   await wait(()=>!!view.meshes.Study_Lashes&&!view.meshes.Study_Eyes);
   await shot('original-eyes');
   await click('#lashOnly');
   await wait(()=>!busy&&!delta()&&!autoPromise&&state?.recipe?.lashGuide?.style==='flight');
   assert.deepEqual(await p.evaluate(()=>state.recipe.lashGuide),cur);
   const fileReady=p.waitForEvent('download',{timeout:9000});
   await click('#lashSave');const saved=await fileReady;
   const bytes=fs.readFileSync(await saved.path());
   assert.deepEqual(JSON.parse(bytes).lashGuide,cur);
   await click('[data-lash="dash"]');await click('#lashMatch');
   await wait(()=>!busy&&!delta()&&!autoPromise&&state.recipe.lashGuide?.style==='dash');
   const body=()=>p.evaluate(()=>({inputs:state.recipe.values,native:state.native,xyz:state.mesh.Face.v}));
   const other=await body();assert(Object.keys(other.inputs).length);
   const picker=p.waitForEvent('filechooser');
   await click('#lashImport');await (await picker).setFiles({name:'test.lash.json',mimeType:'application/json',buffer:bytes});
   await wait(()=>rimWidget.current()?.style==='flight'&&!delta()&&!autoPromise);
   assert.deepEqual(await body(),other);
   assert.deepEqual((await get()),cur);
   await click('#lashZoom');await p.waitForTimeout(330);
   await shot('transfer');
   assert.equal(errors.length,0);
   console.log('PASS independent lash import, shared facial positions and rim untouched');
   console.log('PASS fit, independent drag, undo, redo, lower, add, tip, remove, mirror, native eyes, exact apply');
 }catch(e){
   console.error(String(e.stack||e).split('\n').slice(0,7).join(' ').replace(/token=\S+/g,'token=***').slice(0,345));
   console.error(await p.evaluate(()=>JSON.stringify({alert:document.querySelector('#toast')?.textContent?.slice(0,110),ready:document.querySelector('#ready')?.textContent,guide:document.querySelector('#guideInfo')?.textContent?.slice(0,110),focus:document.querySelector('#focus')?.textContent})).catch(()=>'-'));
   await shot('test-failure').catch(()=>{});process.exitCode=1;
 }finally{
   await p.close({runBeforeUnload:false});await browser.close()
 }
}
main().catch(e=>{console.error(e.message.split('\n')[0].slice(0,220));process.exitCode=1});

// Camera crops captured by the real renderer while testing complete optional eye presets.
async function study(p,out,assert){
 const fs=require('node:fs'),path=require('node:path');
 const wait=fn=>p.waitForFunction(fn,null,{timeout:140000}), click=sel=>p.locator(sel).click({timeout:17000});
 const rest=()=>wait(()=>!!state?.ready&&!busy&&!delta()&&!autoPromise&&!guideQueue&&view.meshes.Study_Lashes&&
  !$('orbit').classList.contains('hx-view-pending')&&$('face').dataset.drawnStamp===state.stamp);
 const shot=async name=>{
    await p.waitForTimeout(300);
    const box=await p.locator('#face').boundingBox();
    const clip={x:Math.floor(box.x+box.width*.021),y:Math.floor(box.y+box.height*.325),
        width:Math.floor(box.width*.958),height:Math.floor(box.height*.355)};
    await p.screenshot({path:path.join(out,name+'.png'),clip,animations:'disabled'});
 };
 const appearance=async k=>{
    await click('[data-lash="'+k+'"]');await click('#lashMatch');
    await rest(); await click('#lashZoom'); await shot(k);
    const data=await p.evaluate(()=>({style:state.recipe.lashGuide.style,values:state.recipe.values,
        count:view.meshes.Study_Lashes.t.length/3,eye:rimWidget.current().eyes.right.tufts.length}));
    assert.equal(data.style,k);assert(Object.keys(data.values).length>1);
    console.log(k,data.count,'triangles.');return data
 };
 const log=[];
 for(const k of ['halo','dew','dash','prism','lune','flight','silk','bouquet']){
    log.push(await appearance(k));
    if(k==='prism'){
       await p.screenshot({path:path.join(out,'workbench.png'),animations:'disabled'});
       for(const n of [0.25,0.5,0.75,0.95,1,0]){
          await p.locator('#lashBlink').fill(String(n));
          await rest();await shot('blink'+n)
       }
       await click('#lashFile');
       await wait(()=>!busy&&!$('lashResult').hidden);
       const message=await p.locator('#lashPath').innerText();
       assert(message.includes('Lashes.blend')&&message.includes('合睑'));
    }
 }
 fs.writeFileSync(path.join(out,'paired.json'),JSON.stringify(log,null,2));
}

// A disposable real live.py host. Credentials remain inside the temporary fixture.
async function liveCheck(p,creds,out){
 const {ctrl,bridge}=creds;
 const request=async (op,payload)=>{
    const key=op==='control'?ctrl.admin:bridge.access;
    const r=await fetch('http://127.0.0.1:'+ctrl.port+'/'+op,{method:'POST',
      headers:{'Content-Type':'application/json','Authorization':'Bearer '+key},body:JSON.stringify(payload)});
    const result=await r.json();
    if(!result.ok)throw Error(String(result.error||'room error').slice(0,146));
    return result.data;
 };
 const admin=op=>request('control',{op});
 const wait=async(fn)=>p.waitForFunction(fn,null,{timeout:120000});
 const before=await admin('status');
 try{
   await p.goto(ctrl.url,{waitUntil:'domcontentloaded'});
   await wait(()=>window.HXShared&&state?.ready&&!busy&&!!view.meshes.Body?.look&&$('face').dataset.drawnStamp===state.stamp);
   const poll=async()=>{for(let i=0;i<55;i++){const s=await admin('status');if(s.synced&&!s.busy)return s;await p.waitForTimeout(220)}throw Error('screen sync')};
   const prior=await poll();assert.equal(prior.owner,'ai');
   const call=async args=>request('call',{name:'huixiang_rim',arguments:args});
   const job={stamp:prior.stamp,side:'both',lashes:{style:'prism'},preset:'lash'};
   const dry=await call({...job,commit:false});
   assert.equal((await admin('status')).stamp,prior.stamp);
   const probe=dry.structuredContent||JSON.parse(dry.content.find(c=>c.type==='text').text);
   assert.equal((probe.result||probe).lashGuide.style,'prism');
   await call({...job,commit:true});
   await wait(()=>state.recipe.lashGuide?.style==='prism'&&!!view.meshes.Study_Lashes&&!!document.querySelector('[data-control=wing]'));
   const x=await poll();assert.notEqual(x.stamp,prior.stamp);
   await call({stamp:x.stamp,side:'left',lashes:{edit:{showLower:false,tufts:[]}},commit:true});
   await wait(()=>state.recipe.lashGuide?.eyes?.left?.tufts?.length===0&&!!view.meshes.Study_Lashes&&!guideQueue);
   assert.equal(await p.evaluate(()=>state.recipe.lashGuide.eyes.right.tufts.length),8);
   await poll();assert(await p.evaluate(()=>!HXShared.writable()));
   await p.screenshot({path:path.join(out,'live-observer.png')});
   await admin('manual');await wait(()=>HXShared.writable()&&!document.body.inert);
   await p.locator('#lashSides [data-eye=left]').click();
   await p.locator('#lashSections [data-section=lower]').click();
   await p.locator('[data-lash-field=showLower]').click();
   await wait(()=>delta()>0);
   await p.locator('#discard').click();await wait(()=>delta()===0);
   await p.waitForTimeout(850);await admin('grant');await wait(()=>!HXShared.writable());
   console.log('PASS live preview, stamp, single-eye commit, observer, manual handoff and release')
 }finally{
   await admin('close').catch(()=>{});
   await p.waitForTimeout(700)
 }
}
