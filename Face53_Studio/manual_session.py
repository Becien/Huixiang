"""Standalone browser sessions only; the production live host and stdio MCP do not use this module."""
import json, re, secrets, threading, time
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

    def put(self, key, item):
        if not PAGE.fullmatch(key):
            raise ValueError('无效恢复编号。')
        path = self.root / (key + '.json')
        tmp = path.with_suffix('.' + secrets.token_hex(5) + '.tmp')
        item['saved'] = time.strftime('%Y-%m-%d %H:%M:%S')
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
        self.put(self.sid, dict(kind='commit',view='lower' if recipe.get('lowerFace') else 'portrait',base=recipe))

    def get(self, key):
        if not PAGE.fullmatch(key):
            raise ValueError('无效恢复编号。')
        return json.loads((self.root / (key+'.json')).read_text(encoding='utf-8'))

    def entries(self):
        entries = []
        for p in self.root.glob('*.json'):
            try:
                item=self.get(p.stem)
                entries.append(dict(id=p.stem,**{k:item[k] for k in ('kind','saved','view')}))
            except (OSError, ValueError, KeyError):
                continue
        return sorted(entries, key=lambda i:i['saved'], reverse=True)
