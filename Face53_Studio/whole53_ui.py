"""Local browser UI for the two portrait editors."""
# R10b: direct source entry before any local product dependency import.
if __name__ == '__main__':
    from pathlib import Path as _Human53BootPath
    from runpy import run_path as _human53_boot_run_path
    _human53_boot_root = _Human53BootPath(__file__).resolve().parents[0]
    _human53_boot_run_path(str(_human53_boot_root / 'runtime_source_bootstrap.py'))['install'](_human53_boot_root)
    del _human53_boot_run_path, _Human53BootPath, _human53_boot_root
import argparse, json, secrets, threading, os, signal
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,parse_qs
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parent
from atelier13.session import Portrait
from atelier13.http_api import dispatch
from portrait_view import surface
import base64
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--work',default=os.getenv('WHOLE53_WORK',str(ROOT.parent/'workspace')))
 p.add_argument('--port',type=int,default=0)
 p.add_argument('--blender',default=os.getenv('BLENDER_BIN','blender'))
 p.add_argument('--detail',action='store_true',help='Open the independent face detail view')
 p.add_argument('--open',action='store_true',help='Open the offline face workshop in your browser')
 a=p.parse_args()
 session=SimpleNamespace(work=Path(a.work).resolve(),blender=a.blender)
 portrait=Portrait(session)
 secret=secrets.token_urlsafe(24);pics={};lock=threading.RLock()
 class Handler(BaseHTTPRequestHandler):
  def allowed(self):
   host='127.0.0.1:'+str(self.server.server_port)
   if self.headers.get('Host')!=host:return False
   if self.headers.get('Origin') not in (None,'http://'+host):return False
   return True
  def output(self,code,payload,mime):
   self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(payload)))
   self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
   self.end_headers();self.wfile.write(payload)
  def jsonout(self,code,obj):self.output(code,json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8')
  def do_GET(self):
   x=urlparse(self.path);params=parse_qs(x.query)
   if not self.allowed() or params.get('token')!=[secret]:return self.jsonout(403,{'error':'local token required'})
   if x.path=='/':x=x._replace(path='/portrait')
   if x.path=='/lower':
    raw=(ROOT/'atelier13/lower.html').read_text(encoding='utf8').replace('__LOCAL_TOKEN__',secret)
    return self.output(200,raw.encode(),'text/html; charset=utf-8')
   if x.path=='/portrait':
    raw=(ROOT/'atelier13/index.html').read_text(encoding='utf8').replace('__LOCAL_TOKEN__',secret)
    return self.output(200,raw.encode(),'text/html; charset=utf-8')
   if x.path=='/viewport_uv.json':return self.output(200,(ROOT/'atelier13/viewport_uv.json').read_bytes(),'application/json')
   if x.path in ('/portrait.js','/viewport.js','/orbit.js','/rim_dials.js','/portrait.css','/lower.js','/lower.css'):
    mime='text/css' if x.path.endswith('.css') else 'text/javascript'
    return self.output(200,(ROOT/'atelier13'/x.path[1:]).read_bytes(),mime+'; charset=utf-8')
   self.jsonout(404,{'error':'Not found'})
  def do_POST(self):
   if not self.allowed() or self.path!='/api' or self.headers.get('Authorization')!='Bearer '+secret:return self.jsonout(403,{'error':'local token required'})
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<500000:return self.jsonout(400,{'error':'Request too large'})
   try:
    r=json.loads(self.rfile.read(n));op=r.pop('op')
    with lock:
     if op=='hx_surface':data=surface(portrait,r['stamp'])
     elif op.startswith('hx_'):data=dispatch(portrait,op,r)
     else:raise ValueError('未知操作')
    self.jsonout(200,{'ok':True,'data':data})
   except Exception as e:self.jsonout(400,{'ok':False,'error':str(e)})
 srv=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
 url='http://127.0.0.1:%d/portrait?token=%s'%(srv.server_port,secret)
 if a.detail:url=url.replace('/portrait?','/lower?')
 print('绘相   '+url,flush=True)
 if a.open:
  import webbrowser
  webbrowser.open(url)
 try:srv.serve_forever()
 except KeyboardInterrupt:pass
 finally:srv.server_close()
if __name__=='__main__':main()
