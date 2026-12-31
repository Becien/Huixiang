"""Source-only startup for the audited Huixiang host and Blender worker processes.

Execute this *file* directly before importing any product module. It is not a
security sandbox against an operating-system principal who can rewrite source,
Python, launchers or the live process. It removes the stale/unreviewed Python
bytecode import path in a normally started, source-audited installation.
"""
from pathlib import Path
import atexit
import importlib.machinery as machinery
import importlib.util as util
import os
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
_SENTINEL = '_human53_source_only_v1'

class ProductSourceLoader(machinery.SourceFileLoader):
    """Read and compile the actual .py bytes; do not read or write a cache."""
    def get_code(self, fullname):
        p = self.get_filename(fullname)
        return self.source_to_code(self.get_data(p), p)

    def set_data(self, path, data, **kwargs):
        return None

class ProductSourceFinder:
    def __init__(self, root):
        self.root = root

    def find_spec(self, fullname, path=None, target=None):
        spec = machinery.PathFinder.find_spec(fullname, path, target)
        if spec is None or not spec.origin or spec.origin in ('built-in', 'frozen'):
            return None
        origin = Path(spec.origin).resolve()
        if not origin.is_relative_to(self.root):
            return None
        if origin.suffix != '.py' or not isinstance(spec.loader, machinery.SourceFileLoader):
            raise ImportError(f'Huixiang product module must resolve to reviewed Python source: {fullname}')
        spec.loader = ProductSourceLoader(fullname, str(origin))
        return spec

def _drop_private_empty_cache(path):
    # Never sweep an existing cache or another process's directory. This prefix
    # did not exist until our mkdtemp, and only the empty directory is removed.
    try:
        os.rmdir(path)
    except OSError:
        pass

def install(root=ROOT):
    root = Path(root).resolve(strict=True)
    if root != ROOT:
        raise RuntimeError('Huixiang source-only bootstrap belongs to another installation')
    # Optional local SciPy for the legacy SH02 and isolated canthal workers.
    # The R12 point solver needs only NumPy. Never write into Blender's Python.
    if sys.platform=='win32' and sys.version_info[:2]==(3,13) and 'bpy' in sys.modules:
        bundled=root.parent/'local-packages/blender-win-py313'
        if (bundled/'scipy').is_dir() and str(bundled) not in sys.path:
            sys.path.append(str(bundled))
    current = getattr(sys, _SENTINEL, None)
    if current is not None:
        if current['root'] != root or not sys.dont_write_bytecode or sys.pycache_prefix != current['prefix'] or current['finder'] not in sys.meta_path:
            raise RuntimeError('Huixiang source-only bootstrap state changed')
        return
    # A supported process starts from an entry script, not from an already
    # imported product module. Namespace packages have no __file__ and are safe.
    for name, module in tuple(sys.modules.items()):
        if name == '__main__':
            continue
        file = getattr(module, '__file__', None)
        # Blender installs synthetic namespace placeholders such as bl_ext
        # with a non-file relative __file__. They are not executable sources.
        if file and Path(file).suffix in ('.py', '.pyc', '.pyo') and Path(file).resolve().is_relative_to(root):
            raise RuntimeError(f'Huixiang product module loaded before source-only startup: {name}')
    cache = tempfile.mkdtemp(prefix='huixiang-source-only-')
    sys.pycache_prefix = cache  # unique empty process-local cache location
    sys.dont_write_bytecode = True
    atexit.register(_drop_private_empty_cache, cache)
    finder = ProductSourceFinder(root)
    sys.meta_path.insert(0, finder)
    setattr(sys, _SENTINEL, {'root': root, 'prefix': cache, 'finder': finder})

def load_product_source(name, path):
    """Source-only explicit-file imports (they bypass normal meta-path finders)."""
    p = Path(path).resolve(strict=True)
    if not p.is_relative_to(ROOT) or p.suffix != '.py':
        raise ImportError('Explicit Huixiang module must be a reviewed source file')
    spec = util.spec_from_file_location(name, p, loader=ProductSourceLoader(name, str(p)))
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
