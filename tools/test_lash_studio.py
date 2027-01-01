"""Headless Human89 lash checks. Only creates temporary portraits, never opens a user project."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Face53_Studio'))
from atelier13 import fields13, lash_form, lash_profiles as cuts, manual_recipe, rim_field, rim_design, schema, trial_bridge, trial_parts
from atelier13.session import Portrait
from face53 import common

def require(ok,message):
    if not ok:raise AssertionError(message)

def controls():
    for style in cuts.STYLES:
        raw={'style':style}
        guide=schema.lash_guide(raw)
        require(schema.lash_guide(guide)==guide,'canonical snapshot '+style)
        require(guide['eyes']['left'] is not guide['eyes']['right'],'alias eyes')
        require(guide['eyes']['left']['upper'] is not guide['eyes']['right']['upper'],'alias handles')
        change=cuts.merge(guide,dict(edit={'showLower':False,'tufts':[]}), 'left')
        edited=schema.lash_guide(change)
        require(not edited['eyes']['left']['tufts'] and guide['eyes']['right']==edited['eyes']['right'],'independent edit')
        require('eyes' not in schema.lash_guide(cuts.merge(guide,dict(style='swept'),'both')),'legacy switch')
        require(cuts.eyes(style,{})==guide['eyes'],'preset changed')
    for invalid in ({'upper':[.02]}, {'upper':[.02]*4+[float('nan')]}, {'start':.55,'end':.59},
                    {'wingX':True}, {'tufts':[{'kind':'upper','section':'other'}]},
                    {'tufts':[{'kind':'lower'}]*17},{'tufts':[{'kind':'lower'}]*2},
                    {'tufts':[{'kind':'upper','dx':0,'dz':0}]},{'showLower':1},{'point':'no'}):
        try:schema.lash_guide({'style':'flight','eyes':{'right':invalid}})
        except ValueError:continue
        raise AssertionError('accepted malformed '+repr(invalid))
    print('PASS canonical, isolated, bounded, legacy-compatible settings',flush=True)

def check_mesh(item):
    v,t=item['v'],item['t']
    require(np.isfinite(v).all() and v.ndim==2 and v.shape[1]==3,item['name']+' invalid vertex')
    require(len(np.unique((v*.001).astype('f'),axis=0))==len(v),item['name']+' collapsed pair')
    require(np.array_equal(np.unique(t),np.arange(len(v))),item['name']+' unused vertex')
    edges=np.stack([t,np.roll(t,-1,1)],axis=-1).reshape(-1,2)
    require(len(set(map(tuple,edges)))==len(edges),item['name']+' incoherent winding')
    e,c=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
    require(c.max()<=2 and len(v)-len(e)+len(t)==1,item['name']+' topology')
    if item.get('section',2)>2:require((c==1).sum()==item['section'],'wrong blade section')
    a,b,d=v[t].transpose(1,0,2);n=np.cross(b-a,d-a)
    require(np.linalg.norm(n,axis=1).min()>1.e-9,item['name']+' degenerate triangle')
    if item['label'] in ('上睫','下睫'):
        require(n[:,1].max()<0,item['name']+' folded band')

def check_lid_depth(reference,covers):
    # Check a mix of triangle centres and edge midpoints in projection. A
    # positive gap would let the eye break through the closed eyelid.
    for c in covers:
        triangles=c['v'][c['t']]
        a=np.concatenate([triangles.mean(axis=1),triangles[::3,:2].mean(axis=1)])
        local=reference[c['eye']]
        depth=local.depth(a[:,0],a[:,2],np.inf)
        require(np.all(a[:,1]<depth+.001),c['name']+' eye leaked through '+str(round(float((a[:,1]-depth).max()),4)))

def geometry(seed,deep=False):
    face=seed['mesh']['Face'];rings=fields13.phys_rings(schema.params())
    poses={'neutral':face}
    def evaluate(d):
        x=np.array([d.get(k,0.) for k in seed['keys']])
        return seed['evaluate'](x)[0]
    for k,p in rim_field.PRESETS.items():poses[k]=evaluate(p)
    if deep:
        for name in seed['keys']:
            if name.startswith(('rim4.','rim4diff.','curve.')):
                for s in (-1,1):poses[name+str(s)]=evaluate({name:s})
    for k in cuts.STYLES:
        g=schema.lash_guide({'style':k})
        neutral=lash_form.generate(face,rings,g)
        sample=trial_parts.generate(face,rings,lash=g)['Lashes']
        require(all(np.array_equal(neutral[f],sample[f]) for f in ('v','t','rgb')),k+' preview mismatched')
        for side,chart in neutral['charts'].items():
            require(len(chart['rim'])==26 and len(chart['nodes'])>=8,'missing controls')
        # Lid covers depend on the rim, independent of the lash style.
        for label,p in poses.items():
            mesh=lash_form.generate(p,rings,g)
            require(np.array_equal(mesh['t'],neutral['t']),k+' topology changed on '+label)
            for item in mesh['pieces']:check_mesh(item)
            if label!='neutral':require(np.any(abs(mesh['v']-neutral['v'])>1.e-6),'disconnected '+label)
            if label not in ('neutral','sharp','classic','soft'):continue
            if k=='lune':
                orbit=trial_parts.generate(p,rings,g)['Eyes']
                lens=orbit['v'][orbit['t']]
                ref={s:trial_parts._Skin(lens[lens[:,0,0]*sign>0]) for s,sign in zip(('left','right'),(-1,1))}
                previous=lash_form.generate(p,rings,g,covers=True)['covers']
            for t in (.25,.5,.75,.9,.98,1.):
                alt=lash_form.generate(p,rings,g,closure=t,covers=True)
                require(np.array_equal(alt['t'],mesh['t']),'blink topology')
                for item in alt['pieces']:check_mesh(item)
                if k=='lune' and t in (.25,.5,.75,1.):
                    check_lid_depth(ref,alt['covers'])
                    check_lid_depth(ref,[dict(a,v=(a['v']+b['v'])*.5) for a,b in zip(previous,alt['covers'])])
                    previous=alt['covers']
                for j in [0,2]:
                    upper,lower=alt['covers'][j:j+2]
                    if t==1.:
                        a=upper['v'][upper['zones']['活动边']]
                        b=lower['v'][lower['zones']['活动边']]
                        require(np.allclose(a,b,atol=1.e-6),'lid closure')
        isolated=cuts.merge(g,{'edit':{'tufts':[],'showLower':False}},'left')
        new=lash_form.generate(face,rings,schema.lash_guide(isolated))
        require([p['name'] for p in new['pieces'] if p['eye']=='left']==['上睫.R'],'suppression')
        r0=[p for p in neutral['pieces'] if p['eye']=='right']
        r1=[p for p in new['pieces'] if p['eye']=='right']
        for a,b in zip(r0,r1,strict=True):require(np.array_equal(a['v'],b['v']),'edit leaked to other side')
        print('PASS',k,len(poses),'sockets, closure and independent editing',flush=True)
    return len(poses)*len(cuts.STYLES)

def export_samples(session,dest,paired=False):
    dest.mkdir(parents=True,exist_ok=False)
    rows=[]
    for k in list(cuts.STYLES) if paired else [*cuts.STYLES,'split']:
        stamp=session.generation
        args=dict(lashes={'style':k},preset='lash' if paired else None)
        pre=rim_design.design(session,stamp,**args)
        if paired:require(pre['values']==cuts.RIM_EXAMPLES[k],'paired parameter scope')
        else:require(pre['values']==session.current['stage']['recipe']['values'],'selection changed the rim')
        require(session.generation==stamp,'preview wrote state')
        r=rim_design.design(session,stamp,commit=True,**args)
        require(pre['lashGuide']==r['lashGuide'],'preview/committed styles')
        doc=session.current['stage']['recipe']
        bundle=manual_recipe.pack(doc)
        require(manual_recipe.unpack(json.loads(json.dumps(bundle)))==doc,'portable recipe')
        obj=session.lash_source(r['stamp'])
        require(obj['verified'] and session.generation==r['stamp'],'export did not verify')
        if k in cuts.STYLES:
            require(obj['blinkTested'],'no blink re-open check')
            folder=dest/(k+'_'+cuts.STYLES[k])
            shutil.copytree(obj['folder'],folder)
            common.atomic_json(folder/'Portrait.hx.json',bundle)
            rows.append(dict(style=k,name=cuts.STYLES[k],triangles=obj['triEquivalent'],file=folder.name+'/Lashes.blend'))
        print('PASS cold read',k,obj.get('triEquivalent',2*obj['quads']),'tris',flush=True)
    common.atomic_json(dest/'index.json',rows)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--geometry',action='store_true')
    parser.add_argument('--deep',action='store_true')
    parser.add_argument('--paired',action='store_true',help='also use the matching sockets for the exported examples')
    parser.add_argument('--write-samples',type=Path)
    parser.add_argument('--blender',default=os.environ.get('BLENDER_BIN') or shutil.which('blender'))
    a=parser.parse_args();controls()
    if not (a.geometry or a.deep or a.write_samples):return
    require(a.blender and Path(a.blender).is_file(),'pass --blender')
    with tempfile.TemporaryDirectory(prefix='hx-lash-probe-') as d:
        session=Portrait(SimpleNamespace(work=d,blender=a.blender))
        session.start('Base')
        seed=session.current['seed']
        require(seed['report']['bones']==89 and seed['report']['cold_read'],'unverified Base')
        if a.geometry or a.deep:print('GEOMETRY PAIRS',geometry(seed,a.deep),flush=True)
        if a.write_samples:export_samples(session,a.write_samples.resolve(),a.paired)
if __name__=='__main__':main()
