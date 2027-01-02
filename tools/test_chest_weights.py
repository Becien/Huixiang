"""Real native 89 skin invariants, including all current body topology vertices."""
from pathlib import Path
import json,sys,time
import numpy as np
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(ROOT))
from native53.chest_weights import apply,multiplier,BONES

from atelier13.native_preview import source

def dense(ii,ww,n):
    a=np.zeros((len(ii),n),float)
    for j in range(ii.shape[1]):np.add.at(a,(np.arange(len(a)),ii[:,j]),ww[:,j])
    return a

def main():
    s=source();assert s['rig_profile']=='human89';body=s['meshes']['Body'];i=body['bone_indices'];w=body['bone_weights'];ib=i.copy();wb=w.copy()
    idx=s['bone_index'];names=s['bone_names'];b=tuple(idx[n] for n in BONES);h=idx['UpperChest'];raw=dense(i,w,89)
    core=raw[:,b].sum(1);available=core+raw[:,h];affected=core>0;reports=[];prev=core*0
    assert multiplier(0)==0 and multiplier(50)==1 and multiplier(150)==1.2
    for x in (0,1,10,25,49,50,51,75,100,125,150):
        t=time.perf_counter();q=apply(s,x);m=q['meshes']['Body'];j=m['bone_indices'];z=m['bone_weights'];got=dense(j,z,89)
        c=got[:,b].sum(1)
        want=np.minimum(core*multiplier(x),available)
        assert np.max(abs(c[affected]-want[affected]))<1e-10
        assert np.max(abs(c+got[:,h]-available))<1e-10
        assert np.all(c>=prev-1e-12);prev=c
        assert np.array_equal(j[~affected],i[~affected]) and np.array_equal(z[~affected],w[~affected])
        assert np.all(got[:,b][raw[:,b]==0]==0)
        others=[k for k in range(89) if k not in (*b,h)];assert np.array_equal(got[:,others],raw[:,others])
        assert np.max(abs(z.sum(1)-1))<2e-6 and np.max(z)<=1+1e-10 and np.min(z)>=0
        assert np.max(np.count_nonzero(z>0,axis=1))<=4
        assert q['chest_weights_report']['slot_fallback_vertices']==0
        if x==50:assert np.array_equal(j,i) and np.array_equal(z,w)
        if x==0:assert np.all(c==0)
        p=apply(apply(q,150),x)['meshes']['Body'];assert np.array_equal(j,p['bone_indices']) and np.array_equal(z,p['bone_weights'])
        reports.append({**q['chest_weights_report'],'pool_error':float(np.abs(c+got[:,h]-available).max()),'mean_chest_supported':float(c[affected].mean()),'peak_multiplier_error':float(np.abs(c[affected]-want[affected]).max()),'ms':(time.perf_counter()-t)*1000})
    # Explicit fallback fixture: 4 active groups with no UpperChest already.
    # Two chest influences can merge into one slot; one chest influence and
    # three unrelated groups cannot represent fractional host weight at all.
    assert np.array_equal(i,ib) and np.array_equal(w,wb)
    other=[idx[n] for n in ('Chest','Hips','UpperChestAssist')]
    f={**s,'meshes':{**s['meshes'],'Body':{'bone_indices':np.array([[b[0],b[1],other[0],other[1]],[b[0],*other]]),'bone_weights':np.array([[.2,.25,.25,.3],[.4,.2,.2,.2]])}}}
    g=apply(f,5);assert g['chest_weights_report']['slot_fallback_vertices']==2
    assert np.max(np.count_nonzero(g['meshes']['Body']['bone_weights']>0,axis=1))<=4
    for fixture in (f,g):
        x=fixture['meshes']['Body']
        assert np.max(abs(x['bone_weights'].sum(1)-1))<1e-12
    assert np.array_equal(dense(g['meshes']['Body']['bone_indices'],g['meshes']['Body']['bone_weights'],89)[:,other],dense(f['meshes']['Body']['bone_indices'],f['meshes']['Body']['bone_weights'],89)[:,other])
    result={'body_vertices':len(i),'support':int(affected.sum()),'tests':reports,'fallback_synthetic':g['chest_weights_report']}
    print(json.dumps(result,indent=2));print('PASS real dynamic breast skin and unrelated 89 bone weights unchanged')
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(result,indent=2))
if __name__=='__main__':main()
