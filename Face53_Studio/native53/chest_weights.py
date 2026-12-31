"""Volume-dependent 89-bone skin, derived from immutable native weights.

Only the four chest bones exchange weight with their shared Spine1 legacy
host. Therefore the 53-bone folded binding is invariant at every volume.
A 1.2 multiplier never means that any normalized bone influence exceeds 1.
"""
import math
import numpy as np

BONES=('LeftInnerBreast','LeftOuterBreast','RightInnerBreast','RightOuterBreast')

def multiplier(volume):
    x=float(volume)
    if not math.isfinite(x) or not 0<=x<=150:
        raise ValueError('基础体积须在 0 到 150 范围内。')
    return 4*x/(3*x+50)

def apply(source,volume):
    """New source wrapper + new Body weight arrays; never mutate source.

    Source can itself be an adjusted wrapper: the original indexed weights
    remain attached as reference data, so applying a second value cannot
    accumulate changes. Call only after body topology migration.
    """
    factor=multiplier(volume)
    report={'volume':float(volume),'multiplier':factor,'enabled':source.get('rig_profile')=='human89',
            'support_vertices':0,'saturated_vertices':0,'slot_fallback_vertices':0,'max_weight':0.,'max_influences':4}
    if not report['enabled']:
        return {**source,'chest_weights_report':report}
    body=source['meshes']['Body'];idx=source['bone_index'];host=idx['Spine1'];chest=tuple(idx[n] for n in BONES)
    orig_i,orig_w=body.get('_chest_weights_reference',(body['bone_indices'],body['bone_weights']))
    ii,ww=orig_i.copy(),orig_w.copy()
    mask=np.isin(orig_i,chest)&(orig_w>0);rows=np.flatnonzero(mask.any(1));report['support_vertices']=len(rows)
    if factor!=1:
        for row in rows:
            pairs={int(k):float(v) for k,v in zip(orig_i[row],orig_w[row]) if v>0}
            c={k:v for k,v in pairs.items() if k in chest};base=sum(c.values());available=base+pairs.get(host,0.)
            wanted=base*factor;target=min(available,wanted)
            if wanted>available+1e-12:report['saturated_vertices']+=1
            others={k:v for k,v in pairs.items() if k not in chest and k!=host}
            if 0<target<available and len(others)+len(c)+1>4:
                # Keep all unrelated groups unchanged, even in a hypothetical
                # 4-full/no-host row. Reduce only chest-group slot count.
                report['slot_fallback_vertices']+=1
                if len(c)>1:
                    c.pop(min(c,key=lambda k:(c[k],k)))
                else:
                    # With three unrelated groups and one chest slot, only
                    # pure chest or pure host is representable without losing
                    # a non-chest contribution. Pick nearest and report.
                    target=available if target>=available*.5 else 0.
            if target>0:
                total=sum(c.values());others.update({k:target*v/total for k,v in c.items()})
            remain=available-target
            if remain>0:others[host]=min(1.,remain)
            # Numerical residue is corrected solely within the chest/host
            # pool, so unrelated per-bone influences remain exact.
            if len(others)>4 or any(v<0 or v>1+1e-12 for v in others.values()):raise ValueError('Invalid volume-dependent skin slots')
            q=sorted(others.items(),key=lambda kv:(-kv[1],kv[0]));ii[row]=0;ww[row]=0
            for j,(k,v) in enumerate(q):ii[row,j]=k;ww[row,j]=v
    if np.max(abs(ww.sum(1)-1))>2e-6 or np.any(ww<0) or np.any(ww>1+1e-9):raise ValueError('Invalid volume-dependent skin normalization')
    report['max_weight']=float(ww.max());report['affected_max_influences']=int(np.count_nonzero(ww[rows]>0,axis=1).max()) if len(rows) else 0
    new={**body,'bone_indices':ii,'bone_weights':ww,'_chest_weights_reference':(orig_i,orig_w)}
    return {**source,'meshes':{**source['meshes'],'Body':new},'chest_weights_report':report}
