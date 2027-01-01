"""Exercise the real tab-owned editor in an isolated work directory and temporary browser profile."""
import os,subprocess,sys,tempfile,re,threading,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(target):
    target=Path(target).resolve();target.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='hx-lash-ui-') as tmp:
        env={**os.environ,'WHOLE53_WORK':str(Path(tmp)/'manual'),'HUIXIANG_EXPORT_ROOT':str(Path(tmp)/'exports'),
             'PYTHONUTF8':'1','OPENBLAS_NUM_THREADS':'2'}
        live=env.get('HX_LASH_LIVE')=='1'
        room=Path(tmp)/'room';ctrl=room/'control.json';linkfile=Path(tmp)/'bridge.json'
        cmd=(['live.py','host','--ai','--name','LashTest','--room',str(room),'--out',env['HUIXIANG_EXPORT_ROOT'],
              '--link',str(linkfile)] if live else ['start.py','server','--tab-owned'])
        server=subprocess.Popen([sys.executable,'-B','-u',*cmd],cwd=ROOT,env=env,
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
        first=server.stdout.readline()
        link=re.search(r'http://127\.0\.0\.1:\d+/portrait\?token=\S+',first)
        if live:
            while not linkfile.is_file() and server.poll() is None:first=server.stdout.readline()
            if not linkfile.is_file():raise RuntimeError('联机编辑器未启动 '+first[:90])
            link=[json.dumps(dict(ctrl=json.loads(ctrl.read_text('utf8')),bridge=json.loads(linkfile.read_text('utf8'))))]
        if not link:raise RuntimeError('无法启动隔离编辑器 '+first[:100])
        threading.Thread(target=server.stdout.read,daemon=True).start()
        try:
            proc=subprocess.run(['node',str(ROOT/'tools/smoke_lash_controls.cjs'),str(target)],
                                input=link[0],cwd=ROOT,env=env,encoding='utf8',timeout=460)
        finally:
            if live and server.poll() is None and not json.loads(ctrl.read_text('utf8')).get('closed'):
                subprocess.run([sys.executable,'-B','live.py','close','--room',str(room)],env=env,cwd=ROOT,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
            server.wait(timeout=100)
        if server.returncode or proc.returncode:raise RuntimeError('隔离编辑器或页面测试失败')
        print('PASS tab closed and server exited')
if __name__=='__main__':run(sys.argv[1])
