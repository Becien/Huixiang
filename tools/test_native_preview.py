"""Isolated real Blender geometry regression; needs normal studio dependencies."""
from pathlib import Path
import sys,runpy,os,tempfile,time,json
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio'
sys.path.insert(0,str(ROOT))
runpy.run_path(str(ROOT/'runtime_source_bootstrap.py'))['install'](ROOT)
import numpy as np
from types import SimpleNamespace
from atelier13.session import Portrait
from atelier13.native_preview import preview
def main():
    with tempfile.TemporaryDirectory(prefix='hx-native-preview-') as tmp:
        p=Portrait(SimpleNamespace(work=Path(tmp),blender=os.getenv('BLENDER_BIN',r'D:\steam\steamapps\common\Blender\blender.exe')))
        p.start();status=p.status()
        nums={'CustomizeHeight':169,'CustomizeShoulder':65,'CustomizeThighsLength':63,'CustomizeEyeSize':70,'Form.NoseDepth':58,'CustomizeBoobs':43}
        for n in nums:
            t=time.perf_counter()
            d=preview(p,status['stamp'],{n:nums[n]}, {})
            assert p.generation==status['stamp']
            payload=json.dumps(d,separators=(',',':'))
            print(n,'latency including JSON ms',round((time.perf_counter()-t)*1000,2), 'bytes',len(payload),flush=True)
        t=time.perf_counter();d=preview(p,status['stamp'],nums,{});print('combined latency',round((time.perf_counter()-t)*1000,2),flush=True)
        p.apply(status['stamp'],{},native=nums)
        f=p.current['stage']['path']/'points.npz'
        with np.load(f,allow_pickle=False) as z:
            for n,o in d['mesh'].items():
                a=np.asarray(o['v']).reshape(-1,3)
                delta=np.linalg.norm(a-z[n],axis=1)
                print(n,'RMS',float(np.sqrt(np.mean(delta**2))),'peak mm',delta.max(),flush=True)
                assert float(delta.max())<.002, (n,delta.max())
        t=time.perf_counter();s=p.status()
        d2=preview(p,s['stamp'],{'CustomizeHeight':168},{})
        print('new committed stamp first preview ms',round((time.perf_counter()-t)*1000,2),flush=True)
        assert d2['stamp']==p.generation
        from native53.state import IDS,FIELDS,_read
        preset=p.current['ordinary']['native_preset']
        times=[]
        for key in IDS:
            f=FIELDS[key];old=_read(preset,key);x=not old if f['toggle'] else int(f['max'] if old!=f['max'] else f['min'])
            t=time.perf_counter()
            frame=preview(p,s['stamp'],{key:x},{})
            raw=json.dumps(frame,separators=(',',':'))
            times.append((time.perf_counter()-t)*1000)
            assert frame['stamp']==s['stamp'] and len(raw)>100000
        print('all72 incl JSON ms median/max',round(float(np.median(times)),2),round(max(times),2),flush=True)
        v={'face.midLowerSplit':.10}
        for i in range(4):
            t=time.perf_counter();a=preview(p,s['stamp'],{},v);json.dumps(a);print('advanced delta ms', round((time.perf_counter()-t)*1000,2), flush=True)
        print('PASS: real combined native preview matches independently baked Blender geometry',flush=True)
if __name__=='__main__':main()
