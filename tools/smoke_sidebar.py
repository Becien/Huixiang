"""Manual editor sidebar regression: real Chromium + real saved source and solves.
Run: HX_TEST_CHROME=/path/to/chrome python tools/smoke_sidebar.py
HX_SIDEBAR_PART may select native, typing, rim, styles, or protected (default all).
Optional dependency: playwright. Isolated workspace, no production or user profile.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

if '--noop-browser' in sys.argv:
    raise SystemExit(0)

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run():
    part=os.environ.get('HX_SIDEBAR_PART','all');assert part in ('all','native','typing','rim','styles','protected')
    with tempfile.TemporaryDirectory(prefix='hx-sidebar-') as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('HX_TEST_CHROME') or None,
                                     headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1280, 'height': 730})
        page.on('dialog', lambda dialog: dialog.accept())
        errors = []
        def page_error(e):
            errors.append(str(e));print('JS ERROR:', e,flush=True)
        page.on('pageerror', page_error)
        exe = sys.executable
        env = {**os.environ, 'WHOLE53_WORK': tmp, 'BROWSER':f'"{exe}" "{Path(__file__).resolve()}" --noop-browser %s'}
        log = Path(tmp)/'launch.log'
        with log.open('wb') as out:
            proc = subprocess.Popen([exe, '-B', str(ROOT/'start.py'), 'ui'], cwd=ROOT, stdout=out, stderr=out, env=env)
        try:
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                m=re.search(r'http://127.0.0.1:\d+/portrait\?token=\S+', log.read_text(encoding='utf8'))
                if m: break
                assert proc.poll() is None, 'launcher exited before opening its manual session'
                time.sleep(.1)
            assert m, 'no manual session URL'
            page.goto(m.group(0),wait_until='domcontentloaded')
            def wait(expr,arg=None):
                try:
                    page.wait_for_function(expr,arg=arg,polling=150,timeout=int(os.getenv('HX_SIDEBAR_WAIT_MS','240000')))
                except Exception:
                    print('Timed out:',expr,page.locator('#ready,#status,#message,#toast').all_text_contents(),flush=True)
                    print(page.evaluate("({solveError:typeof autoError==='string'?autoError:null,stamp:typeof state==='undefined'?null:state?.stamp,lastReview:typeof eyeReport==='undefined'?null:eyeReport?.stamp,delta:typeof delta==='function'?delta():null})"),flush=True)
                    raise
            def applied():
                wait("!autoPromise && delta()===0 && !busy && !autoError")
            def mark(id,kind='range'):
                key='[data-field="'+id+'"] input[type='+kind+']'
                loc=page.locator(key);loc.focus()
                page.evaluate("w=>{window.qaNode=document.activeElement;const q=$('items');q.scrollTop=Math.min(173,q.scrollHeight-q.clientHeight);window.qaRail={editor,tab,g:$('group').value,k:$('search').value,y:q.scrollTop,id:qaNode.closest('[data-field]').dataset.field};}",id)
                return loc
            def stable(label=''):
                out=page.evaluate("({editor,tab,g:$('group').value,k:$('search').value,y:$('items').scrollTop,id:document.activeElement.closest('[data-field]')?.dataset.field||'',same:document.activeElement===qaNode,expected:qaRail})")
                assert out['same'] and all(out[k]==v for k,v in out['expected'].items()),out
                if label and os.getenv('HX_SIDEBAR_EVIDENCE'):
                    where=Path(os.environ['HX_SIDEBAR_EVIDENCE']);where.mkdir(parents=True,exist_ok=True)
                    page.locator('#items').screenshot(path=str(where/(label+'.png')))
                return {k:out[k] for k in ['tab','k','g','y','same']}
            wait("typeof state!=='undefined'&&state?.ready&&!busy")
            if part in ('all','native'):
                page.locator('#group').select_option('体型')
                page.locator('#search').fill('Customize')
                field=mark('CustomizeLowerLegLength')
                before=int(field.input_value())
                for _ in range(3):field.press('ArrowRight')
                applied()
                assert page.evaluate('state.native.CustomizeLowerLegLength')==before+3
                print('PASS body relative to native inputs:',json.dumps(stable('body'),ensure_ascii=False),flush=True)
                # Edit through the SAME retained node again; no stale closure/writes to the old draft.
                field.press('ArrowLeft');applied()
                assert page.evaluate('state.native.CustomizeLowerLegLength')==before+2
                stable()
                page.locator('#faceMode').click();page.locator('[data-tab=nativeFace]').click()
                assert page.locator('#search').input_value()=='' and page.locator('#group').input_value()==''
                page.locator('#group').select_option('脸部');page.locator('#search').fill('Customize')
                face=mark('CustomizeMatsugeThick')
                face.press('ArrowRight')
                wait("!!autoPromise")
                # The later value arrives while the previous stamp is being validated.
                face.press('ArrowRight');face.press('ArrowRight');applied()
                assert page.evaluate('state.native.CustomizeMatsugeThick')==53
                print('PASS consecutive face edits, late reply:',json.dumps(stable('native-face'),ensure_ascii=False),flush=True)
                # The edited view means deviation from the base, not just unsent edits.
                page.locator('[data-tab=edited]').click()
                ctrl=mark('CustomizeMatsugeThick')
                ctrl.press('ArrowLeft');applied()
                assert page.locator('[data-field=CustomizeMatsugeThick]').count()==1
                assert stable()['same']
                # Selecting another tab during a solve is deliberate; an old response must not switch back.
                ctrl.press('ArrowLeft');wait("!!autoPromise")
                page.locator('#bodyMode').click();page.locator('[data-tab=bodyColor]').click();page.locator('#search').fill('ColorR')
                applied()
                assert page.evaluate("[editor,tab,$('search').value]")==['body','bodyColor','ColorR']
                print('PASS edited view retention; switching tabs during an in-flight request stayed in the new tab',flush=True)
            if part in ('all','typing'):
                # A typed but uncommitted number survives acknowledgement of a different field.
                page.locator('[data-tab=body]').click()
                mark('CustomizeLowerLegLength').press('ArrowRight');wait('!!autoPromise')
                num=mark('CustomizeHeight','number')
                num.fill('172')
                # Chromium scrolls an offscreen field into view when typing. Measure AFTER that
                # deliberate input, and BEFORE the other field's delayed exact solve returns.
                page.evaluate("qaRail.y=$('items').scrollTop");applied()
                assert stable()['same'] and num.input_value()=='172'
                num.press('Enter');applied()
                assert page.evaluate('state.native.CustomizeHeight')==172
                print('PASS file state follows retained input; deliberate tab navigation & in-progress typing',flush=True)
            if part in ('all','rim'):
                page.locator('#faceMode').click();page.locator('[data-tab=rim]').click()
                wait("!$('rimBench').inert && $('rimTabs').children.length>0")
                page.locator('[data-target=left]').click();page.locator('#rimTabs button[data-edge=bottom]').click()
                page.evaluate("$('metricBox').open=true");page.locator('#wantLength').fill('15.123')
                rim=page.locator('#rim_length');rim.focus();page.evaluate("window.qaRim=document.activeElement;$('rimBench').scrollTop=185;window.qaRimY=$('rimBench').scrollTop")
                rim.press('ArrowRight');page.evaluate("qaRimY=$('rimBench').scrollTop");applied()
                wait("eyeReport?.stamp===state.stamp")
                row=page.evaluate("({same:document.activeElement===qaRim,focus:document.activeElement.id,scroll:$('rimBench').scrollTop,target:qaRimY,open:$('metricBox').open,typed:$('wantLength').value,edge:rimWidget.saved().edge,side:rimWidget.saved().side})")
                assert row['same'] and row['scroll']==row['target'] and row['open'] and [row[k] for k in ('typed','edge','side')]==['15.123','bottom','left'],row
                print('PASS rim edge/side/pane, disclosure, unsubmitted mm field, focused DOM node & scroll',flush=True)
            if part in ('all','styles'):
                page.locator('#faceMode').click()
                wait("!!$('eyeLooks').firstElementChild")
                preset=page.locator('#eyeLooks button').first
                sid=preset.get_attribute('data-kind');preset.click()
                strength=page.locator('#takeWeight');strength.press('ArrowLeft')
                applied()
                wait("eyeReport?.stamp===state.stamp")
                assert page.evaluate("s=>selectedStyles.eye.id===s&&selectedStyles.eye.pct===95 && $('takeWeight').value==='95' && $('strengthValue').value==='95%' && $('eyeLooks').querySelector('[aria-pressed=true]').dataset.kind===s",sid)
                print('PASS eye style, 95% strength and selected button survived exact solve/review',flush=True)
            if part in ('all','protected'):
                page.locator('#faceMode').click()
                page.locator('#specialDetail').click()
                wait("document.querySelector('#status')?.textContent==='已固定起点' && !document.querySelector('#open').disabled")
                page.locator('[data-group=mouth]').click()
                lo=page.locator('#field_lipWidth');lo.focus()
                page.evaluate("window.qaLower=document.activeElement;document.querySelector('#sliders').scrollTop=90;window.qaLowerY=document.querySelector('#sliders').scrollTop")
                lo.press('ArrowRight');page.evaluate("qaLowerY=document.querySelector('#sliders').scrollTop")
                wait("document.querySelector('#status').textContent.includes('已应用')")
                assert page.evaluate("document.activeElement===qaLower&&document.querySelector('#sliders').scrollTop===qaLowerY && document.querySelector('[data-group=mouth]').getAttribute('aria-pressed')==='true'")
                print('PASS protected lower-face: mouth tab, focused slider node and scroll retained',flush=True)
            assert not errors,errors
            print('PASS selected cases ('+part+'), no runtime errors',flush=True)
        finally:
            browser.close()
            try:proc.wait(timeout=35)
            except subprocess.TimeoutExpired:
                proc.terminate();proc.wait(timeout=12)

if __name__=='__main__':
    run()
