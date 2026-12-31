"""Real indexed source + 89 binding, migration and independent 4-axis program tests."""
from pathlib import Path
import sys,os,json,copy,itertools
import numpy as np
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(ROOT))
from native53 import state,shape_driver
from native53.state import NativeState, CHEST_POSE_FIELDS, _read
from atelier13.native_preview import source,evaluate
from atelier13.finish import plan,trace
from native53.body_topology import CENTERS

def main():
    s=source();assert s['rig_profile']=='human89';b=s['meshes']['Body']
    ids=[s['bone_index'][n] for n in ('LeftInnerBreast','LeftOuterBreast','RightInnerBreast','RightOuterBreast')]
    affected=np.sum(b['bone_weights']*np.isin(b['bone_indices'],ids),axis=1)>0
    mask=np.linalg.norm(b['deltas']['CK_Detail_Big'],axis=1)>0
    desired=np.linalg.norm(b['deltas']['CK_Detail_Big'],axis=1)*1000
    assert mask.sum()==90
    sides=b['rest'][:,0];core=(np.clip(b['deltas']['CK_BustBreadth'][:,1]/.0034,0,1)>.20)&(np.abs(sides)>.001);sign=np.sign(sides[core])
    t=b['triangles'][(affected|mask)[b['triangles']].any(1)]
    def cross(q):
        f=q[t];return np.cross(f[:,1]-f[:,0],f[:,2]-f[:,0])
    def oriented(before,after):
        a,b=cross(before),cross(after);na=np.linalg.norm(a,axis=1);nb=np.linalg.norm(b,axis=1);k=na>1e-6
        return float((np.sum(a*b,1)/np.maximum(1e-20,na*nb))[k].min()),float((nb[k]/na[k]).min())
    report={'tests':[],'defaults':{k:_read(state.default_preset(),k) for k in CHEST_POSE_FIELDS}}
    neutral=report['defaults'];st=NativeState();template=st.preset
    old=copy.deepcopy(template);old.pop(state.CHEST_REVISION);old.pop('chestpose');old['values']['CustomizeNipple']=100
    old['bust'].update(Height=83,Spacing=20,Upper=99,Breadth=4)
    old['values'].update(CustomizeBoobs=85,CustomizeSuperBoobs=50,CustomizeHyperBoobs=7)
    p=state.validate_preset(old);assert p['legacy_chest_controls']['Bust.Height']==83 and p['legacy_chest_controls']['CustomizeNipple']==100
    assert all(_read(p,k)==v for k,v in neutral.items())
    assert p==state.validate_preset(p)
    assert p['values']['CustomizeBoobs']==150 and p['legacy_chest_v3_migration']['volumeClipped']
    old2=copy.deepcopy(old);old2[state.CHEST_REVISION]=2;old2['chestpose']={'Angle':37,'Spacing':60,'Horizontal':34,'Vertical':99};old2['values']['CustomizeNipple']=90
    p2=state.validate_preset(old2);assert p2['chestpose']=={'Angle':37,'Spacing':60,'Horizontal':67,'Vertical':100} and p2['values']['CustomizeNipple']==100
    assert p2['legacy_chest_v3_migration']['localClipped'] and p2==state.validate_preset(p2)
    a=shape_driver.evaluate(p)['mesh_weights']['Body'];assert all(a['CK_'+k]==0 for k in ('BustHeight','BustSpacing','BustUpper','BustBreadth'))
    for k in state.RETIRED:
        try:NativeState(p).set_controls({k:50});raise AssertionError('retired writable')
        except ValueError:pass
    assert len(state.active_control_specs('human89'))==71
    try:state.active_control_specs('human53')
    except ValueError:pass
    else:raise AssertionError('Invalid profile accepted')
    st.set_controls({'CustomizeBoobs':70,'CustomizeNipple':80,**{k:(v+20) for k,v in neutral.items()}})
    finished,meta=plan(st.preset);assert all(_read(finished,k)==_read(st.preset,k) for k in (*CHEST_POSE_FIELDS,'CustomizeNipple',state.WIDTH))
    restored,_=plan(finished,'restore');assert restored==st.preset
    old_finish=copy.deepcopy(old);old_fields=__import__('atelier13.finish',fromlist=['OLD_FIELDS']).OLD_FIELDS
    before={k:_read(old_finish,k) for k in old_fields};after={k:min(100,(v*6+2)//5) for k,v in before.items()}
    for k,v in after.items():state._set(old_finish,k,v)
    old_finish['huixiang_finish']={'schema':'hx.character-finish/1','mode':'auto','factor':1.2,'before':before,'after':after}
    converted=state.validate_preset(old_finish);assert trace(converted)['schema']=='hx.character-finish/1';assert plan(converted,'auto')[1]['reason']=='finalized'
    # Each source-shaped volume, all sixteen endpoint corners, both extremes
    # of local detail. Compare with the neutral bone result at the same size.
    mincos=1.;minarea=1.;localerr=0.;minGain=1.;limited=0;nonlocal_error=0.
    for height,size,width,depth in [(160,0,50,50),(160,25,50,50),(160,50,50,50),(160,100,50,50),(160,150,50,50),(120,100,50,50),(200,100,50,50),(160,150,0,0),(160,150,100,100),(120,50,100,0),(200,150,0,100)]:
        st=NativeState();st.set_controls({'CustomizeHeight':height,'CustomizeBoobs':size,state.WIDTH:width,'Bust.Depth':depth})
        base={}
        for local in (0,100):
            st.set_controls({'CustomizeNipple':local,**neutral});base[local]=evaluate(st.preset)[0]
        for axes in itertools.product([0,100],repeat=4):
            st.set_controls(dict(zip(CHEST_POSE_FIELDS,axes)));pair=[];entry={'height':height,'volume':size,'width':width,'depth':depth,'axes':axes}
            for local in (0,100):
                st.set_controls({'CustomizeNipple':local});parts,_,meta=evaluate(st.preset,details=True);q=parts['Body'];pair.append(q)
                assert all(np.array_equal(parts[k],base[local][k]) for k in parts if k!='Body')
                assert np.max(abs(q[~(affected|mask)]-base[local]['Body'][~(affected|mask)]))==0
                if size==0:assert np.max(abs(q-base[local]['Body']))<1e-8, 'zero breast skin must not move any vertex'
                assert np.all(q[core,0]*sign>=np.minimum(.5,base[local]['Body'][core,0]*sign)-1.e-5), 'new center-plane crossing'
                c,ar=oriented(base[local]['Body'],q);mincos=min(mincos,c);minarea=min(minarea,ar)
                assert c>=.1799 and ar>=.1499,(height,size,axes,local,c,ar)
                minGain=min(minGain,meta['gain']);limited+=int(meta['limited'])
                entry['gain']=meta['gain']
            diff=np.linalg.norm(pair[1]-pair[0],axis=1);err=float(np.max(abs(diff[mask]-desired[mask])));outer=float(np.max(diff[~mask]));localerr=max(localerr,err);nonlocal_error=max(nonlocal_error,outer)
            assert err<.00001 and outer<1e-8,(err,outer,height,size,axes)
            report['tests'].append(entry)
        print('PASS',height,size,width,depth, 'min orientation',mincos,'min gain',minGain,flush=True)
    report.update(cases=len(report['tests'])*2,min_cos=mincos,min_area_ratio=minarea,min_gain=minGain,limited=limited,local_mm_error=localerr,outside_local_max_mm=nonlocal_error)
    print(json.dumps({k:v for k,v in report.items() if k!='tests'},ensure_ascii=False,indent=2),flush=True)
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(report,indent=2),encoding='utf8')
if __name__=='__main__':main()
