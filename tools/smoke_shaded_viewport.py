"""Real manual UI, native model/materials, software/hardware GL and CPU fallback.
Optional QA dependencies: Playwright, Pillow, NumPy; see README. Example:
HX_TEST_CHROME=/path/to/chromium python tools/smoke_shaded_viewport.py empty-output-dir
For a side-by-side benchmark add --baseline-viewport path/to/old/viewport.js.
Times are CPU submission + forced completion per frame, NOT device FPS.
"""
import argparse
import base64
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import tempfile
import time

if '--noop-browser' in sys.argv:
    raise SystemExit(0)
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
FRAME="""([backend,yaw,drag,capture])=>{
 const C=view.canvas, M=view.meshes, layer=()=>C.parentElement.querySelector('.hxShadeLayer'), O={...view.o,yaw,pitch:0,dx:0,dy:0,zoom:1,point:-1,pick:false,moving:drag,layered:true,cpuOnly:backend==='fallback',forceGL:backend==='forcedGL'};
 if(backend==='old'&&layer())layer().hidden=true;
 const start=performance.now();(backend==='old'?window.qaOld:HXView).draw(C,M,O);const submitted=performance.now();
 const gpu=backend!=='old'&&C.dataset.renderer==='webgl2';
 if(gpu){const g=layer().getContext('webgl2');g.readPixels(C.width>>1,C.height>>1,1,1,g.RGBA,g.UNSIGNED_BYTE,new Uint8Array(4));}
 C.getContext('2d').getImageData(0,0,1,1);const done=performance.now();
 let png=null;if(capture){
   const m=document.createElement('canvas');m.width=C.width;m.height=C.height;const c=m.getContext('2d');c.drawImage(C,0,0);if(gpu)c.drawImage(layer(),0,0);
   png=m.toDataURL().split(',')[1];
 }
 return {backend:gpu?'webgl2':'cpu',width:C.width,height:C.height,submit_ms:submitted-start,complete_ms:done-start,png};
}"""
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('out',type=Path);a.add_argument('--baseline-viewport',type=Path)
    a.add_argument('--samples',type=int,default=18);args=a.parse_args();out=args.out.resolve();out.mkdir(exist_ok=False,parents=True)
    import numpy as np
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix='hx-shade-') as work, sync_playwright() as pw:
        flags=['--no-sandbox','--disable-dev-shm-usage','--disable-accelerated-2d-canvas','--disable-gpu-compositing','--enable-unsafe-swiftshader']
        if os.getenv('HX_TEST_SWIFTSHADER'):flags+=['--use-gl=angle','--use-angle=swiftshader']
        b=pw.chromium.launch(executable_path=os.getenv('HX_TEST_CHROME') or None, args=flags)
        p=b.new_page(viewport={'width':1500,'height':928},device_scale_factor=1)
        timeout=int(os.getenv('HX_VIEW_WAIT_MS','240000'));p.set_default_timeout(timeout);errs=[];p.on('pageerror',lambda e:errs.append(str(e)))
        env={**os.environ,'BROWSER':f'"{sys.executable}" "{Path(__file__).resolve()}" --noop-browser %s','WHOLE53_WORK':work,'HUIXIANG_EXPORT_ROOT':str(Path(work)/'exports')}
        log=Path(work)/'run.log'
        with log.open('wb') as f:
            proc=subprocess.Popen([sys.executable,'-B','-u','start.py','ui'],cwd=ROOT,env=env,stdout=f,stderr=f)
        try:
            for _ in range(400):
                m=re.search(r'http://127\.0\.0\.1:\d+/portrait\?token=\S+',log.read_text(encoding='utf8',errors='replace'))
                if m:break
                assert proc.poll() is None;time.sleep(.1)
            assert m,'missing launch URL';p.goto(m.group(0),wait_until='domcontentloaded');print('Opened actual editor; waiting for native shade data',flush=True)
            p.wait_for_function("typeof state!=='undefined'&&state?.ready&&!busy&&!!orbit&&!!view.meshes.Body?.look",polling=220)
            assert not p.locator('[data-mode=paint]').count()
            cube=p.locator('[data-reference-cube]')
            assert cube.count()==1 and not cube.is_checked() and '1 m' in p.locator('.metricKey').text_content()
            # Verify complete new 89-bone control set, not just labels in HTML.
            p.locator('#group').select_option('胸型')
            ctrls=p.evaluate("state.nativeControls.filter(c=>c.tab==='胸型').map(c=>({id:c.id,label:c.label,initial:c.initial,min:c.min,max:c.max,low:c.low,high:c.high}))")
            expected={'ChestPose.Angle':('胸部角度',50,100),'ChestPose.Spacing':('胸部间距',50,100),'ChestPose.Horizontal':('胸部水平位置',50,100),'ChestPose.Vertical':('胸部垂直位置',50,100),'Bust.OuterWidth':('外扩程度',50,100),'CustomizeBoobs':('基础体积',50,150),'CustomizeNipple':('局部凸起',0,100)}
            assert p.evaluate('state.nativeControls.length')==71
            by_id={c['id']:c for c in ctrls}
            for key,(label,initial,maximum) in expected.items():
                c=by_id[key];assert (c['label'],c['initial'],c['min'],c['max'])==(label,initial,0,maximum),c
                field=p.locator('[data-field="'+key+'"] input[type=range]');assert field.count()==1 and int(field.input_value())==initial
            assert all(x not in by_id and p.locator('[data-field="'+x+'"]').count()==0 for x in ['Bust.Height','Bust.Spacing','Bust.Upper','Bust.Breadth','CustomizeSuperBoobs','CustomizeHyperBoobs'])
            assert by_id['CustomizeNipple']['low']=='0 mm' and by_id['CustomizeNipple']['high']=='6 mm'
            assert (by_id['ChestPose.Horizontal']['low'],by_id['ChestPose.Horizontal']['high'])==('向内','向外')
            assert (by_id['ChestPose.Vertical']['low'],by_id['ChestPose.Vertical']['high'])==('向下','向上')
            print('PASS 89 controls:',json.dumps(ctrls,ensure_ascii=False),flush=True)
            # Exercise each revised model control through actual UI input, not a direct backend call.
            edits=[]
            def edit(key,target,term):
                p.locator('#search').fill(term);field=p.locator('[data-field="'+key+'"] input[type=range]');field.focus()
                p.evaluate("window.qaField=document.activeElement;window.qaBefore={stamp:state.stamp,serial:previewShown,v:Array.from(view.meshes.Body.v),group:$('group').value,search:$('search').value,scroll:$('items').scrollTop};")
                field.evaluate("(el,value)=>{el.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerId:77}));el.value=value;el.dispatchEvent(new Event('input',{bubbles:true}));}",target)
                p.wait_for_function("previewShown>qaBefore.serial&&nativeVisual?.mesh.Body&&state.stamp===qaBefore.stamp",polling=150)
                live=p.evaluate("key=>({delta:delta(),max:Math.max(...view.meshes.Body.v.map((v,i)=>Math.abs(v-qaBefore.v[i]))),value:native[key],previewError})",key)
                assert live['delta']>0 and live['max']>.1 and live['value']==target and not live['previewError'],live
                field.evaluate("el=>el.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,pointerId:77}))")
                p.wait_for_function("!autoPromise&&!delta()&&!autoError&&!busy&&state.stamp!==qaBefore.stamp&&!!view.meshes.Body.look",polling=180)
                committed=p.evaluate("key=>({value:state.native[key],same:document.activeElement===qaField,group:$('group').value,search:$('search').value,scroll:$('items').scrollTop,prior:{group:qaBefore.group,search:qaBefore.search,scroll:qaBefore.scroll}})", key)
                assert committed['value']==target and committed['same'] and all(committed[k]==v for k,v in committed['prior'].items()),committed
                edits.append(dict(id=key, live=live, committed=committed))
                print('PASS live slider preview and auto-commit:',key,live,committed,flush=True)
            edit('CustomizeBoobs',115,'CustomizeBoobs')
            edit('Bust.OuterWidth',65,'Bust.OuterWidth')
            edit('CustomizeNipple',50,'CustomizeNipple')
            edit('ChestPose.Horizontal',35,'ChestPose')
            edit('ChestPose.Vertical',65,'ChestPose')
            edit('ChestPose.Angle',65,'ChestPose')
            edit('ChestPose.Spacing',65,'ChestPose')
            # The optional cube must preserve the *current* model framing and rail.
            p.evaluate("view.yaw(0);view.o.zoom=.50;view.request()")
            p.wait_for_function("!view.ra",polling=80)
            before=p.evaluate("JSON.stringify([view.o.frame,view.o.yaw,view.o.pitch,view.o.zoom,view.o.dx,view.o.dy,state.stamp,editor,tab,$('group').value,$('search').value,$('items').scrollTop,Object.keys(view.meshes)])")
            cube.evaluate('(el)=>el.click()');p.wait_for_function("view.o.referenceCube&&!view.ra",polling=80)
            after=p.evaluate("JSON.stringify([view.o.frame,view.o.yaw,view.o.pitch,view.o.zoom,view.o.dx,view.o.dy,state.stamp,editor,tab,$('group').value,$('search').value,$('items').scrollTop,Object.keys(view.meshes)])")
            assert before==after and p.evaluate("$('items').contains(qaField)"),after
            def canvas_snapshot(name):
                png=p.evaluate("""()=>{const C=view.canvas, m=document.createElement('canvas');m.width=C.width;m.height=C.height;const ctx=m.getContext('2d');ctx.drawImage(C,0,0);const layer=C.parentElement.querySelector('.hxShadeLayer');if(layer&&!layer.hidden)ctx.drawImage(layer,0,0);return m.toDataURL().split(',')[1]}""")
                (out/name).write_bytes(base64.b64decode(png))
            canvas_snapshot('cube-front.png')
            p.evaluate("view.o.yaw=30;view.o.pitch=20;view.request()")
            p.wait_for_function("!view.ra",polling=80);canvas_snapshot('cube-orbit.png')
            cube.evaluate('(el)=>el.click()');p.wait_for_function("!view.o.referenceCube&&!view.ra",polling=80)
            p.evaluate("view.reset();document.querySelector('#search').value='';document.querySelector('#search').dispatchEvent(new Event('input'));document.querySelector('#group').value='';document.querySelector('#group').dispatchEvent(new Event('change'))")
            print('PASS optional cube toggle preserved camera, mesh, stamp and sidebar',flush=True)
            info=p.evaluate("({vertices:view.meshes.Body.v.length/3,triangles:view.meshes.Body.t.length/3,parts:Object.keys(view.meshes),frame:view.o.frame})")
            assert (info['vertices'],info['triangles'])==(17567,31086),info
            if args.baseline_viewport:
                p.evaluate("window.qaNew=HXView");p.add_script_tag(content=args.baseline_viewport.read_text(encoding='utf8'));p.evaluate("window.qaOld=HXView;window.HXView=qaNew")
            def frame(impl,yaw=0,drag=False,snapshot=None):
                r=p.evaluate(FRAME,[impl,yaw,drag,bool(snapshot)]);png=r.pop('png')
                if png:(out/(snapshot+'.png')).write_bytes(base64.b64decode(png))
                return r
            modes=['new','fallback','forcedGL']+(['old'] if args.baseline_viewport else [])
            results={k:[] for k in modes+['moving']};img={}
            for k in modes:
                frame(k,snapshot=k);img[k]=np.asarray(Image.open(out/(k+'.png')).convert('RGBA')).astype(int)
            region=img['fallback'][:,:,:3].max(2)-img['fallback'][:,:,:3].min(2)>8
            assert region.sum()>1000
            diff=np.abs(img['fallback'][:,:,:3]-img['forcedGL'][:,:,:3])[region]
            info.update(model_pixels=int(region.sum()),model_rgb_mae=float(diff.mean()),model_rgb_p99=float(np.percentile(diff,99)))
            assert info['model_rgb_mae']<2.5 and info['model_rgb_p99']<15,info
            for i in range(max(8,args.samples)):
                for k in (modes if i%2 else list(reversed(modes))):results[k].append(frame(k,(i*7)%100-40))
            for i in range(max(8,args.samples)):results['moving'].append(frame('new',(i*7)%100-40,True))
            for k in ['gray','wire']:
                p.evaluate(f"document.querySelector('[data-mode={k}]').click()");frame('new',snapshot=k)
                v=np.asarray(Image.open(out/(k+'.png')).convert('RGB'));assert np.all(v.max(2)==v.min(2)),k
            p.evaluate("document.querySelector('[data-mode=live]').click()");frame('new')
            data=p.context.new_cdp_session(p).send('Page.captureScreenshot',{'format':'png','fromSurface':True})['data']
            (out/'window.png').write_bytes(base64.b64decode(data))
            # Exercise actual manual mode switches and zoom settlement, not just direct draw().
            p.evaluate("document.querySelector('#faceMode').click()")
            p.wait_for_function("editor==='face' && !!view.meshes.Face.look && !view.meshes.Body",polling=180)
            zoom=p.evaluate("""()=>{const old=view.o.zoom;view.canvas.dispatchEvent(new WheelEvent('wheel',{deltaY:-120,cancelable:true}));return {old,now:view.o.zoom,low:view.o.moving}}""")
            assert zoom['low'] and zoom['now']>zoom['old']
            p.wait_for_function("!view.o.moving && !view.ra",polling=80)
            q=p.context.new_cdp_session(p)
            (out/'face-window.png').write_bytes(base64.b64decode(q.send('Page.captureScreenshot',{'format':'png','fromSurface':True})['data']))
            p.evaluate("document.querySelector('#specialDetail').click()")
            p.wait_for_url('**/lower?**',wait_until='domcontentloaded')
            p.wait_for_function("document.querySelector('#status')?.textContent==='已固定起点'&&!document.querySelector('#open').disabled",polling=180)
            assert not p.locator('[data-look=paint]').count() and '1 m' in p.locator('.metricKey').text_content() and not p.locator('[data-reference-cube]').is_checked()
            p.locator('[data-look=native]').evaluate('(b)=>b.click()')
            p.wait_for_function("!!document.querySelector('#canvas').dataset.renderer",polling=120)
            (out/'protected-window.png').write_bytes(base64.b64decode(q.send('Page.captureScreenshot',{'format':'png','fromSurface':True})['data']))
            summary={k:dict(backend=r[-1]['backend'],width=r[-1]['width'],height=r[-1]['height'],p50_ms=float(np.median([x['complete_ms'] for x in r[4:]])),p90_ms=float(np.percentile([x['complete_ms'] for x in r[4:]],90))) for k,r in results.items()}
            assert not errs,errs;(out/'receipt.json').write_text(json.dumps(dict(info=info,summary=summary,samples=results,controls=ctrls,edits=edits,cube_unchanged=before==after),indent=2))
            print(json.dumps(dict(info=info,summary=summary),ensure_ascii=False))
        except Exception:
            print('UI diagnostics:',p.locator('#ready,#status,#message,#toast').all_text_contents(),flush=True)
            print(p.evaluate("({ready:typeof state==='undefined'?null:state?.ready,body:typeof bodyData==='undefined'?null:!!bodyData?.v,look:typeof view==='undefined'?null:!!view.meshes.Body?.look,autoError:typeof autoError==='undefined'?null:autoError,previewError:typeof previewError==='undefined'?null:previewError,bodyError:typeof bodyError==='undefined'?null:bodyError})"),flush=True)
            raise
        finally:
            b.close();proc.terminate();proc.wait(timeout=30)
if __name__=='__main__':main()
