"""Local browser UI for the two portrait editors."""
# R10b: direct source entry before any local product dependency import.
if __name__ == '__main__':
    from pathlib import Path as _Human53BootPath
    from runpy import run_path as _human53_boot_run_path
    _human53_boot_root = _Human53BootPath(__file__).resolve().parents[0]
    _human53_boot_run_path(str(_human53_boot_root / 'runtime_source_bootstrap.py'))['install'](_human53_boot_root)
    del _human53_boot_run_path, _Human53BootPath, _human53_boot_root
import argparse, json, secrets, threading, os, time
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,parse_qs
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parent
from atelier13.session import Portrait
from atelier13.http_api import dispatch
from portrait_view import surface
from contextlib import nullcontext
from manual_session import TabLifetime, Recovery
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--work',default=os.getenv('WHOLE53_WORK',str(ROOT.parent/'workspace')))
 p.add_argument('--port',type=int,default=0)
 p.add_argument('--blender',default=os.getenv('BLENDER_BIN','blender'))
 p.add_argument('--detail',action='store_true',help='Open the independent face detail view')
 p.add_argument('--tab-owned',action='store_true',help=argparse.SUPPRESS)
 p.add_argument('--open',action='store_true',help='Open the offline face workshop in your browser')
 a=p.parse_args()
 session=SimpleNamespace(work=Path(a.work).resolve(),blender=a.blender)
 portrait=Portrait(session)
 secret=secrets.token_urlsafe(24);lock=threading.RLock()
 life=TabLifetime() if a.tab_owned else None
 recovery=Recovery(session.work) if life else None
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass  # do not log local access tokens
  def allowed(self):
   host='127.0.0.1:'+str(self.server.server_port)
   if self.headers.get('Host')!=host:return False
   if self.headers.get('Origin') not in (None,'http://'+host):return False
   return True
  def output(self,code,payload,mime):
   self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(payload)))
   self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
   self.end_headers()
   try:self.wfile.write(payload)
   except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
  def jsonout(self,code,obj):self.output(code,json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8')
  def do_GET(self):
   x=urlparse(self.path);params=parse_qs(x.query)
   if not self.allowed() or params.get('token')!=[secret]:return self.jsonout(403,{'error':'local token required'})
   if life and x.path=='/tab':
    try:
     with life.hold(tab=True):
      self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Cache-Control','no-store');self.end_headers()
      self.connection.settimeout(3)
      while True:
       self.wfile.write(b'retry: 800\n: heartbeat\n\n');self.wfile.flush();time.sleep(1)
    except (OSError,ValueError):pass
    return
   if life and x.path in ('/manual-list','/manual-get'):
    try:return self.jsonout(200,recovery.entries() if x.path=='/manual-list' else recovery.get(params.get('id',[''])[0]))
    except (OSError,ValueError,KeyError):return self.jsonout(404,{'error':'找不到恢复副本。'})
   if life and x.path in ('/manual-tab.js','/manual-worker.js'):
    return self.output(200,(ROOT/'atelier13'/x.path[1:].replace('-','_')).read_bytes(),'text/javascript; charset=utf-8')
   if x.path=='/':x=x._replace(path='/portrait')
   if x.path=='/lower':
    raw=(ROOT/'atelier13/lower.html').read_text(encoding='utf8').replace('__LOCAL_TOKEN__',secret)
    if life:raw=raw.replace('<script>window.HXT=', '<script src="/manual-tab.js?token='+secret+'"></script><script>window.HXT=')
    return self.output(200,raw.encode(),'text/html; charset=utf-8')
   if x.path=='/portrait':
    raw=(ROOT/'atelier13/index.html').read_text(encoding='utf8').replace('__LOCAL_TOKEN__',secret)
    if life:raw=raw.replace('<script>window.HXT=', '<script src="/manual-tab.js?token='+secret+'"></script><script>window.HXT=')
    return self.output(200,raw.encode(),'text/html; charset=utf-8')
   if x.path=='/viewport_uv.json':return self.output(200,(ROOT/'atelier13/viewport_uv.json').read_bytes(),'application/json')
   if x.path in ('/portrait.js','/viewport.js','/orbit.js','/rim_dials.js','/portrait.css','/lower.js','/lower.css'):
    mime='text/css' if x.path.endswith('.css') else 'text/javascript'
    return self.output(200,(ROOT/'atelier13'/x.path[1:]).read_bytes(),mime+'; charset=utf-8')
   self.jsonout(404,{'error':'Not found'})
  def do_POST(self):
   x=urlparse(self.path)
   if life and self.allowed() and x.path=='/manual-draft' and parse_qs(x.query).get('token')==[secret]:
    try:
     with life.hold():
      n=int(self.headers.get('Content-Length','0'))
      if not 0<n<500000:raise ValueError('无效草稿长度。')
      recovery.draft(json.loads(self.rfile.read(n)))
      return self.jsonout(200,{'ok':True})
    except (OSError,ValueError,TypeError,KeyError) as e:return self.jsonout(400,{'error':str(e)})
   if not self.allowed() or self.path!='/api' or self.headers.get('Authorization')!='Bearer '+secret:return self.jsonout(403,{'error':'local token required'})
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<500000:return self.jsonout(400,{'error':'Request too large'})
   try:
    with life.hold() if life else nullcontext():
     r=json.loads(self.rfile.read(n));op=r.pop('op')
     with lock:
      old=portrait.generation
      if life and op=='hx_body':
       import numpy as np, hashlib
       stage=portrait._live(r['stamp'])['stage'];f=stage['path']/'points.npz'
       with f.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest()!=stage['report']['mesh_sha']:
         raise ValueError('全身缓存已发生变化。')
       with np.load(f,allow_pickle=False) as pts:
        data=dict(stamp=r['stamp'],v=np.round(pts['Body'],4).ravel().tolist(),t=pts['t_Body'].ravel().tolist())
      elif life and op=='hx_body_render':
       import base64
       if set(r)!={'stamp','yaw','size'}:raise ValueError('全身实拍参数错误。')
       image=portrait.render(r['stamp'],r['yaw'],r['size'],frame='full')
       data=dict(stamp=r['stamp'],image='data:image/png;base64,'+base64.b64encode(image.read_bytes()).decode('ascii'))
      elif op=='hx_surface':data=surface(portrait,r['stamp'])
      elif op.startswith('hx_'):data=dispatch(portrait,op,r)
      else:raise ValueError('未知操作')
      if recovery and portrait.generation!=old and (op!='hx_start' or r.get('native')):
       recovery.commit(portrait.current['stage']['recipe'])
     self.jsonout(200,{'ok':True,'data':data})
   except Exception as e:self.jsonout(400,{'ok':False,'error':str(e)})
 srv=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
 url='http://127.0.0.1:%d/portrait?token=%s'%(srv.server_port,secret)
 if a.detail:url=url.replace('/portrait?','/lower?')
 print('绘相   '+url,flush=True)
 # The launch deadline starts after all runtime initialisation has succeeded.
 stop=threading.Event();open_failed=threading.Event()
 def open_window():
  import webbrowser
  try:opened=webbrowser.open(url)
  except Exception:opened=False
  if not opened:
   open_failed.set();srv.shutdown()
 def watch():
  while not stop.wait(.25):
   if life.expired():
    srv.shutdown();return
 try:
  if life:threading.Thread(target=watch,daemon=True).start()
  if a.open:threading.Thread(target=open_window,daemon=True).start()
  srv.serve_forever(poll_interval=.2)
 except KeyboardInterrupt:pass
 finally:stop.set();srv.server_close()
 if open_failed.is_set():raise SystemExit('默认浏览器未能打开，请检查 Windows 默认浏览器设置后再双击启动。')
if __name__=='__main__':main()
