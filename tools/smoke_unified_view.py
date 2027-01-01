"""End-to-end regression: actual independent 'start.py ui' and 'live.py host --ai'.
Needs Blender, NumPy, Pillow, MCP, Playwright + Chromium. Output contains only synthetic test geometry.
Usage: HX_TEST_CHROME=/path/to/chromium python tools/smoke_unified_view.py EMPTY_DIRECTORY
"""
import sys, os, subprocess, tempfile, re, time, json, base64, urllib.request, urllib.error
from pathlib import Path
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
WAIT=180000
def poll(fn, timeout=120):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        v=fn()
        if v:return v
        time.sleep(.15)
    raise TimeoutError('process did not reach required state')
def request(file,path,auth,body):
    d=json.loads(file.read_text()); u=f"http://127.0.0.1:{d['port']}/{path}"
    req=urllib.request.Request(u,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+d[auth]})
    try:r=urllib.request.urlopen(req,timeout=150)
    except urllib.error.HTTPError as e:r=e
    return json.load(r)
def spin(page,expr):
    page.wait_for_function(expr,polling=100,timeout=WAIT)
def rest(page):
    spin(page,"typeof view!=='undefined'&&state?.ready&&!busy&&view.meshes.Face&&!view.o.moving&&!view.ra&&$('face').dataset.drawnStamp===state.stamp&&!$('orbit').classList.contains('hx-view-pending')")
def capture(page,path):
    rest(page)
    canvas=page.locator('#face').bounding_box()
    page.screenshot(path=str(path),clip=canvas,animations='disabled')
    png=page.evaluate("""()=>{const c=view.canvas,buf=document.createElement('canvas');buf.width=c.width;buf.height=c.height;const ctx=buf.getContext('2d');ctx.drawImage(c,0,0);const g=c.parentNode.querySelector('.hxShadeLayer');if(g&&!g.hidden)ctx.drawImage(g,0,0);return buf.toDataURL().split(',')[1]}""")
    pixels=base64.b64decode(png);path.with_suffix('.pixels.png').write_bytes(pixels)
    return np.asarray(Image.open(path.with_suffix('.pixels.png')).convert('RGB')).astype(int)
def mode(page,k):
    page.locator('[data-mode="'+k+'"]').click()
    spin(page,f"mode==='{k}'")
    rest(page)
    assert page.locator('#disp .on').get_attribute('data-mode')==k
