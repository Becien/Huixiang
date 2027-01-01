"""Real Human89 + one disposable Chromium to check observer refresh and receipt semantics.

Use a temporary profile, no system tabs. Requires the same websockets library
as smoke_manual_ui.py. No production assets or user data are edited.
"""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
sys.dont_write_bytecode=True
from smoke_manual_ui import Tab, close_browser, get, spin, newtab
import live


def test(root):
    for k in ('CONFIG','SCRIPTS','EXTENSIONS','DATAFILES','RESOURCES'):
        os.environ['BLENDER_USER_'+k]=str(root/k)
    os.environ.update(TEMP=str(root),TMP=str(root))
    args=SimpleNamespace(name='SyncCheck',room=root/'room',link=root/'link.json',
                         blender=os.environ['BLENDER_BIN'],ai=True,manual_only=False,
                         out=root/'exports',recipe=None,open=False)
    r=live.Room(args)
    thread=threading.Thread(target=r.serve,daemon=True)
    thread.start()
    ctrl=args.room/'control.json'
    spin(lambda:ctrl.exists() and args.link.exists(),limit=180)
    chrome=next(p for p in (Path(os.environ['ProgramFiles'])/'Google/Chrome/Application/chrome.exe',
                            Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe') if p.is_file())
    profile=root/'browser'
    proc=subprocess.Popen([str(chrome),'--headless=new','--no-first-run','--no-default-browser-check',
            '--disable-background-networking','--disable-gpu','--remote-debugging-port=0','--window-size=1440,900',
            '--user-data-dir='+str(profile),'about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    host=None
    try:
        port=int(spin(lambda:(profile/'DevToolsActivePort').read_text().splitlines()[0],limit=25))
        host=f'http://127.0.0.1:{port}'
        def tabs():return [a for a in get(host+'/json') if a['type']=='page']
        tab=Tab(port,spin(lambda:next(iter(tabs()),None)))
        uri=live.load(ctrl)['url']
        tab.call('Page.navigate',{'url':uri})
        def ready():
            try:
                spin(lambda: r.status()['synced'] and not r.status()['editing'] and tab.js(
                    "typeof state!=='undefined'&&state?.ready&&!busy&&!view.ra&&!view.o.moving&&"
                    "$('face').dataset.drawnStamp===state.stamp&&!!view.meshes.Face"),limit=35)
            except TimeoutError:
                status=r.status()
                print({k:status[k] for k in ('screen','synced','view','dirty','editing','owner','warning')})
                print(tab.js("({ready:document.readyState, pending:document.getElementById('orbit')?.classList.contains('hx-view-pending'), message:document.querySelector('.hx-message')?.textContent})"))
                raise
        def call(action,**kw):
            payload=dict(name=action,arguments=dict(stamp=r.current_stamp,**kw))
            r.ai_request(payload)
        def image():
            box=tab.js("(()=>{const {x,y,width,height}=$('face').getBoundingClientRect();return {x,y,width,height,scale:1}})()")
            return tab.call('Page.captureScreenshot',{'format':'png','clip':box})['data']
        ready()
        assert tab.js("editor==='body'&&view.meshes.Body.v.length===17567*3")
        before=image()
        h0=tab.js('state.native.CustomizeHeight')
        # Delay the body independently of the other responses. The previous
        # image must not be acknowledged as a new model while it is in flight.
        tab.js("""{const raw=window.fetch;window.fetch=async(u,o)=>{
            const res=await raw(u,o);
            if(u==='/api'&&JSON.parse(o.body).op==='hx_body'&&!window.held){
              window.held=true;await new Promise(ok=>window.releaseBody=ok);
            }return res;};}""")
        call('huixiang_apply',values={},native={'CustomizeHeight':174,'CustomizeHead':65})
        spin(lambda:tab.js("!!window.releaseBody"))
        time.sleep(.7)
        assert r.status()['screen'] and not r.status()['synced']
        tab.js('releaseBody()')
        ready()
        assert tab.js("state.native.CustomizeHeight===174 && bodyData.stamp===state.stamp") and h0!=174
        assert before!=image()
        print('PASS whole body and displayed pixels changed after delayed geometry',flush=True)
        with patch.object(live.webbrowser,'open',return_value=True) as opened:
            assert r.control({'op':'open'})['reused']
            assert r.control({'op':'open'})['reused']
            time.sleep(2)
            assert not opened.called and len(tabs())==1
        ready()
        tab.js("$('faceMode').click()")
        spin(lambda:tab.js("editor==='face'&&!view.ra&&!view.o.moving"))
        ready()
        face0=tab.js("Array.from(view.meshes.Face.v)")
        pixels=image()
        # Chrome pauses RAF and throttles timers in an occluded page.
        other=newtab(host,'about:blank')
        spin(lambda:tab.js('document.hidden'))
        try:
            call('huixiang_apply',values={'cheek.lowerSweep':.18})
            spin(lambda:r.status()['synced'] and r.status()['hidden'],limit=35)
            with patch.object(live.webbrowser,'open',return_value=True) as opened:
                assert r.control({'op':'open'})['reused'] and not opened.called
        finally:
            other.stop()
        tab.call('Page.bringToFront')
        spin(lambda:not tab.js('document.hidden'))
        ready()
        assert tab.js("Array.from(view.meshes.Face.v)")!=face0 and pixels!=image()
        print('PASS face pixels and mesh, repeated open stays in current tab',flush=True)
        call('huixiang_lower_face',values={'lipWidth':.12},commit=True)
        ready()
        assert tab.js("location.pathname==='/portrait'&&!!state.recipe.lowerFace&&layerLocked()")
        assert len(tabs())==1
        tab.js("$('bodyMode').click()")
        spin(lambda:tab.js("editor==='body'&&bodyData.stamp===state.stamp"))
        ready()
        assert not tab.js("HXShared.writable()")
        frames=[e for e in map(json.loads,(args.room/'events.jsonl').read_text('utf8').splitlines())
                if e['status']=='displayed']
        assert {e['sequence'] for e in frames}==set(range(1,r.run+1))
        print('PASS protected face and whole body, confirmed frames',len(frames),flush=True)
        r.control({'op':'manual'})
        spin(lambda:r.status()['manualReady'])
        assert tab.js('HXShared.writable()')
        assert r.control({'op':'grant'})['owner']=='ai'
        ready()
        r.control({'op':'close'})
        thread.join(10)
        assert r.status()['closeAck'] and not thread.is_alive()
        print('PASS manual handoff and close ack')
    finally:
        if host:
            try:close_browser(host)
            except OSError:pass
        if thread.is_alive():
            r.http.shutdown()
            thread.join(5)
        try:proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=10)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='hx-qa-one-page-') as tmp:
        test(Path(tmp).resolve())
