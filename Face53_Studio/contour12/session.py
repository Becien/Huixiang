"""Offline R12 post-pass. Never changes or borrows a live R11 editing stage.
The browser, CLI and MCP share the same validated source, settings and writer.
"""
from pathlib import Path
import copy,json,subprocess,threading,uuid,os,hashlib,sys
import numpy as np
from face53_cli import common,safe_name,ROOT
from native53 import state
from . import solver

def _read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def _newid():return uuid.uuid4().hex
def _recipe(preset,values):
    return {'native_preset':state.validate_preset(preset),'face53_v09':common.document(common.zeros()|common.checked(values))}
def _normalize(data):
    if type(data)!=dict or set(data)!={'native_preset','face53_v09'}:raise ValueError('需要完整普通底座配方。')
    doc=data['face53_v09']
    if common.decode_nose_method(doc)!='A_Z_WARP' or common.decode_smooth_mode(doc)!='OFF':
        raise ValueError('精修仅支持普通鼻 A 和关闭联合平滑的来源。')
    return _recipe(data['native_preset'],common.decode(doc))
def example(name,session=None):
    if name!='Base':raise ValueError('请从原始 Base 开始。')
    return _recipe(state.NativeState().preset,{})

class Workshop:
    def _id(self):
        return self.epoch/_newid()
    def _run(self,blend,worker,args,timeout=360):
        cmd=[str(self.blender),'-b','--factory-startup','--disable-autoexec']
        if blend is not None:cmd.append(str(blend))
        cmd+=['-t','2','--python-exit-code','3','-P',str(ROOT/worker),'--',*map(str,args)]
        cp=subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                          env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2'))
        if cp.returncode:
            text=cp.stdout+'\n'+cp.stderr
            reasons=[r.split(': ',1)[-1] for r in text.splitlines() if r.startswith(('ValueError: ','RuntimeError: ','AssertionError: '))]
            raise ValueError(reasons[-1][:1000] if reasons else 'Blender 未接受请求。'+text[-950:])
        return cp.stdout