def run(out):
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='hx-view-test-') as tmp,sync_playwright() as pw:
        work=Path(tmp);procs=[]; env={**os.environ,'BROWSER':'/bin/true %s','WHOLE53_WORK':str(work/'manual'),'HUIXIANG_EXPORT_ROOT':str(work/'exports'),'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
        def launch(args,name,cwd=ROOT,extra=None):
            f=(work/(name+'.log')).open('wb')
            p=subprocess.Popen([sys.executable,'-Bu',*args],cwd=cwd,env={**env,**(extra or {})},stdout=f,stderr=f)
            f.close();procs.append(p);return p
        room=work/'room'; ctrl=room/'control.json'; bridge=work/'bridge.json'
        live=launch(['live.py','host','--ai','--name','Test89','--room',str(room),'--out',str(work/'exports'),'--link',str(bridge)],'live')
        manual=launch(['start.py','ui'],'manual')
        b=None
        try:
            poll(lambda:ctrl.exists() and bridge.exists());mu=poll(lambda:re.search(r'http://127\.0\.0\.1:\d+/portrait\?token=\S+',(work/'manual.log').read_text()))
            lu=json.loads(ctrl.read_text())['url']
            b=pw.chromium.launch(executable_path=os.getenv('HX_TEST_CHROME') or None,args=['--no-sandbox','--disable-dev-shm-usage','--disable-accelerated-2d-canvas','--disable-gpu-compositing','--enable-unsafe-swiftshader'])
            opts={'viewport':{'width':1390,'height':867},'device_scale_factor':1}
            p=b.new_page(**opts);w=b.new_page(**opts);pages=(p,w);errors=[]
            for page in pages:
                page.set_default_timeout(WAIT);page.on('pageerror',lambda e:errors.append(str(e)))
            # Test probe pauses DELIVERY only; payloads and mesh/material generation are real.
            w.add_init_script("""{let raw=window.fetch;window.fetch=async(url,init)=>{const r=await raw(url,init);
              if(url==='/api'&&init?.body){const v=JSON.parse(init.body);if(v.op==='hx_surface'&&window.qaOld===v.stamp){window.qaOldSeen=true;await new Promise(resolve=>window.qaReleaseOld=resolve);}if(v.op==='hx_surface'&&window.qaHold&&window.qaOld!==v.stamp){window.qaPending=v.stamp;await new Promise(resolve=>window.qaRelease=resolve);}if(v.op==='hx_surface'&&window.qaFail){window.qaFail=false;return new Response(JSON.stringify({ok:false,error:'QA: 可选材质载入失败'}),{status:503});}}
              return r;}}""")
            p.goto(mu.group(0),wait_until='domcontentloaded');w.goto(lu,wait_until='domcontentloaded')
            for page in pages:
                spin(page,"typeof view!=='undefined'&&!!view.meshes.Body?.look&&!busy&&!!orbit")
                assert page.locator('#liveBody').count()==0
            admin=lambda op:request(ctrl,'control','admin',{'op':op})
            api=lambda name,args:request(bridge,'call','access',{'name':name,'arguments':args})
            def status():return admin('status')['data']
            def wait_live():
                spin(w,"document.body.classList.contains('hx-locked')&&!document.body.inert&&!!view.meshes.Body?.look&&!busy");rest(w);return poll(lambda:status()['synced'])
            wait_live()
            assert w.locator('#open').is_hidden() and not w.locator('#open').is_visible()
            q0=status();v0=w.evaluate("view.meshes.Body.v.slice(0,24)")
            denied=w.evaluate("async()=>{try{await api('apply',{stamp:state.stamp,native:{CustomizeHeight:155},values:{}});return false}catch(e){return e.message}}")
            assert '只读' in str(denied) and status()['stamp']==q0['stamp']
            print('PASS initial real entrypoints, observer locked',flush=True)
            choose={'CustomizeSkinColor':7,'CustomizeHeight':167}
            w.evaluate('window.qaOld=state.stamp;requestSurface(state)');spin(w,'!!window.qaOldSeen');
            w.evaluate('window.qaHold=true')
            rr=api('huixiang_apply',{'stamp':q0['stamp'],'values':{'lid.lowerHeight':.055},'native':choose})
            assert rr['ok'],rr
            spin(w,"!!window.qaPending&&state.stamp===qaPending&&!!window.qaRelease")
            w.wait_for_timeout(1100);mid=status()
            assert not mid['synced'] and mid['visibleStamp']!=mid['stamp'],{k:mid[k] for k in ['synced','visibleStamp','stamp']}
            w.evaluate('window.qaHold=false;window.qaRelease()');wait_live();new=status()
            assert new['synced'] and new['visibleStamp']==new['stamp'] and new['stamp']!=q0['stamp']
            mat=w.evaluate('view.meshes.Body.look.faces[0].tint_srgb');w.evaluate('window.qaReleaseOld()');w.wait_for_timeout(500);assert mat==w.evaluate('view.meshes.Body.look.faces[0].tint_srgb') and w.evaluate('state.native.CustomizeSkinColor')==7
            print('PASS delayed real surface: accepted != displayed until painted, then synced',flush=True)
            assert w.evaluate('state.native.CustomizeSkinColor')==7 and w.evaluate('state.native.CustomizeHeight')==167
            # Use the ordinary full-file browser entrypoint, not a mock recipe.
            with p.expect_file_chooser() as pick:p.locator('#open').click()
            pick.value.set_files(str(room/'latest.hx.json'))
            spin(p,"state.native.CustomizeSkinColor===7&&state.native.CustomizeHeight===167&&!busy&&!!view.meshes.Body?.look");rest(p)
            def capview(page):
                return page.evaluate("""()=>({yaw:view.o.yaw,pitch:view.o.pitch,zoom:view.o.zoom,dx:view.o.dx,dy:view.o.dy,frame:view.o.frame,dimensions:[view.canvas.width,view.canvas.height],backend:view.canvas.dataset.renderer,bodyTexture:view.meshes.Body?.look?.faces[0]?.texture,bodyTint:view.meshes.Body?.look?.faces[0]?.tint_srgb,keys:Object.keys(view.meshes),active:mode})""")
            comparisons={};timings={}
            for lab,page in zip(['manual','observer'],pages):
                page.add_style_tag(content='#orbit{flex:none!important;height:560px!important;width:630px!important;align-self:center}');page.locator('#resetView').click();rest(page)
                page.locator('[data-angle="35"]').click();rest(page)
                assert page.evaluate('view.o.yaw')==35
            def checkpair(label,k):
                imgs=[];info=[]
                for name,page in zip(('manual','observer'),pages):
                    mode(page,k);info.append(capview(page));imgs.append(capture(page,out/f'{label}-{name}.png'))
                assert info[0]==info[1],(label,info)
                diff=np.abs(imgs[0]-imgs[1])
                assert diff.max()==0,(label,diff.max(),diff.mean())
                if k in ('gray','wire'):assert np.all(imgs[0].max(2)==imgs[0].min(2)),(label,'non-neutral geometry')
                if k=='live':assert (imgs[0].max(2)-imgs[0].min(2)>12).sum()>1000,label
                comparisons[label]={'max_rgb_delta':int(diff.max()),'mean_rgb_delta':float(diff.mean()),**info[0]}
            for k in ('live','gray','wire'):checkpair('body-'+k,k)
            for page in pages:assert page.locator('[data-mode=heat]').is_hidden();page.locator('#faceMode').click()
            for k in ('live','heat'):checkpair('face-'+k,k)
            for page in pages:assert page.evaluate('view.meshes.Face.value.some(v=>v>.5)')
            for page in pages:
                page.locator('#bodyMode').click();rest(page);assert page.evaluate('view.o.yaw')==35
                mode(page,'live')
            print('PASS body shading/clay/wire and face shading/displacement match pixel-for-pixel',flush=True)
            for name,page in zip(('manual','observer'),pages):
                timings[name]=page.evaluate("""()=>{const a=[];for(let i=0;i<20;i++){const t=performance.now();HXView.draw(view.canvas,view.meshes,{...view.o,yaw:i*3-30});view.canvas.getContext('2d').getImageData(1,1,1,1);if(i>=4)a.push(performance.now()-t);} view.request();return a}""")
            # Change another actual material; fallback must be truthful, unlock correctly and allow retry.
            w.evaluate("window.qaFail=true")
            rr=api('huixiang_apply',{'stamp':status()['stamp'],'values':{},'native':{'CustomizeSkinColor':3}})
            assert rr['ok'],rr
            spin(w,"mode==='gray'&&!!shadeError&&state.native.CustomizeSkinColor===3&&!$('orbit').classList.contains('hx-view-pending')")
            w.wait_for_timeout(750);assert status()['synced'] and not w.evaluate('!!view.meshes.Body.look')
            mode(w,'live');spin(w,"!!view.meshes.Body.look&&!shadeError")
            assert admin('manual')['ok'];spin(w,"window.HXShared.writable()&&!document.body.inert")
            assert w.locator('#open').is_visible() and w.locator('#open').text_content()=='载入 JSON'
            # Hold a real draft on the takeover page; grant must not discard it.
            fld=w.locator('[data-field="CustomizeHeight"] input[type=range]')
            w.locator('[data-tab=body]').click();fld.fill('168');spin(w,"delta()>0");w.wait_for_timeout(750)
            reject=admin('grant');assert not reject['ok'] and status()['owner']=='manual',reject
            w.locator('#discard').click();spin(w,"delta()===0")
            with w.expect_file_chooser() as pick:w.locator('#open').click()
            pick.value.set_files(str(room/'latest.hx.json'));spin(w,"!busy&&state.native.CustomizeSkinColor===3&&!!view.meshes.Body.look");rest(w)
            w.wait_for_timeout(1000);assert admin('grant')['ok'];spin(w,"!HXShared.writable()&&document.body.classList.contains('hx-locked')")
            assert w.locator('#open').is_hidden() and status()['owner']=='ai'
            print('PASS native material error fallback/retry; real draft blocks grant; takeover import; re-lock',flush=True)
            assert not errors,errors
            p.close(run_before_unload=False);w.close();manual.wait(timeout=35)
            assert live.poll() is None
            assert admin('close')['ok'];live.wait(timeout=15)
            print('PASS independent manual exits, workflow only exits via close',flush=True)
            report={'environment':'Linux Chromium '+b.version,'test_character':'Test89 (independent neutral base → nondefault preset 7, height 167, then preset 3)','views':comparisons,'frame_ms':{k:{'median':float(np.median(v)),'p90':float(np.percentile(v,90)), 'samples':len(v)} for k,v in timings.items()},'delayedSurface':{'different_while_pending':mid['visibleStamp']!=mid['stamp'],'synced_while_pending':mid['synced'],'agreed_after_draw':new['visibleStamp']==new['stamp'],'late_previous_material_ignored':True},'mutation_rejected_in_observer':True,'nonempty_draft_blocks_handoff':True,'material_failure_switches_to_clay_and_retry_restores_shader':True,'manual_import_after_handoff':True,'tab_exit_semantics':True,'js_errors':errors}
            (out/'receipt.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
        except Exception:
            for tag,page in [('manual',locals().get('p')),('observer',locals().get('w'))]:
                if page and not page.is_closed():
                    try: print(tag,page.evaluate("({mode,editor,tab,busy,delta:delta(),owner:document.body.dataset.hxOwner,wholeInert:document.body.inert,note:$('note').textContent,message:$('message').textContent,autoError,bodyError,shadeError,stamp:state?.stamp,shown:$('face').dataset.drawnStamp})"),flush=True)
                    except Exception:pass
            raise
        finally:
            if b:b.close()
            for pr in procs:
                if pr.poll() is None:pr.terminate()
                try:pr.wait(timeout=10)
                except subprocess.TimeoutExpired:pr.kill()
            for log in work.glob('*.log'):(out/log.name).write_text(re.sub(r'(?<=token=)[\w-]+','REDACTED',log.read_text(errors='replace')))
if __name__=='__main__':run(Path(sys.argv[1]).resolve())
