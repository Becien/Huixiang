"""Supplement to smoke_unified_view.py: withhold real geometry, compare draw hot path against 1193814.
Usage: python tools/smoke_observer_stamp.py NEW_OUTPUT_DIRECTORY
"""
from pathlib import Path
import sys, tempfile, subprocess, os, json, time, hashlib, re
ROOT=Path(__file__).resolve().parents[1]
from smoke_unified_view import request, poll, spin, rest
from playwright.sync_api import sync_playwright
out=Path(sys.argv[1]).resolve();out.mkdir(exist_ok=False,parents=True)
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
 work=Path(tmp); log=(work/'run.log').open('w')
 room=work/'room'; bridge=work/'connection.json'; ctrl=room/'control.json'
 p=subprocess.Popen([sys.executable,'-Bu','live.py','host','--ai','--name','Test89','--room',str(room),'--link',str(bridge),'--out',str(work/'exports')],cwd=ROOT,env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'},stdout=log,stderr=log)
 b=None
 try:
  poll(lambda:ctrl.exists() and bridge.exists());b=pw.chromium.launch(executable_path=os.getenv('HX_TEST_CHROME') or None,args=['--no-sandbox','--disable-dev-shm-usage','--disable-accelerated-2d-canvas','--disable-gpu-compositing','--enable-unsafe-swiftshader'])
  w=b.new_page(viewport={'width':1600,'height':927},device_scale_factor=1)
  w.add_init_script("""{const raw=window.fetch;window.fetch=async(u,opt)=>{const r=await raw(u,opt);if(u==='/api'&&JSON.parse(opt.body).op==='hx_body'&&window.qaHold){window.qaBodyWaiting=JSON.parse(opt.body).stamp;await new Promise(f=>window.qaRelease=f)}return r}}""")
  w.goto(json.load(open(ctrl))['url'],wait_until='domcontentloaded')
  spin(w,"typeof state!=='undefined'&&state?.ready&&!!view.meshes.Body?.look&&!document.body.inert");rest(w)
  status=lambda:request(ctrl,'control','admin',{'op':'status'})['data']
  poll(lambda:status()['synced']);a=status()['stamp'];w.evaluate('window.qaHold=true')
  reply=request(bridge,'call','access',{'name':'huixiang_apply','arguments':{'stamp':a,'values':{},'native':{'CustomizeSkinColor':7,'CustomizeHeight':167}}});assert reply['ok'],reply
  spin(w,"!!window.qaBodyWaiting&&state.stamp===window.qaBodyWaiting&&!!orbit&&bodyPending===state.stamp")
  w.wait_for_timeout(1000);m=status();assert not m['synced'] and m['stamp']!=m['visibleStamp']
  w.evaluate('window.qaHold=false;window.qaRelease()');rest(w);poll(lambda:status()['synced'])
  assert status()['visibleStamp']==m['stamp'];w.locator('[data-angle="35"]').click();rest(w)
  w.screenshot(path=str(out/'观察入口_完整界面.png'));w.locator('[data-mode=gray]').click();rest(w);w.screenshot(path=str(out/'观察入口_形体界面.png'))
  h=hashlib.sha256(w.evaluate('HXView.draw.toString()').encode()).hexdigest()
  old=subprocess.check_output(['git','show','1193814:Face53_Studio/atelier13/viewport.js'],cwd=ROOT).decode()
  w.evaluate('window.qaNew=HXView');w.add_script_tag(content=old);h0=hashlib.sha256(w.evaluate('HXView.draw.toString()').encode()).hexdigest();assert h==h0
  w.evaluate('window.HXView=window.qaNew');w.locator('[data-mode=live]').click();rest(w)
  proof={'geometry_delayed_while_material_ready':True,'synced_while_geometry_pending':m['synced'],'old_visible_not_acknowledged_as_new':m['stamp']!=m['visibleStamp'],'new_visible_acknowledged_after_geometry_drawn':True,'baseline_and_candidate_draw_function_identical_sha256':h}
  (out/'supplement.json').write_text(json.dumps(proof,indent=2));print(proof,flush=True)
 finally:
  if b:b.close()
  p.terminate();p.wait(timeout=10)
