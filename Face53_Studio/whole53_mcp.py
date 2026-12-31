"""Local, portrait-only stdio MCP."""
# R10b: direct source entry before any local product dependency import.
if __name__ == '__main__':
    from pathlib import Path as _Human53BootPath
    from runpy import run_path as _human53_boot_run_path
    _human53_boot_root = _Human53BootPath(__file__).resolve().parents[0]
    _human53_boot_run_path(str(_human53_boot_root / 'runtime_source_bootstrap.py'))['install'](_human53_boot_root)
    del _human53_boot_run_path, _Human53BootPath, _human53_boot_root
import os,atexit
from pathlib import Path
from threading import RLock
from typing import Any,Literal
from mcp.server.fastmcp import FastMCP,Image
from types import SimpleNamespace
session=SimpleNamespace(work=Path(os.environ['WHOLE53_WORK']).resolve(),blender=os.environ['BLENDER_BIN'])
class PortraitMCP(FastMCP):
    # Match HTTP field validation before MCP transport coercion.
    async def list_tools(self):
        out=await super().list_tools()
        from atelier13.workshop_io import FIELDS
        for t in out:
            if t.name in FIELDS:
                t.inputSchema={**t.inputSchema,'additionalProperties':False}
                if t.name=='huixiang_style':
                    t.inputSchema['properties']['amount'].update(minimum=0,maximum=1)
        return out
    async def call_tool(self,name,arguments):
        if name.startswith('huixiang_'):
            from atelier13.workshop_io import validate
            validate(name,arguments)
        return await super().call_tool(name,arguments)
server=PortraitMCP('huixiang-13.5',instructions='Start from Base, apply native and face values, finish before lower-face edits. Use purpose=exact to export the committed shape.')
from atelier13.tools import install as install_portrait
huixiang=install_portrait(server,session)
if __name__=='__main__':server.run(transport='stdio')
