"""Optional local FBX survey. Only aggregate dimensions leave RAM, never source meshes.

Use the existing offline study's reader and component hypotheses. All distances
here use aperture width. A vertical slice measures the projected filled band,
not skin clearance, volume, shader alpha, or the length of a 3D normal.
"""
from pathlib import Path
from collections import Counter
import argparse
import os
import re
import sys
import tempfile
import numpy as np

STUDY=Path(__file__).resolve().parents[1]/'workspace/睫毛研究_20270101/复测脚本'

def interval(edges,x):
    left,right=edges.transpose(1,0,2)
    use=(left[:,0]<=x)!=(right[:,0]<=x)
    a,b=left[use],right[use]
    if not len(a):return np.nan,np.nan
    h=a[:,1]+(x-a[:,0])*(b[:,1]-a[:,1])/(b[:,0]-a[:,0])
    return h.min(),h.max()

def measure(c,lib):
    rim=c['eye']
    eye=np.stack([rim,np.roll(rim,-1,axis=0)],axis=1)
    def band(i):
        p,t,_=c['parts'][i]
        return p,p[np.array(list(lib.edge_counts(t)))]
    p,e=band(c['upper'])
    stations=np.linspace(.2,.8,13)
    a,b=np.array([interval(e,x) for x in stations]).T
    top=np.array([interval(eye,x)[1] for x in stations])
    delta=top-a
    result=dict(width=c['w'],toe=-p[:,0].min(),wing=p[:,0].max()-1.,
                center=b[6]-a[6],overlap=np.median(delta),spread=np.ptp(delta),
                crest=a[6]-.5*(a[0]+a[-1]))
    if c['lower'] is not None:
        low,edges=band(c['lower'])
        y,z=interval(edges,(low[:,0].min()+low[:,0].max())*.5)
        result.update(lowerSpan=np.ptp(low[:,0]),lowerCenter=z-y)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reader',type=Path,default=STUDY)
    parser.add_argument('--by-id',action='store_true')
    args=parser.parse_args()
    src=args.reader.resolve(strict=True)
    sys.path.insert(0,str(src))
    sys.dont_write_bytecode=True
    old=Path.cwd()
    # The original research reader expects its local index in the CWD.
    # An empty index bypasses its cache and forces fresh, in-memory parsing.
    with tempfile.TemporaryDirectory(prefix='hx-lash-slices-') as tmp:
        try:
            os.chdir(tmp)
            Path('index.json').write_text('{"rows":[]}',encoding='utf8')
            Path('names.json').write_text('{}',encoding='utf8')
            import full as lib
        finally:os.chdir(old)
    records=[]
    for path in sorted(lib.ROOT.rglob('*.fbx')):
        code=re.search(r'\d{6}',path.name)[0]
        raw=lib.extract(path)
        if isinstance(raw,list):raw=lib.data_for(path)
        for sign in (1,-1):
            c=lib.metrics(code,sign,raw)
            if not c:raise ValueError(f'Unresolved: {path.name} {sign}')
            row=measure(c,lib)
            types=Counter(lib.groups(c).values())
            row.update(keel=types['keel'],diamond=types['diamond'],short=types['lowerSmall'])
            records.append((code,path.parent.name,sign,row))
    print('All eyes',len(records),'IDs',len({c for c,_,_,_ in records}))
    for label,items in [('all',records),('T-Pose',[r for r in records if r[1]=='T-Pose'])]:
        print(label,'valid samples / p10 p50 p90')
        for k in sorted(set().union(*(set(v) for _,_,_,v in items))):
            a=np.array([v.get(k,np.nan) for _,_,_,v in items])
            print(k,np.isfinite(a).sum(),np.nanpercentile(a,[10,50,90]).round(5))
    if args.by_id:
        for code,group,sign,row in records:
            if group=='T-Pose' and sign>0:
                print(code,' '.join(f'{k}={v:.4f}' for k,v in row.items()))

if __name__=='__main__':main()
