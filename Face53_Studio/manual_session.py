"""Standalone browser sessions only; the production live host and stdio MCP do not use this module."""
import json, re, secrets, threading, time, os
from contextlib import contextmanager
from pathlib import Path

STARTUP, GRACE = 90, 8
PAGE = re.compile(r'[0-9a-f]{32}\Z')
class TabLifetime:
    """Connections are page leases. Server-driven pings also work in background tabs."""
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.until = clock() + STARTUP
        self.lock = threading.Lock()
        self.connections = set()
        self.jobs = 0
        self.stopping = False

    @contextmanager
    def hold(self, tab=False):
        ticket = object()
        with self.lock:
            if self.stopping:
                raise ValueError('此手动会话已结束，请重新双击启动绘相。')
            if tab:
                self.connections.add(ticket)
            else:
                self.jobs += 1
        try:
            yield
        finally:
            with self.lock:
                if tab:
                    self.connections.remove(ticket)
                else:
                    self.jobs -= 1
                self.until = max(self.until if not tab else 0, self.clock() + GRACE)

    def expired(self):
        with self.lock:
            if not self.connections and not self.jobs and self.clock() >= self.until:
                self.stopping = True
            return self.stopping

class Recovery:
    """Each process/document writes only its own recovery files, never the preset library."""
    def __init__(self, work):
        from native53.rig_profile import selected
        self.root = Path(work) / 'manual-recovery' / selected()
        self.root.mkdir(parents=True, exist_ok=True)
        self.sid = secrets.token_hex(16)
        self.lock = threading.Lock()
        self.revisions = {}
        self.unsaved = False
        # A real OS lock identifies another still-running manual server.
        # Its orphaned recovery files should only appear after that server exits.
        self.marker = (self.root/(self.sid+'.active')).open('a+b')
        if not self.marker.tell():
            self.marker.write(b'0');self.marker.flush()
        self._lock_marker(self.marker)

    @staticmethod
    def _lock_marker(f):
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)

    def _active(self, sid):
        if sid==self.sid:return True
        if not isinstance(sid,str) or not PAGE.fullmatch(sid):return False
        try:
            with (self.root/(sid+'.active')).open('r+b') as file:
                try:self._lock_marker(file)
                except OSError:return True
        except FileNotFoundError:return False
        return False

    def close(self):
        self.marker.close()
        try:(self.root/(self.sid+'.active')).unlink(missing_ok=True)
        except OSError:pass

    def put(self, key, item):
        if not PAGE.fullmatch(key):
            raise ValueError('无效恢复编号。')
        path = self.root / (key + '.json')
        tmp = path.with_suffix('.' + secrets.token_hex(5) + '.tmp')
        item.setdefault('session',self.sid)
        item.setdefault('saved',time.strftime('%Y-%m-%d %H:%M:%S'))
        try:
            tmp.write_text(json.dumps(item,ensure_ascii=False,allow_nan=False),encoding='utf-8')
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)

    def draft(self, r):
        import hashlib
        page, rev, data = r['page'], r['rev'], r['data']
        if not PAGE.fullmatch(page) or type(rev) != int or rev <= 0:
            raise ValueError('无效草稿版本。')
        key = hashlib.sha256((self.sid+page).encode()).hexdigest()[:32]
        with self.lock:
            if rev <= self.revisions.get(page, 0):
                return
            if data is None:
                (self.root / (key + '.json')).unlink(missing_ok=True)
            else:
                if data['view'] not in ('portrait','lower') or not isinstance(data['base'],dict) or not isinstance(data['draft'],dict):
                    raise ValueError('无效草稿内容。')
                self.put(key, dict(kind='draft', **{k:data[k] for k in ('view','base','draft')}))
            self.revisions[page] = rev

    def commit(self, recipe):
        with self.lock:
            self.put(self.sid, dict(kind='commit',view='lower' if recipe.get('lowerFace') else 'portrait',base=recipe))
            self.unsaved=True

    def saved(self):
        # The file copy is retained, but it is no longer an unsaved recovery.
        with self.lock:
            path=self.root/(self.sid+'.json')
            if path.exists():
                item=self.get(self.sid)
                item['resolved']=True;self.put(self.sid,item)
            self.unsaved=False

    def dismiss(self,keys):
        if not isinstance(keys,list) or len(keys)>100:raise ValueError('无效恢复编号。')
        with self.lock:
            for key in keys:
                item=self.get(key)
                if self._active(item.get('session')):continue
                item['resolved']=True
                self.put(key,item)

    def get(self, key):
        if not PAGE.fullmatch(key):
            raise ValueError('无效恢复编号。')
        return json.loads((self.root / (key+'.json')).read_text(encoding='utf-8'))

    def entries(self):
        entries = []
        for p in self.root.glob('*.json'):
            try:
                item=self.get(p.stem)
                if item.get('resolved') or self._active(item.get('session')):continue
                entries.append(dict(id=p.stem,session=item.get('session') or p.stem,**{k:item[k] for k in ('kind','saved','view')}))
            except (OSError, ValueError, KeyError):
                continue
        # A server may finish an older build after its browser is closed.
        # In that session, the latest backed-up *draft* is the user's desired
        # state; do not prefer the older build merely because it finished later.
        newest={}
        for item in entries:newest[item['session']]=max(newest.get(item['session'],''),item['saved'])
        entries.sort(key=lambda i:(newest[i['session']],i['kind']=='draft',i['saved']),reverse=True)
        for item in entries:item.pop('session')
        return entries
