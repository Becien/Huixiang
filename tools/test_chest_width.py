"""Real native indexed mesh check for the independent lateral contour edit.

Run after editor integration: python -B tools/test_chest_width.py [report.json].
Only reads existing source and writes an optional report in isolated QA.
"""
from pathlib import Path
import json,sys,itertools
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Face53_Studio'))
from native53.chest_width import delta,coefficient,apply,CONTROL,CENTER_IDS
from native53.state import NativeState
from atelier13.native_preview import source,evaluate

def main():
    s=source();m=s['meshes']['Body'];d=delta(m);support=np.abs(d[:,0])>1e-10
    assert support.any() and not np.any(d[:,1:])
    assert np.max(np.abs(d[list(CENTER_IDS)]))<1e-6
    # Reciprocal nearest geometry across the X mirror; material correspondence.
    # Compare authored field at paired source locations, independent of triangle winding.
    q=m['rest'];ids=np.flatnonzero(support&(q[:,0]>0));opp=np.flatnonzero(support&(q[:,0]<0))
    mirror=q[ids]*np.array([-1,1,1])
    dist=np.linalg.norm(mirror[:,None]-q[opp][None,:],axis=2);j=opp[np.argmin(dist,axis=1)]
    near=dist.min(axis=1)<2e-5
    assert np.count_nonzero(near)>100
    symmetry=float(np.max(np.abs(d[ids[near],0]+d[j[near],0]))*1000)
    assert symmetry<.01,symmetry
    tri=m['triangles'];t=tri[support[tri].any(1)]
    def cross(q):
        f=q[t];return np.cross(f[:,1]-f[:,0],f[:,2]-f[:,0])
    # Actual evaluated model at full native volume/shape endpoints. Core pose is
    # neutral to isolate the contour, without rotation/translation mixing axes.
    rounding=np.zeros(len(q),bool)
    for rings in m.get('round_rings',{}).values():rounding[list(sum(rings[:3],()))]=True
    tests=[];mincos=1.;minarea=1.;max_outside=0.;max_rounding_yz=0.;max_apex=0.
    env=np.clip(m['deltas']['CK_BustBreadth'][:,1]/.0034,0,1)
    per_side=[np.flatnonzero((env>.20)&(q[:,0]*sign>0)) for sign in (1,-1)]
    for volume in (0,1,10,25,50,100,150):
        for depth in (0,50,100):
            st=NativeState();st.set_controls({'CustomizeBoobs':volume,'Bust.Depth':depth,CONTROL:50})
            base,_=evaluate(st.preset);p=base['Body'];n=cross(p);na=np.linalg.norm(n,axis=1);k=na>1e-6
            extremes={}
            for w in (0,100):
                st.set_controls({CONTROL:w});parts,_=evaluate(st.preset);new=parts['Body'];diff=new-p
                assert all(np.array_equal(base[name],parts[name]) for name in base if name!='Body')
                # Under neutral bone pose native Body uses legacy skin matrices;
                # no width change should alter Y,Z, unrelated points, or apex.
                assert np.max(np.abs(diff[~rounding,1:]))<1e-4
                round_yz=float(np.max(np.abs(diff[rounding,1:]))) if rounding.any() else 0.
                max_rounding_yz=max(max_rounding_yz,round_yz)
                # Shape-aware rounding is intentionally allowed to make small
                # tangential corrections to the three local rings, only there.
                assert round_yz<2.0
                apex=float(np.max(np.abs(diff[list(CENTER_IDS)])));max_apex=max(max_apex,apex);assert apex<.001
                outside=float(np.max(np.abs(diff[~(support|rounding)])));max_outside=max(max_outside,outside);assert outside<1e-4
                if volume==0:assert np.array_equal(new,p)
                else:assert np.max(np.abs(diff[:,0]))>1e-4
                v=cross(new);nb=np.linalg.norm(v,axis=1);co=np.sum(n*v,axis=1)/np.maximum(1e-20,na*nb)
                c=float(co[k].min());a=float((nb[k]/na[k]).min());mincos=min(mincos,c);minarea=min(minarea,a)
                assert c>=.18 and a>=.15,(volume,depth,w,c,a)
                # Evaluate lateral span across a *single* breast on controls'
                # real support, avoiding overall torso span.
                stats=[]
                for sign,ii in zip((1,-1),per_side):
                    before=p[ii,0];after=new[ii,0]
                    assert np.all(after*sign>0), (volume,depth,w,'midline crossing')
                    stats.append(dict(spanMm=float(np.ptp(after)),spanDeltaMm=float(np.ptp(after)-np.ptp(before)),
                       midpointDeltaMm=float((after.min()+after.max()-before.min()-before.max())*.5),
                       centroidDeltaMm=float(np.average(after-before,weights=env[ii])),
                       minMidlineDistanceMm=float(np.min(after*sign))))
                extremes[w]=[z['spanMm'] for z in stats]
                tests.append({'volume':volume,'depth':depth,'width':w,'minCos':c,'minAreaRatio':a,'supportSpanMm':extremes[w],'perSide':stats,'localRingYZCorrectionMm':round_yz,'maxLateralMm':float(np.max(np.abs(diff[:,0])))})
            if volume>0:assert all(a>b for a,b in zip(extremes[100],extremes[0])),(volume,depth,extremes)
    # Four independent bone pose axes and the local detail endpoints: test
    # representative extremes for changes in midline clearance. Pose safety
    # can reduce a requested gain but must not introduce a cross-body fold.
    combined=[];minimum_clearance=1e6
    if s['rig_profile']=='human89':
        for volume,depth,width,detail,axes in itertools.product((50,150),(0,100),(0,100),(0,100),itertools.product((0,100),repeat=4)):
            st=NativeState();st.set_controls({'CustomizeBoobs':volume,'Bust.Depth':depth,CONTROL:width,'CustomizeNipple':detail,
                 **dict(zip(('ChestPose.Angle','ChestPose.Spacing','ChestPose.Horizontal','ChestPose.Vertical'),axes))})
            p,_,meta=evaluate(st.preset,details=True)
            clearance=min(float(np.min(p['Body'][ii,0]*sign)) for sign,ii in zip((1,-1),per_side))
            minimum_clearance=min(minimum_clearance,clearance)
            combined.append(dict(volume=volume,depth=depth,width=width,detail=detail,axes=axes,
                                 minClearanceMm=clearance,gain=meta.get('gain',1.)))
            assert clearance>0,(volume,depth,width,detail,axes,clearance,meta)
    report={'caseCount':len(tests),'minimumNormalCosine':mincos,'minimumAreaRatio':minarea,'maximumOutsideMm':max_outside,'maxLocalRoundingYZMm':max_rounding_yz,'maxApexMoveMm':max_apex,'maximumMirrorMismatchMm':symmetry,'supportCount':int(support.sum()),'maxAuthoredDeltaMm':float(np.max(np.abs(d))*1000),'tests':tests,'combinedTests':combined,'combinedCaseCount':len(combined),'minCombinedClearanceMm':minimum_clearance if combined else None}
    print(json.dumps({k:v for k,v in report.items() if k not in ('tests','combinedTests')},indent=2),flush=True)
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(report,indent=2),encoding='utf8')
if __name__=='__main__':main()
