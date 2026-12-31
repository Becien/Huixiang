"""Load a real previous-format full recipe, save, and read the saved JSON again.
Run with: HX_TEST_CHROME=... python -B tools/test_chest_recipe_ui.py NEW_EVIDENCE_DIR
Requires Playwright and the usual application/Blender runtime. It never uses a normal browser profile.
"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
def verify(evidence):
    evidence.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='hx-recipe-ui-') as temp, sync_playwright() as pw:
        temp=Path(temp)
        proc=subprocess.Popen([sys.executable,'-Bu','start.py','ui'],cwd=ROOT,env={**os.environ,'BROWSER':f'"{sys.executable}" "{Path(__file__).resolve()}" --no-browser %s','WHOLE53_WORK':str(temp/'work'),'HUIXIANG_EXPORT_ROOT':str(temp/'export')},stdout=(temp/'boot.log').open('wb'),stderr=subprocess.STDOUT)
        try:
            for _ in range(500):
                m=re.search(r'http://127\.0\.0\.1:\d+/portrait\?token=\S+',(temp/'boot.log').read_text(errors='replace'))
                if m:break
                assert proc.poll() is None;time.sleep(.1)
            assert m
            browser=pw.chromium.launch(executable_path=os.getenv('HX_TEST_CHROME') or None,args=['--no-sandbox','--disable-dev-shm-usage','--disable-accelerated-2d-canvas','--disable-gpu-compositing','--enable-unsafe-swiftshader'])
            page=browser.new_page(viewport={'width':1400,'height':850})
            page.on('dialog',lambda d:d.accept());page.set_default_timeout(180000)
            page.goto(m.group(0),wait_until='domcontentloaded')
            ready="typeof state!=='undefined' && state?.ready && !busy"
            page.wait_for_function(ready,polling=220)
            print('PASS opened real body editor',flush=True)
            recipe=page.evaluate('state.recipe')
            n=recipe['ordinary']['native_preset'];n['huixiang_chest_revision']=2
            n['values'].update(CustomizeBoobs=100,CustomizeSuperBoobs=30,CustomizeHyperBoobs=5,CustomizeNipple=100)
            n['chestpose']={'Angle':77,'Spacing':83,'Horizontal':34,'Vertical':99};n['bust'].pop('OuterWidth',None)
            filename=temp/'old.hx.json';filename.write_text(json.dumps(recipe,ensure_ascii=False),encoding='utf8')
            def load_file(path):
                # The button and drop path use the same hidden native file input.
                with page.expect_response(lambda r:'hx_manual_import' in r.url or ('manual_import' in (r.request.post_data or '') if r.request.method=='POST' else False), timeout=120000) as response:
                    page.locator('body > input[type=file]').set_input_files(str(path))
                resp=response.value
                assert resp.ok, (resp.status,resp.text()[:500])
                packet=resp.json();assert packet.get('ok'),packet.get('error')
                page.wait_for_function(ready,polling=220)
                assert page.evaluate('document.getElementById("toast")?.dataset.kind!=="error"'),page.locator('#toast').inner_text()
            def capture():
                return page.evaluate("({data:state.recipe.ordinary.native_preset,values:Object.fromEntries(['CustomizeBoobs','CustomizeNipple','Bust.OuterWidth','ChestPose.Horizontal','ChestPose.Vertical'].map(k=>[k,state.native[k]])),bones:state.health.bones})")
            load_file(filename);a=capture()
            assert a['values']=={'CustomizeBoobs':150,'CustomizeNipple':100,'Bust.OuterWidth':50,'ChestPose.Horizontal':67,'ChestPose.Vertical':100},a['values']
            assert a['bones']==89 and a['data']['legacy_chest_v3_migration']['volumeClipped']
            print('PASS migrated complete legacy file',a['values'],flush=True)
            page.evaluate('window.showSaveFilePicker=undefined')
            with page.expect_download() as dl:page.locator('#save').click()
            target=evidence/'saved.hx.json';dl.value.save_as(str(target));saved=json.loads(target.read_text(encoding='utf8'))
            assert saved['recipe']['ordinary']['native_preset']==a['data']
            load_file(target);b=capture();assert b==a
            print('PASS downloaded and reloaded complete native JSON idempotently',flush=True)
            # The documented persistence guarantee is saved-file import, not
            # an unsolicited recovery of a just-saved file on an unrelated tab.
            page.reload(wait_until='domcontentloaded');page.wait_for_function(ready,polling=200)
            load_file(target);c=capture();assert c==a
            print('PASS reloaded same full JSON after page reopen',flush=True)
            page.locator('#group').select_option('胸型');page.screenshot(path=str(evidence/'old_recipe_web_r4.png'))
            data=dict(values=a['values'],bones=a['bones'],migration=a['data']['legacy_chest_v3_migration'],saved_reimport_equal=True,after_reopen_file_reimport_equal=True)
            (evidence/'old_recipe_web_r4.json').write_text(json.dumps(data,indent=2),encoding='utf8')
            browser.close()
        finally:
            if proc.poll() is None:proc.terminate()
if __name__=='__main__' and '--no-browser' not in sys.argv:verify(Path(sys.argv[1]).resolve())
