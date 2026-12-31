"""Smoke test launcher entry and browser-owned lifetime; no Windows emulator required."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]

def main():
    launcher = (ROOT / '启动绘相.vbs').read_bytes()
    assert launcher.startswith(b'\xff\xfe')
    script = launcher.decode('utf-16')
    assert 'shell.Run(executable & options & starter, 0, True)' in script
    assert 'shell.Run(command & " -c "' in script
    assert 'py.exe -3.14' in script and 'python.exe' in script
    assert not (ROOT / '启动绘相.cmd').exists()
    for f in ('Face53_Studio/contour12/session.py', 'Face53_Studio/native53/export.py'):
        assert "creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)" in (ROOT / f).read_text(encoding='utf8')
    print('PASS static Windows VBS/Unicode, hidden console and Blender workers')
    if os.name == 'nt':
        print('Browser stub integration is designed for cloud/Linux only; Windows requires desktop QA.')
        return
    with tempfile.TemporaryDirectory(prefix='hx-launcher-') as directory:
        d = Path(directory)
        stub = d / 'browser.py'
        url_file = d / 'url.txt'
        stub.write_text('import os,sys\nfrom pathlib import Path\nPath(os.environ["HX_TEST_URL"]).write_text(sys.argv[1],encoding="utf-8")\n', encoding='utf-8')
        env = {**os.environ, 'WHOLE53_WORK': str(d / 'work'), 'HX_TEST_URL': str(url_file),
               'BROWSER': f'{sys.executable} {stub} %s'}
        p = subprocess.Popen([sys.executable, '-B', str(ROOT / 'launch_ui.pyw')], cwd=d, env=env)
        try:
            deadline = time.monotonic() + 90
            while not url_file.is_file():
                if p.poll() is not None or time.monotonic() >= deadline:
                    raise AssertionError('manual service never opened the test browser')
                time.sleep(.1)
            url = url_file.read_text(encoding='utf8')
            with urllib.request.urlopen(url, timeout=10) as r:
                assert r.status == 200 and b'__LOCAL_TOKEN__' not in r.read()
            with urllib.request.urlopen(url.replace('/portrait?', '/tab?'), timeout=10) as tab:
                assert b'heartbeat' in tab.readline()+tab.readline()
                assert p.poll() is None
            p.wait(timeout=25)
            assert p.returncode == 0
            assert not list((d / 'work').glob('launcher-error.log'))
            print('PASS real no-console Python entry opened HTTP editor, token and tab lease; service exited after last tab closed')
        finally:
            if p.poll() is None:
                p.terminate();p.wait(timeout=10)

if __name__ == '__main__':
    main()
