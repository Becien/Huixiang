"""Start 绘相, its offline editors and the optional stdio MCP server."""
from pathlib import Path
import os,sys,shutil,subprocess,runpy,site
ROOT=Path(__file__).resolve().parent
STUDIO=ROOT/'Face53_Studio'
def blender():
    home=os.getenv('BLENDER_BIN')
    guesses=[home,shutil.which('blender')]
    if sys.platform=='win32':
        for key in ('ProgramFiles','ProgramFiles(x86)'):
            if not os.getenv(key): continue
            pf=Path(os.environ[key])
            guesses+=list(sorted(pf.glob('Blender Foundation/Blender */blender.exe'),reverse=True))
            guesses.append(pf/'Steam/steamapps/common/Blender/blender.exe')
    elif sys.platform=='darwin':guesses.append('/Applications/Blender.app/Contents/MacOS/Blender')
    for p in guesses:
        if p and Path(p).is_file():return str(Path(p).resolve())
    raise SystemExit('没有找到 Blender。请将 BLENDER_BIN 指向 Blender 可执行文件。')

def main():
    mode=sys.argv[1] if len(sys.argv)>1 else 'ui'
    if mode not in ('ui','mcp','server'):raise SystemExit('python start.py [ui|server|mcp]')
    os.environ.setdefault('OPENBLAS_NUM_THREADS','2')
    os.environ.setdefault('OMP_NUM_THREADS','2')
    os.environ['PYTHONUTF8']='1'
    os.environ['PYTHONDONTWRITEBYTECODE']='1'
    os.environ['PYTHONIOENCODING']='utf-8'
    sys.dont_write_bytecode=True
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    if mode=='ui':
        print('绘相正在启动。请在网页中切换综合定型/保眼修脸，关闭最后一个标签后服务会自动退出。',flush=True)
        # Keep this installation's manual launcher preference out of the MCP/workflow resolver.
        steam=Path(r'D:\steam\steamapps\common\Blender\blender.exe')
        if sys.platform=='win32' and steam.is_file():os.environ.setdefault('BLENDER_BIN',str(steam))
    os.environ['BLENDER_BIN']=blender()
    os.environ.setdefault('WHOLE53_WORK',str(ROOT/'workspace'))
    if (ROOT/'local-packages/blender-win-py313').is_dir() and sys.platform=='win32':
        os.environ['FACE53_BLENDER_LOCAL_LIBS']=str(ROOT/'local-packages/blender-win-py313')
    if mode=='mcp':
        pk=ROOT/'local-packages/mcp-win-py314'
        if sys.platform=='win32' and sys.version_info[:2]==(3,14) and pk.exists():
            site.addsitedir(str(pk))
    try:
        import numpy
        if mode=='ui':from PIL import Image
    except ImportError:raise SystemExit('缺少 NumPy 或 Pillow。请使用已安装这两个组件的 Python 环境（本机使用 Python 3.14）。')
    target=STUDIO/('whole53_mcp.py' if mode=='mcp' else 'whole53_ui.py')
    sys.path.insert(0,str(STUDIO))
    sys.argv=[str(target)]+(['--open','--tab-owned'] if mode=='ui' else [])+sys.argv[2:]
    runpy.run_path(str(target),run_name='__main__')
if __name__=='__main__':main()
