# SPDX-License-Identifier: GPL-3.0-or-later
"""A local UI and an stdio gateway sharing one HUIXIANG Portrait. No second solver."""
import sys,os,site,runpy,json,time,threading,argparse,secrets,hashlib,asyncio,base64,webbrowser,subprocess
import http.client,contextlib,traceback,stat
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit,parse_qs
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
ROOT=Path(__file__).resolve().parent
STUDIO=ROOT/'Face53_Studio'
EDITOR=STUDIO/'atelier13'
HERE=ROOT/'shared'
def get(p):return Path(p).read_text('utf-8-sig')
def load(p):return json.loads(get(p))
def enc(d):return json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
def write(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name('.'+p.name+'.'+secrets.token_hex(4))
    tmp.write_bytes(enc(obj)+b'\n');os.replace(tmp,p)
def check(cond,msg):
    if not cond:raise ValueError(msg)
def require_no_link(p):
    x=Path(p).absolute()
    for y in (x,*x.parents):
        if y.is_symlink()or (y.exists()and (getattr(y.lstat(),'st_file_attributes',0)&0x400)):raise ValueError('不能经过目录链接 '+str(y))
    return x.resolve()
def bootstrap(work,blender):
    for k,v in dict(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',WHOLE53_WORK=str(work)).items():os.environ[k]=v
    sys.dont_write_bytecode=True
    if blender:os.environ['BLENDER_BIN']=str(Path(blender).resolve(strict=True))
    os.environ['BLENDER_BIN']=runpy.run_path(str(ROOT/'start.py'))['blender']()
    os.environ['FACE53_BLENDER_LOCAL_LIBS']=str(ROOT/'local-packages/blender-win-py313')
    site.addsitedir(str(ROOT/'local-packages/mcp-win-py314'))
    sys.path.insert(0,str(STUDIO))
    runpy.run_path(str(STUDIO/'runtime_source_bootstrap.py'))['install'](STUDIO)
    from atelier13.named_export import checkname
    from atelier13.tools import install
    from mcp.server.fastmcp import FastMCP
    app=FastMCP('huixiang-live-13.5')
    session=SimpleNamespace(work=work,blender=os.environ['BLENDER_BIN'])
    scene=install(app,session)
    return app,scene,checkname
def admin(credentials,verb,**opts):
    d=load(credentials);c=http.client.HTTPConnection('127.0.0.1',int(d['port']),timeout=720)
    try:
        c.request('POST','/control',enc(dict(op=verb,**opts)),headers={'Authorization':'Bearer '+d['admin'],'Content-Type':'application/json'})
        resp=c.getresponse();obj=json.loads(resp.read())
        check(obj.get('ok'),obj.get('error','控制请求失败'));return obj['data']
    finally:c.close()
@contextlib.contextmanager
def lock_room(folder):
    # On Windows a process-scoped byte lock releases on exit, including an abrupt interruption.
    if os.name!='nt':
        import fcntl
        with (folder/'host.lock').open('a+b') as f:
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('这个工位已有运行中的绘相。请重连原会话。')
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)
        return
    import msvcrt
    with (folder/'host.lock').open('a+b')as f:
        if not f.tell():f.write(b'0');f.flush()
        f.seek(0)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise ValueError('这个工位已有运行中的绘相。请重连原会话。')
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
def params(status):
    if not status.get('ready'):return {}
    recipe=status['recipe']; values={}
    for area,m in [('native',status.get('native',{})),('face',recipe.get('values',{})),('lower',recipe.get('lowerFace',{}).get('values',{})),('lash',recipe.get('lashGuide',{}))]:
        for k,v in m.items():
            if isinstance(v,(float,int,str)):values[(area,k)]=v
            elif area=='lash' and k=='eyes' and isinstance(v,dict):
                for eye,config in v.items():
                    for field,value in config.items():
                        if field=='tufts':
                            for i,tuft in enumerate(value):
                                values[(area,f'{eye}.tufts.{i}')]=','.join(str(tuft[a]) for a in sorted(tuft))
                        else:values[(area,eye+'.'+field)]=str(value) if isinstance(value,list) else value
    return values
def delta(old,new):
    a,b=params(old),params(new)
    return [dict(zone=k[0],key=k[1],before=a.get(k,0),after=b.get(k,0)) for k in sorted(a.keys()|b.keys()) if a.get(k,0)!=b.get(k,0)]
def primitive(req):
    # Only show the requested fields, the authoritative changes are obtained separately after solves.
    out=[]
    for area,m in [('native',req.get('native')),('face',req.get('values')),('lash',req.get('lashes'))]:
        if isinstance(m,dict):
            out.extend(dict(zone=area,key=k,after=v)for k,v in m.items()if isinstance(v,(int,float,bool,str)))
    lash=req.get('lashes')
    if isinstance(lash,dict) and ('edit' in lash or 'eyes' in lash):
        out.append(dict(zone='lash',key='眼侧控制点',after=req.get('side','both')))
    if isinstance(req.get('edges'),dict):
        for e,data in req['edges'].items():
            if isinstance(data,dict):out.extend(dict(zone='rim',key=e+'.'+k,after=v)for k,v in data.items()if isinstance(v,(float,int)))
    return out[:96]
class Room:
    def __init__(self,a):
        self.a=a;self.folder=a.room;self.folder.mkdir(parents=True,exist_ok=True)
        self.ui=secrets.token_urlsafe(32);self.admin=secrets.token_urlsafe(32);self.bridge=secrets.token_urlsafe(32)
        self.sid=secrets.token_hex(8);self.gate=threading.Lock();self.info=threading.Condition(threading.RLock())
        self.owner='ai' if a.ai else 'manual';self.owner_epoch=1;self.run=0
        self.manual_only=bool(getattr(a,'manual_only',False))
        self.page_epoch=0;self.page_writable=False;self.ended=threading.Event()
        self.opening_until=0.;self.refresh=0;self.last_draw=None;self.view=None;self.hidden=False
        self.page='';self.last=0;self.dirty=True;self.editing=True;self.current_stamp=None;self.shown=None;self.ready=False
        self.work='';self.demand=[];self.change=[];self.log=[];self.warn='';self.grant='';self.grant_error='';self.fault=''
        self.server,self.p,valid=bootstrap(a.room/'engine',a.blender);self.name=valid(a.name)
        os.environ['HUIXIANG_EXPORT_ROOT']=str(a.out)
        self.tools=[t.model_dump(mode='json',by_alias=True,exclude_none=True)for t in asyncio.run(self.server.list_tools())]
        self.available={t['name']:set(t['inputSchema']['properties'])for t in self.tools}
        for t in self.tools:t['inputSchema']['additionalProperties']=False
        self.tools.append(dict(name='huixiang_live',description='Read editor ownership, screen acknowledgement and the most recent applied fields. No mutation.',inputSchema={'type':'object','properties':{},'additionalProperties':False}))
        self.mutate={'huixiang_start','huixiang_apply','huixiang_save','huixiang_import','huixiang_load','huixiang_blend','huixiang_export','huixiang_lash_source'}
        self.conditional={'huixiang_finish','huixiang_style','huixiang_lower_face','huixiang_rim'}
    def boot(self):
        if self.a.recipe:self.p.import_recipe(load(self.a.recipe))
        elif (self.folder/'latest.hx.json').is_file():self.p.import_recipe(load(self.folder/'latest.hx.json'))
        else:self.p.start('Base')
        self.store({},'init','Base')
    def store(self,old,source,name):
        now=self.p.status();actual=delta(old,now) if old else []
        if now.get('ready'):
            write(self.folder/'latest.hx.json',now['recipe'])
            write(self.folder/'commits'/(now['stamp']+'.hx.json'),now['recipe'])
        with self.info:
            self.current_stamp=now['stamp'];self.change=actual;self.run+=1
            self.event(source,name,'committed',stamp=now['stamp'],changes=actual)
            self.warn='';self.info.notify_all()
    def event(self,source,name,state,**fields):
        with self.info:
            item=dict(at=time.strftime('%Y-%m-%d %H:%M:%S'),source=source,action=name,status=state,sequence=self.run,**fields)
            with(self.folder/'events.jsonl').open('ab')as out:out.write(enc(item)+b'\n')
            self.log=(self.log+[item])[-5:]
    def fresh(self):return bool(self.page) and time.monotonic()-self.last<=15
    def open_page(self):
        # A delayed pulse does not prove that a tab closed. Refresh the registered
        # page instead of invalidating its page key by navigating a second tab.
        with self.info:
            now=time.monotonic()
            check(self.owner!='closed','工位已结束。')
            if (self.page and now-self.last<90) or now<self.opening_until:
                self.refresh+=1
                self.info.notify_all()
                return dict(self.status(),reused=True)
            check(not self.page or self.owner=='ai' or not(self.dirty or self.editing),
                  '手动页面可能仍有草稿，先回到原页面确认。')
            self.opening_until=now+30
        try:
            check(webbrowser.open(self.url()),'未能打开绘相页面。')
        except Exception:
            with self.info:self.opening_until=0.
            raise
        return dict(self.status(),reused=False)
    def status(self):
        with self.info:
            return dict(id=self.sid,character=self.name,owner=self.owner,epoch=self.owner_epoch,stamp=self.current_stamp,visibleStamp=self.shown,
                refresh=self.refresh,view=self.view,hidden=self.hidden,
                screen=self.fresh(),synced=self.fresh()and self.current_stamp==self.shown and self.ready,dirty=self.dirty,editing=self.editing,
                busy=self.work,requested=self.demand,sequence=self.run,changes=self.change,history=self.log,warning=self.warn,grant=self.grant,
                manualOnly=self.manual_only,manualReady=bool(self.owner=='manual' and self.fresh() and self.ready
                and self.shown==self.current_stamp and self.page_epoch==self.owner_epoch and self.page_writable and not self.grant),
                closeAck=self.ended.is_set(),detail=bool(self.p.current and self.p.current['stage']['recipe'].get('lowerFace')))
    def heartbeat(self,req):
        with self.info:
            page=req.get('page');check(isinstance(page,str) and 8<=len(page)<=64,'页面标记缺失')
            if req.get('leaving'):
                # A late pagehide from a replaced tab must not release the new page.
                if self.page==page and req.get('pageKey')==self.current_page_key and self.owner!='closed':
                    self.last=0.;self.ready=False;self.opening_until=0.
                    self.page='';self.current_page_key='';self.shown=None
                    self.info.notify_all()
                return self.status()
            # One connected tab can be the manual writer. A replaced tab cannot take over by sending an edit.
            if self.page!=page:
                if not req.get('attach') and self.fresh():return dict(self.status(),other=True)
                check(req.get('pageKey')==self.current_page_key,'请回到最近打开的绘相页面。')
                self.page=page;self.shown=None;self.ready=False
            check(req.get('pageKey')==self.current_page_key,'此页已退出。')
            if self.owner=='closed':
                if req.get('ended') and req.get('epoch')==self.owner_epoch:self.ended.set()
                return self.status()
            self.last=time.monotonic();self.shown=req.get('stamp');self.ready=bool(req.get('ready'))
            self.opening_until=0.
            self.page_epoch=req.get('epoch',0);self.page_writable=req.get('writable') is True
            self.view=req.get('view') if req.get('view') in ('body','face','detail') else None
            self.hidden=req.get('hidden') is True
            if self.shown==self.current_stamp and self.ready and self.last_draw!=self.shown:
                self.last_draw=self.shown
                self.event('ui','frame','displayed',stamp=self.shown,view=self.view,hidden=self.hidden)
            self.dirty=bool(req.get('dirty',True));self.editing=bool(req.get('editing',True))
            if self.grant and req.get('answer')==self.grant:
                if not self.ready or self.dirty or self.editing or self.current_stamp!=self.shown:
                    self.grant_error='界面还有未应用草稿、对话框或未同步的提交。先应用或撤销，再交权。'
                else:
                    self.owner='ai';self.owner_epoch+=1;self.event('lead','grant','ai')
                self.grant='';self.info.notify_all()
            self.info.notify_all()
            # The browser awaits an interruptible response instead of a throttled
            # background timer. Non-browser callers keep their immediate replies.
            if (req.get('watch') and not req.get('attach') and req.get('refresh')==self.refresh
                    and req.get('epoch')==self.owner_epoch and not self.grant):
                def cursor():
                    return (self.current_stamp,self.owner_epoch,self.work,self.grant,self.refresh,self.current_page_key)
                previous=cursor()
                delay=.18 if self.work or not self.ready or self.current_stamp!=self.shown else 1.3
                self.info.wait_for(lambda:cursor()!=previous,timeout=delay)
            return self.status()
    def finish(self):
        # Keep the server alive just long enough for this tab to acknowledge its terminal display.
        with self.info:
            check(self.owner!='closed','工位已结束。')
            check(not self.grant and not self.work,'等待提交或交接完成。')
            check(not self.page or (not self.dirty and not self.editing),'请先应用或撤销草稿，并等待当前操作完成。')
            self.owner='closed';self.owner_epoch+=1
            self.event('lead','close','closed')
            self.info.notify_all()
        def shutdown():
            if self.page:self.ended.wait(4)
            self.http.shutdown()
        threading.Thread(target=shutdown,daemon=True).start()
        return self.status()
    def control(self,req):
        op=req.get('op')
        if op=='status':return self.status()
        check(op in ('grant','manual','close','open'),'无法识别的主控操作')
        check(self.owner!='closed','工位已结束。')
        check(op!='grant' or not self.manual_only,'独立手动副本不可交给 AI。')
        if op=='open':return self.open_page()
        check(self.gate.acquire(blocking=False),'当前提交仍在处理，等回读完成后再交接。')
        try:
            with self.info:
                if op=='grant' and self.owner!='ai':
                    check(self.fresh(),'需要先打开当前绘相页面。')
                    self.grant_error='';self.grant=secrets.token_hex(8)
                    self.info.wait_for(lambda:not self.grant,timeout=9)
                    self.grant=''
                    check(self.owner=='ai',self.grant_error or '页面未确认接管，控制权仍归手动。')
                elif op=='manual' and self.owner!='manual':
                    check(not self.grant,'交接未完成')
                    self.owner='manual';self.owner_epoch+=1;self.demand=[]
                    self.event('lead','release','manual')
                elif op=='close':
                    return self.finish()
            return self.status()
        finally:self.gate.release()
    def url(self):
        return 'http://127.0.0.1:'+str(self.http.server_port)+'/portrait?token='+self.ui
    def ai_request(self,req):
        from atelier13.workshop_io import validate
        name=req['name'];args=req.get('arguments',{})
        if name=='huixiang_live':
            check(args=={},'此方法无参数。')
            d=self.status();return dict(content=[dict(type='text',text=enc(d).decode())],structuredContent=d)
        check(name in self.available and isinstance(args,dict) and not(set(args)-self.available[name]),'未知的工具或参数。')
        validate(name,args)
        editing=name in self.mutate or (name in self.conditional and args.get('commit',False))
        if name=='huixiang_export':
            check(args.get('name',self.name)==self.name,'本工位只能导出当前角色。')
            check(args.get('purpose')=='exact','本流程只允许原样导出。请先预演并单独提交定稿。')
            args['name']=self.name
        if editing:
            # No lost updates across a manual hand-off. Even non-stamped operations compare the last screen acknowledgement.
            with self.info:
                check(self.owner=='ai' and not self.grant,'当前由人工操作，AI 不可写入。')
                check(self.fresh(),'没有打开绘相窗口或连接已中断。')
                self.info.wait_for(lambda:self.shown==self.current_stamp and self.ready or self.owner!='ai',timeout=9)
                check(self.fresh() and self.ready and self.shown==self.current_stamp and self.owner=='ai','等待浏览器显示上一次提交。请读 huixiang_live。')
                check(not self.dirty,'界面有未应用草稿。')
                epoch=self.owner_epoch
        check(self.gate.acquire(timeout=40),'引擎仍忙，请先查 huixiang_live。')
        try:
            with self.info:
                if editing:
                    check(self.owner=='ai' and epoch==self.owner_epoch and self.shown==self.current_stamp and self.fresh(),'控制权或屏幕已更新，停止写入。')
                    if 'stamp'in args:check(args['stamp']==self.current_stamp,'提交已过期，必须重新读取。')
                self.work=name
                self.demand=primitive(args) if editing or name in self.conditional or name=='huixiang_draft' else []
                if name=='huixiang_lower_face':
                    for x in self.demand:x['zone']='lower'
                self.event('ai',name,'executing',fields=[v['key']for v in self.demand])
                self.info.notify_all()
            old=self.p.status()
            try:
                result=asyncio.run(self.server.call_tool(name,args))
            except Exception as ex:
                self.warn=str(ex)[:230];self.event('ai',name,'rejected',error=self.warn);raise
            finally:
                if self.p.generation!=old['stamp']:
                    self.store(old,'ai',name)
            if self.p.generation==old['stamp']:self.event('ai',name,'read' if not editing else 'done')
            output={}
            if isinstance(result,tuple):
                result,structured=result
                output['structuredContent']=structured
            if isinstance(result,dict):
                output['structuredContent']=result
                result=[dict(type='text',text=enc(result).decode())]
            output['content']=[r.model_dump(mode='json',exclude_none=True,by_alias=True)if hasattr(r,'model_dump')else r for r in result]
            return output
        finally:
            with self.info:self.work='';self.demand=[];self.info.notify_all()
            self.gate.release()
    def web_request(self,op,req,headers):
        data_reads={'hx_state','hx_lower_state','hx_surface','hx_review','hx_trial','hx_body','hx_rim_target','hx_draft','hx_render'}
        change=op not in data_reads and not(op in ('hx_lower','hx_finish') and req.get('commit',False)is False)
        def guard():
            check(self.owner=='manual' and not self.grant,'AI 操作中。当前页面只读。')
            check(headers.get('X-HX-Page')==self.page and headers.get('X-HX-Key')==self.current_page_key,'不是正在使用的窗口。')
            check(headers.get('X-HX-Epoch')==str(self.owner_epoch),'控制权已变更，请等待同步。')
        if change:
            with self.info:guard()
        if op=='hx_end_manual':
            check(self.manual_only,'当前制作会话由主控关闭。')
            check(self.gate.acquire(blocking=False),'提交仍在处理。')
            try:
                with self.info:
                    guard()
                    check(req.get('stamp')==self.current_stamp and self.ready,'请先同步到当前版本。')
                    return self.finish()
            finally:self.gate.release()
        from atelier13.http_api import dispatch
        from portrait_view import body_geometry, committed_surface
        if op=='hx_export':
            req['name']=self.name
            check(req.get('purpose')=='exact','先在画面中应用调整才能原样导出。')
        with self.gate:
            if change:
                with self.info:guard();self.work=op
            try:
                if op=='hx_surface':return committed_surface(self.p,req)
                if op=='hx_body':return body_geometry(self.p,req['stamp'])
                old=self.p.status()if change else None
                try:
                    if op=='hx_manual_import':
                        check(req.get('stamp')==self.current_stamp,'提交已变化，请重新选择 JSON。')
                        from atelier13.manual_recipe import loads
                        self.p.import_recipe(loads(req.get('text')))
                        return self.p.status(mesh=True)
                    return dispatch(self.p,op,req)
                finally:
                    if change:
                        if self.p.generation!=old['stamp']:self.store(old,'manual',op)
                        else:self.event('manual',op,'done')
            finally:
                if change:
                    with self.info:self.work=''
    def serve(self):
        room=self
        class Http(ThreadingHTTPServer):
            daemon_threads=True
            allow_reuse_address=False
        class Local(BaseHTTPRequestHandler):
            def log_message(self,*_):pass
            def allowed(self):
                host='127.0.0.1:'+str(self.server.server_port)
                return self.headers.get('Host')==host and self.headers.get('Origin')in (None,'http://'+host) and self.headers.get('Sec-Fetch-Site')in (None,'same-origin','none')
            def send(self,status,data,mime='application/json; charset=utf-8'):
                buf=data if isinstance(data,bytes)else enc(data)
                self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(buf)))
                self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer')
                self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY')
                self.end_headers()
                try:self.wfile.write(buf)
                except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
            def do_GET(self):
                x=urlsplit(self.path)
                if not self.allowed() or parse_qs(x.query).get('token')!=[room.ui]:return self.send(403,{'error':'local only'})
                if x.path in ('/portrait','/lower'):
                    if room.fresh()and room.owner=='manual'and room.dirty:return self.send(409,{'error':'请回到原窗口处理草稿。'})
                    pagekey=secrets.token_hex(16)
                    with room.info:room.current_page_key=pagekey;room.ready=False
                    lower=x.path=='/lower'; js='lower.js'if lower else 'portrait.js'
                    html=get(EDITOR/('lower.html'if lower else'index.html'))
                    html=html.replace('</head>','<link rel="stylesheet" href="/live.css?token=__LOCAL_TOKEN__"></head>')
                    html=html.replace('<body>','<body inert>')
                    html=html.replace('<script src="/'+js,'<script>window.HXPageKey="'+pagekey+'"</script><script src="/live.js?token=__LOCAL_TOKEN__"></script><script src="/'+js)
                    if not lower:
                        html=html.replace('</body>','<script src="/portrait-hook.js?token=__LOCAL_TOKEN__"></script></body>')
                    html=html.replace('导出 FBX','导出素体').replace('__LOCAL_TOKEN__',room.ui)
                    return self.send(200,html.encode(),'text/html; charset=utf-8')
                name=x.path[1:]
                if name in ('viewport_uv.json','portrait.js','lower.js','orbit.js','viewport.js','portrait.css','lower.css','rim_dials.js','lash_studio.js'):
                    loc=EDITOR/name
                elif name in ('live.js','live.css','portrait-hook.js'):loc=HERE/name
                else:return self.send(404,{'error':'Not found'})
                mime={'.js':'text/javascript','.css':'text/css','.json':'application/json'}[loc.suffix]+'; charset=utf-8'
                body=loc.read_bytes()
                if name=='lower.js':
                    t=body.decode();pos=t.rfind('})();')
                    if pos<0:return self.send(500,{'error':'下庭界面版本不一致。'})
                    body=(t[:pos]+'\n'+get(HERE/'lower-hook.js')+'\n'+t[pos:]).encode()
                self.send(200,body,mime)
            def do_POST(self):
                path=self.path
                need={'/api':room.ui,'/pulse':room.ui,'/control':room.admin,'/tools':room.bridge,'/call':room.bridge}.get(path)
                if not need or not self.allowed() or not secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+need):
                    return self.send(403,dict(ok=False,error='local credentials required'))
                try:
                    size=int(self.headers.get('Content-Length','0'));check(0<size<2000000,'请求长度无效。')
                    req=json.loads(self.rfile.read(size));check(isinstance(req,dict),'需要参数对象')
                    if path=='/pulse':res=room.heartbeat(req)
                    elif path=='/tools':res=room.tools
                    elif path=='/control':res=room.control(req)
                    elif path=='/call':res=room.ai_request(req)
                    else:res=room.web_request(req.pop('op'),req,self.headers)
                    self.send(200,dict(ok=True,data=res))
                except Exception as ex:
                    self.send(409 if isinstance(ex,ValueError)else 400,dict(ok=False,error=str(ex)[:1400]))
        self.http=Http(('127.0.0.1',0),Local)
        self.current_page_key=''
        self.boot()
        d=dict(id=self.sid,port=self.http.server_port,pid=os.getpid(),name=self.name)
        write(self.a.room/'control.json',dict(**d,admin=self.admin,url=self.url()))
        write(self.a.link,dict(**d,access=self.bridge))
        print('绘相联机工位已就绪',self.name,self.sid,flush=True)
        if self.a.open:
            try:self.open_page()
            except (OSError,ValueError) as exc:
                self.warn='浏览器启动失败，请重开本工位。'+str(exc)[:120]
        try:self.http.serve_forever(poll_interval=.18)
        finally:
            self.http.server_close()
            write(self.a.room/'control.json',dict(**d,closed=True,closeAck=self.ended.is_set()))
            if self.a.link.is_file() and load(self.a.link).get('id')==self.sid:write(self.a.link,dict(**d,closed=True))
def cli():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=['host','status','grant','manual','open','close'])
    cli.add_argument('--room',type=Path,required=True);cli.add_argument('--link',type=Path)
    cli.add_argument('--name');cli.add_argument('--out',type=Path);cli.add_argument('--blender',type=Path)
    cli.add_argument('--recipe',type=Path);cli.add_argument('--open',action='store_true');cli.add_argument('--ai',action='store_true')
    cli.add_argument('--manual-only',action='store_true',help='Private working copy. Cannot grant AI control.')
    a=cli.parse_args();a.room=require_no_link(a.room)
    check(not(a.ai and a.manual_only),'独立手调与 AI 联机互斥。')
    if a.action!='host':
        print(enc(admin(a.room/'control.json',a.action)).decode());return
    check(a.name and a.link and a.out,'请指定 --name --link --out')
    a.out=require_no_link(a.out);a.link=require_no_link(a.link)
    check(a.link!=a.room/'control.json','连接文件与管理凭证必须分别保存。')
    a.room.mkdir(parents=True,exist_ok=True)
    with lock_room(a.room):Room(a).serve()
if __name__=='__main__':cli()
