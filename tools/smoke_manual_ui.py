"""Windows integration smoke. Uses the real CMD, a temporary isolated headless Chromium
instead of the user's default browser, and never touches a production workspace.
Usage: python -X utf8 tools/smoke_manual_ui.py NEW_EMPTY_DIRECTORY
Requires Chrome/Edge, Python websockets (for Chromium's test driver), and normal UI dependencies.
"""
import json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit
from websockets.sync.client import connect

ROOT=Path(__file__).resolve().parents[1]
def spin(f, limit=80):
    start=time.monotonic()
    while time.monotonic()-start<limit:
        try:
            r=f()
            if r:return r
        except (OSError,ValueError,IndexError,ConnectionError):pass
        time.sleep(.16)
    raise TimeoutError(getattr(f,'__name__','test'))
def check(v,msg):
    if not v:raise AssertionError(msg)
def get(url):return json.load(urllib.request.urlopen(url,timeout=4))
def log(*s):print(*s,flush=True)

if '--browser' in sys.argv:
    chrome=next(p for p in (Path(os.environ['ProgramFiles'])/'Google/Chrome/Application/chrome.exe',Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe') if p.is_file())
    qa=Path(os.environ['HX_UI_QA'])
    with (qa/'chromium.log').open('ab')as file:
        proc=subprocess.Popen([str(chrome),'--headless=new','--disable-gpu','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=0','--user-data-dir='+str(qa/'profile'),sys.argv[-1]],stdout=file,stderr=file,creationflags=subprocess.CREATE_NO_WINDOW)
    (qa/'chrome.pid').write_text(str(proc.pid))
    sys.exit(0)

class Tab:
    def __init__(self,port,info):
        self.port=port;self.id=info['id'];self.socket=connect(info['webSocketDebuggerUrl'],origin=None,max_size=20000000)
        self.i=0;self.call('Page.enable')
    def call(self,method,params=None):
        self.i+=1
        self.socket.send(json.dumps(dict(id=self.i,method=method,params=params or {})))
        while True:
            m=json.loads(self.socket.recv(timeout=40))
            if m.get('method')=='Page.javascriptDialogOpening':
                # Close guard only inside the throwaway test browser.
                self.socket.send(json.dumps(dict(id=100000+self.i,method='Page.handleJavaScriptDialog',params=dict(accept=True))))
            if m.get('id')!=self.i:continue
            if 'error'in m:raise RuntimeError(m['error'])
            return m['result']
    def js(self,code):
        data=self.call('Runtime.evaluate',dict(expression=code,returnByValue=True,awaitPromise=True))
        if data.get('exceptionDetails'):raise ValueError(str(data['exceptionDetails'])[:400])
        return data['result'].get('value')
    def stop(self):
        urllib.request.urlopen(f'http://127.0.0.1:{self.port}/json/close/'+self.id,timeout=3).close()
        self.socket.close()
def start(qa,work):
    qa.mkdir(exist_ok=False)
    env=dict(os.environ,HX_UI_QA=str(qa),WHOLE53_WORK=str(work),HUIXIANG_EXPORT_ROOT=str(work/'export'),BROWSER=('python "'+Path(__file__).resolve().as_posix()+'" --browser %s'))
    env.pop('HUIXIANG_RIG_PROFILE',None)
    out=(qa/'launch.log').open('wb')
    p=subprocess.Popen(['cmd','/d','/c','call',str(ROOT/'启动绘相.cmd')],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    out.close()
    file=qa/'profile'/'DevToolsActivePort'
    port=int(spin(lambda:file.read_text().splitlines()[0]))
    host=f'http://127.0.0.1:{port}'
    info=spin(lambda:next((t for t in get(host+'/json') if t['type']=='page' and '/portrait?'in t['url']),None))
    return p,Tab(port,info),info['url'],host
def close_browser(host):
    # CDP scope is this unique QA profile only.
    with connect(get(host+'/json/version')['webSocketDebuggerUrl'])as w:
        w.send(json.dumps(dict(id=1,method='Browser.close')))
def ready(t,lower=False):
    spin(lambda:t.js("document.getElementById('status')?.textContent==='已固定起点' && !document.getElementById('open').disabled" if lower else "typeof state!=='undefined' && !!state?.ready && !busy"),150)
def newtab(host, url):
    req=urllib.request.Request(host+'/json/new?'+quote(url,safe=''),method='PUT')
    info=json.load(urllib.request.urlopen(req,timeout=4))
    return Tab(urlsplit(host).port,info)
def assert_closed(p,url,t):
    rc=p.wait(timeout=35)
    check(rc==0,'launcher returned '+str(rc))
    try:urllib.request.urlopen(url,timeout=1)
    except OSError:pass
    else:raise AssertionError('listener still open')
    elapsed=round(time.monotonic()-t,2)
    log('PASS launcher and listener stopped;',elapsed,'s after final close')
    return elapsed
if __name__=='__main__':
    qa=Path(sys.argv[1]).resolve();qa.mkdir(exist_ok=False)
    work=qa/'work'
    p,t,url,host=start(qa/'first',work)
    try:
        ready(t)
        check(t.js('state.health.bones')==89,'default is not 89')
        spin(lambda:t.js("editor==='body' && view.meshes.Body && document.querySelectorAll('#items [data-field]').length===29"))
        check(t.js("view.meshes.Body.v.length/3")>10000,'body geometry unavailable')
        for tab,count in [('bodyColor',5),('body',29)]:
            t.js("document.querySelector('[data-tab="+tab+"]').click()")
            check(t.js("document.querySelectorAll('#items [data-field]').length")==count,'body control distribution')
        # Body/natural face controls must share one draft and one real Blender Apply.
        t.js("let h=document.querySelector('[data-field=CustomizeHeight] input[type=range]');h.value=163;h.dispatchEvent(new Event('input'));document.getElementById('faceMode').click()")
        check(t.js("editor==='face' && native.CustomizeHeight===163 && delta()>0"),'body draft lost')
        t.js("document.querySelector('[data-tab=nativeFace]').click()")
        check(t.js("document.querySelectorAll('#items [data-field]').length") == 29,'native face distribution')
        eye=t.js("(()=>{const x=document.querySelector('[data-field=CustomizeEyeSize] input[type=range]');x.value=+x.value===+x.max?+x.value-3:+x.value+3;x.dispatchEvent(new Event('input'));return +x.value})()")
        t.js("document.getElementById('bodyMode').click();document.getElementById('apply').click()")
        spin(lambda:t.js("!busy && delta()===0 && bodyData?.stamp===state.stamp"),150)
        check(t.js("[state.native.CustomizeHeight,state.native.CustomizeEyeSize]")==[163,eye],'real native applications differ')
        # Existing native material renderer, framed as a whole body, not a new approximation.
        t.js("document.querySelector('[data-mode=paint]').click()")
        spin(lambda:t.js("!busy && mode==='paint' && document.getElementById('photo').naturalWidth>0"),150)
        check(t.js("bodyShots.size===1"),'no body material render')
        t.js("document.querySelector('[data-mode=gray]').click()")
        log('PASS actual CMD defaults to body, 29 body/5 skin controls, 29 native face controls, real shared Apply, native-material full-body render, 89 bones')
        t.call('Page.reload');ready(t);time.sleep(10);check(p.poll() is None,'reload killed UI')
        t.js("document.getElementById('faceMode').click();document.getElementById('specialDetail').click()");ready(t,True)
        t.js("(()=>{let s=document.getElementById('field_lipWidth');s.value=.1;s.dispatchEvent(new Event('input'));document.getElementById('toBody').click()})()")
        ready(t);check(t.js("editor")== 'body','detail did not return to body')
        t.js("document.getElementById('faceMode').click();document.getElementById('specialDetail').click()")
        spin(lambda:t.js("document.getElementById('field_lipWidth')?.value==='0.1' && !document.getElementById('commit').disabled"),150)
        t.js("document.getElementById('commit').click()")
        spin(lambda:t.js("document.getElementById('modeHint').innerText.includes('已应用保眼修形') && !document.getElementById('open').disabled"),150)
        t.js("document.getElementById('toBody').click()");ready(t)
        check(t.js("editor==='body' && layerLocked() && document.querySelector('#items input').disabled && document.querySelector('#apply').disabled"),'protected body is not read-only')
        t.js("document.getElementById('faceMode').click()")
        check(t.js("layerLocked() && document.querySelector('#items input').disabled && !document.querySelector('#specialFace').hidden"),'protected face is not viewable as read-only')
        t.js("document.getElementById('specialDetail').click()")
        spin(lambda:t.js("document.getElementById('modeHint')?.innerText.includes('已应用保眼修形') && !document.getElementById('open').disabled"))
        t.js("document.getElementById('reset').click();document.getElementById('commit').click()");ready(t,True)
        log('PASS protected layer draft across navigation and protected body/face read-only views; normal reset remains explicit')
        for w in (1440,1024,900,780,700,430):
            t.call('Emulation.setDeviceMetricsOverride',dict(width=w,height=820,deviceScaleFactor=1,mobile=False))
            check(t.js("(()=>[...document.querySelectorAll('header nav a,header nav strong,header button')].filter(e=>!e.hidden).every(e=>e.getBoundingClientRect().right<=innerWidth+1))()"),'lower mode header overflow')
        t.call('Emulation.clearDeviceMetricsOverride')
        t2=newtab(host,url);ready(t2);t.stop();time.sleep(12);check(p.poll() is None,'closing sibling stopped service')
        log('PASS reload, switch to detail, duplicate tab, close one and wait 12s')
        t2.js("document.getElementById('faceMode').click()")
        changed=t2.js("""(()=>{const s=document.querySelector('#items input[type=range]');const key=s.closest('[data-field]').dataset.field;s.value=0.32;s.dispatchEvent(new Event('input'));return [key,+s.value,delta()]})()""")
        check(changed[2]>0,'no editable draft');key,value=changed[:2]
        spin(lambda:list((work/'manual-recovery'/'human89').glob('*.json')))
        t0=time.monotonic();t2.stop();assert_closed(p,url,t0)
        first=[json.loads(f.read_text(encoding='utf8')) for f in (work/'manual-recovery'/'human89').glob('*.json')]
        check(any(x.get('draft',{}).get('values',{}).get(key)==value for x in first),'draft was not saved')
    finally:close_browser(host)
    p,t,url,host=start(qa/'second',work)
    try:
        ready(t)
        t.js("[...document.querySelectorAll('button')].find(b=>b.textContent==='恢复工作').click()")
        spin(lambda:t.js("!!document.querySelector('dialog[open] select')"))
        t.js("(()=>{let s=document.querySelector('dialog[open] select');s.value=[...s.options].find(o=>o.text.includes('综合定型')&&o.text.includes('未应用草稿')).value;[...document.querySelectorAll('dialog[open] button')].find(b=>b.textContent==='恢复所选').click()})()")
        spin(lambda:t.js("typeof draft!=='undefined' && draft["+json.dumps(key)+"]==="+str(value)+" && !busy"),150)
        log('PASS restarted CMD, recovered un-applied',key,value,'as editable draft')
        t.js("document.getElementById('discard').click();document.getElementById('faceMode').click();document.getElementById('specialDetail').click()");ready(t,True)
        t.js("""(()=>{let s=document.querySelector('#field_lipWidth');s.value=.15;s.dispatchEvent(new Event('input'))})()""")
        spin(lambda:any(json.loads(f.read_text(encoding='utf8')).get('draft',{}).get('values',{}).get('lipWidth')==.15 for f in (work/'manual-recovery'/'human89').glob('*.json')))
        t0=time.monotonic();t.stop();assert_closed(p,url,t0)
        log('PASS detail draft safely backed up separately')
    finally:close_browser(host)
    p,t,url,host=start(qa/'third',work)
    try:
        ready(t)
        t.js("[...document.querySelectorAll('button')].find(b=>b.textContent==='恢复工作').click()")
        spin(lambda:t.js("!!document.querySelector('dialog[open] select')"))
        t.js("""(()=>{let s=document.querySelector('dialog[open] select');s.value=[...s.options].find(o=>o.text.includes('保眼修脸')&&o.text.includes('未应用草稿')).value;[...document.querySelectorAll('dialog[open] button')].find(b=>b.textContent==='恢复所选').click()})()""")
        spin(lambda:t.js("document.getElementById('field_lipWidth')?.value==='0.15' && !document.getElementById('commit')?.disabled"),150)
        log('PASS recovered lower draft and actual slider')
        # Send an actual exact export (not a mocked busy flag), then close the last tab.
        t.js("document.getElementById('discard').click();document.getElementById('exactExport').click()")
        spin(lambda:t.js("document.getElementById('waitText')?.textContent==='原样导出已提交整身'"))
        time.sleep(.45);t0=time.monotonic();t.stop()
        rc=p.wait(timeout=160);check(rc==0,'failed to drain export')
        exports=list(work.rglob('export.json'));check(exports,'no exact export receipt')
        log('PASS exported and stopped after closing during real Blender export;',round(time.monotonic()-t0,2),'sec;',len(exports),'receipt(s)')
    finally:close_browser(host)
