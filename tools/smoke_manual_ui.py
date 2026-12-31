"""Windows integration smoke. Uses the real windowless VBS, a temporary isolated headless Chromium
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
    p=subprocess.Popen(['wscript.exe',str(ROOT/'启动绘相.vbs')],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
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
def set_slider(t,key,value):
    return t.js("(()=>{const x=document.querySelector('[data-field="+key+"] input[type=range]');x.value="+str(value)+";x.dispatchEvent(new Event('input'));return +x.value})()")
def choose(t,p):
    root=t.call('DOM.getDocument')['root']['nodeId']
    node=t.call('DOM.querySelector',dict(nodeId=root,selector='body > input[type=file]'))['nodeId']
    t.call('DOM.setFileInputFiles',dict(nodeId=node,files=[str(p)]))
def await_applied(t,expr='true'):
    spin(lambda:t.js("!autoPromise && delta()===0 && ("+expr+")"),180)
def drag_camera(t,button,mods=0,dx=60,dy=30):
    x,y=t.js("(()=>{let r=document.getElementById('face').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
    buttons=4 if button=='middle' else 1
    for typ,X,Y,buttons_ in [('mousePressed',x,y,buttons),('mouseMoved',x+dx,y+dy,buttons),('mouseReleased',x+dx,y+dy,0)]:
        t.call('Input.dispatchMouseEvent',dict(type=typ,x=X,y=Y,button=button,buttons=buttons_,clickCount=1,modifiers=mods))

if __name__=='__main__':
    qa=Path(sys.argv[1]).resolve();qa.mkdir(exist_ok=False);work=qa/'work'
    p,t,url,host=start(qa/'first',work)
    try:
        ready(t);spin(lambda:t.js("editor==='body' && mode==='live' && !!view.meshes.Body?.look"))
        check(t.js("state.health.bones===89 && view.meshes.Body.v.length/3===17567 && document.getElementById('apply').hidden"),'default body')
        log('PASS actual textured full-body default, hidden mandatory Apply, 89 bones')
        initial=t.js('[view.o.yaw,view.o.pitch,view.o.dx,view.o.dy,view.o.zoom]')
        drag_camera(t,'left');check(t.js('[view.o.yaw,view.o.pitch,view.o.dx,view.o.dy,view.o.zoom]')==initial,'left drag')
        drag_camera(t,'middle');r=t.js('[view.o.yaw,view.o.pitch,view.o.dx,view.o.dy,view.o.zoom]');check(r[0]!=0 and r[2:]==initial[2:],'middle orbit')
        drag_camera(t,'middle',8);z=t.js('[view.o.yaw,view.o.pitch,view.o.dx,view.o.dy,view.o.zoom]');check(z[:2]==r[:2] and z[2]!=r[2],'shift pan')
        drag_camera(t,'middle',2,0,-40);check(t.js('view.o.zoom')>z[4],'ctrl zoom')
        t.js("document.getElementById('resetView').click()");check(t.js('[view.o.yaw,view.o.pitch,view.o.dx,view.o.dy,view.o.zoom]')==initial,'reset')
        log('PASS Blender-style mouse')
        baseline=t.js('view.meshes.Body.v.slice(0,12)');clock=time.monotonic()
        set_slider(t,'CustomizeHeight',167)
        spin(lambda:t.js('nativeVisual && view.meshes.Body.v.slice(0,12).some((v,i)=>v!=='+json.dumps(baseline)+'[i])'),8)
        log('PASS native body actual vertex preview',round(time.monotonic()-clock,3),'s')
        spin(lambda:t.js('!!autoPromise'),8)
        shown=t.js('previewShown');clock=time.monotonic()
        set_slider(t,'CustomizeShoulder',66)
        spin(lambda:t.js('previewShown>'+str(shown)+' && !!autoPromise'),8)
        log('PASS preview while actual Blender rebuild runs',round(time.monotonic()-clock,3),'s')
        t.js("document.getElementById('faceMode').click();document.querySelector('[data-tab=nativeFace]').click()")
        set_slider(t,'CustomizeEyeSize',65)
        await_applied(t,'state.native.CustomizeHeight===167 && state.native.CustomizeShoulder===66 && state.native.CustomizeEyeSize===65')
        log('PASS latest full body and face auto-applied without clicks')
        t.js("document.getElementById('bodyMode').click();document.querySelector('[data-tab=bodyColor]').click()")
        spin(lambda:t.js('!!view.meshes.Body?.look'))
        tint=t.js('JSON.stringify(view.meshes.Body.look.faces[0].tint_srgb)')
        t.js("(()=>{let x=document.querySelector('[data-field=CustomIsSkinColorFree] input[type=checkbox]');if(!x.checked)x.click();let r=document.querySelector('[data-field=CustomizeSkinColorR] input[type=range]');r.value=+r.value>80?45:100;r.dispatchEvent(new Event('input'))})()")
        spin(lambda:t.js('nativeVisual && previewOrbit && JSON.stringify(view.meshes.Body.look.faces[0].tint_srgb)!=='+json.dumps(tint)),15)
        await_applied(t);log('PASS actual source texture color preview and auto-commit')
        downloads=qa/'downloads';downloads.mkdir();t.call('Page.setDownloadBehavior',dict(behavior='allow',downloadPath=str(downloads)))
        t.js("window.showSaveFilePicker=undefined;document.getElementById('save').click()")
        file=spin(lambda:next(iter(downloads.glob('*.json')),None),30)
        envelope=json.loads(file.read_text(encoding='utf8'));check(envelope['schema']=='huixiang.manual-file/1' and envelope['rigProfile']=='human89','downloaded envelope')
        t.js("window.showSaveFilePicker=async()=>({createWritable:async()=>({write:async s=>{window.qaWritten=s},close:async()=>{window.qaClosed=true}})});document.getElementById('save').click()")
        spin(lambda:t.js('window.qaClosed && !HXManual.unsaved()'),30)
        check(json.loads(t.js('window.qaWritten'))==envelope,'write differs')
        log('PASS actual JSON download and successful writer status')
        bad=qa/'partial.json';bad.write_text('{"native":{"CustomizeHeight":170}}')
        stamp=t.js('state.stamp');choose(t,bad)
        spin(lambda:t.js("!busy && document.getElementById('toast').innerText.includes('完整')"),30)
        check(t.js('state.stamp')==stamp,'bad file replaced model')
        legacy=qa/'legacy.hx.json';legacy.write_text(json.dumps(envelope['recipe'],ensure_ascii=False),encoding='utf8')
        choose(t,legacy);spin(lambda:t.js('!busy && state.stamp!=='+json.dumps(stamp)),180)
        check(t.js('state.recipe')==envelope['recipe'],'legacy import')
        stamp=t.js('state.stamp');choose(t,file);spin(lambda:t.js('!busy && state.stamp!=='+json.dumps(stamp)),180)
        check(t.js('state.recipe')==envelope['recipe'] and not t.js('HXManual.unsaved()'),'complete import')
        log('PASS actual file input, partial rejected, legacy and new recipe identical')
        t.call('Page.reload');ready(t)
        t.js("document.getElementById('faceMode').click();document.getElementById('specialDetail').click()");ready(t,True)
        t.js("(()=>{let x=document.getElementById('field_lipWidth');x.value=.1;x.dispatchEvent(new Event('input'))})()")
        spin(lambda:t.js("document.getElementById('status').innerText.includes('已应用') && document.getElementById('commit').hidden"),180)
        t.js("document.getElementById('toBody').click()");ready(t)
        check(t.js("layerLocked() && document.querySelector('#items input').disabled"),'protection')
        log('PASS lower automatic precise commit and retained protection')
        t2=newtab(host,url);ready(t2);t.stop();time.sleep(12)
        check(p.poll() is None,'closing one tab stopped service')
        t2.js("document.getElementById('faceMode').click();document.getElementById('specialDetail').click()")
        spin(lambda:t2.js("document.getElementById('status')?.innerText.includes('已应用')"))
        t2.js("document.getElementById('reset').click()");ready(t2,True)
        t2.js("document.getElementById('toBody').click()");ready(t2)
        set_slider(t2,'CustomizeHeight',172);spin(lambda:t2.js('!!autoPromise'),12)
        t0=time.monotonic();t2.stop();check(p.wait(timeout=160)==0,'did not drain auto-apply')
        log('PASS last tab closes during Blender auto-apply',round(time.monotonic()-t0,2),'s')
    finally:close_browser(host)
    p,t,url,host=start(qa/'second',work)
    try:
        ready(t);spin(lambda:t.js("!!document.getElementById('recoveryOffer')"))
        t.js("[...document.querySelectorAll('#recoveryOffer button')].find(b=>b.textContent==='继续上次工作').click()")
        spin(lambda:t.js("typeof state!=='undefined' && state?.ready && !busy && state.native.CustomizeHeight===172"),180)
        log('PASS reopened unsaved model from recovery, without global recovery toolbar')
        set_slider(t,'CustomizeHeight',173)
        t.js("document.getElementById('export').click()")
        spin(lambda:t.js("document.getElementById('fitDialog').open && !autoPromise && state.native.CustomizeHeight===173"),180)
        t.js("document.getElementById('fitMode').value='exact';document.getElementById('fitMode').dispatchEvent(new Event('change'))")
        spin(lambda:t.js("!document.getElementById('sendFit').disabled"))
        t.js("document.getElementById('sendFit').click()")
        spin(lambda:t.js('busy'),10);t0=time.monotonic();t.stop()
        check(p.wait(timeout=160)==0,'failed to drain export')
        check(list(work.rglob('export.json')),'no exact export receipt')
        log('PASS export waited latest auto-commit, then completed during close',round(time.monotonic()-t0,2),'s')
    finally:close_browser(host)
