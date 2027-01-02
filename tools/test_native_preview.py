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
from native53.neck_retopo import refit_face,retile_face
def main():
    with tempfile.TemporaryDirectory(prefix='hx-native-preview-') as tmp:
        p=Portrait(SimpleNamespace(work=Path(tmp),blender=os.getenv('BLENDER_BIN',r'D:\steam\steamapps\common\Blender\blender.exe')))
        p.start();status=p.status()
        # Browser topology and both preview values are derived from the actual
        # committed cage. The solver continues to use canonical source IDs.
        import base64
        atlas=json.loads((ROOT/'atelier13/viewport_uv.json').read_text(encoding='utf8'))
        data=p.status(mesh=True)
        stage=p.current['stage'];face=stage['mesh']['Face'];old=stage['mesh']['t_Face']
        tri,_=retile_face(old)
        from native53 import open_head
        actual=np.asarray(data['mesh']['Face']['t']).reshape(-1,3)
        assert np.array_equal(actual,open_head.display(tri)) and actual.shape==(2130,3)
        assert np.array_equal(np.asarray(atlas['Face']['indices']).reshape(-1,3)[open_head.RETAIN],actual)
        assert data['mesh']['Face']['skipRows']==list(open_head.SKIP)
        assert len(data['roles'])==len(actual) and not np.any((actual>=1080)&(actual<1311))
        assert stage['mesh']['Face'].shape==(1351,3)
        frame=p.render(status['stamp'],yaw=155,size=480,frame='face',clay=True)
        assert Path(frame).is_file() and Path(frame).stat().st_size>1000
        assert np.max(abs(np.asarray(data['mesh']['Face']['v']).reshape(-1,3)-refit_face(face)))<1e-5
        draft=p.draft(status['stamp'],{})
        assert np.max(abs(np.asarray(draft['xyz']).reshape(-1,3)-refit_face(face)))<1e-5
        from atelier13.lower_service import edit
        protected=edit(p,status['stamp'],{},mesh=True)
        assert np.max(abs(np.asarray(protected['face']).reshape(-1,3)-refit_face(face)))<1e-5
        print('PASS cage preserved; Face status, atlas, draft and protected-face preview agree',flush=True)
        nums={'CustomizeHeight':169,'CustomizeShoulder':65,'CustomizeThighsLength':63,'CustomizeEyeSize':70,'Form.NoseDepth':58,'CustomizeBoobs':143,'Bust.OuterWidth':85,'ChestPose.Angle':75,'ChestPose.Spacing':20,'ChestPose.Horizontal':80,'ChestPose.Vertical':60,'CustomizeNipple':65}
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
                delta=np.linalg.norm(a-(refit_face(z[n]) if n=='Face' else z[n]),axis=1)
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
        print('all active controls incl JSON ms median/max',round(float(np.median(times)),2),round(max(times),2),flush=True)
        v={'face.midLowerSplit':.10}
        for i in range(4):
            t=time.perf_counter();a=preview(p,s['stamp'],{},v);json.dumps(a);print('advanced delta ms', round((time.perf_counter()-t)*1000,2), flush=True)
        print('PASS: real combined native preview matches independently baked Blender geometry',flush=True)
if __name__=='__main__':main()
