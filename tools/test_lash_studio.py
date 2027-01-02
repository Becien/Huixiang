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
from atelier13 import rim_surface, rim_target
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
                    {'wingX':True}, {'arch':.041}, {'seat':-.016}, {'tufts':[{'kind':'upper','section':'other'}]},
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

def stroke_turns(piece):
    def measures(key):
        line=piece['v'][piece['zones'][key]][:,[0,2]]
        d=np.diff(line,axis=0)
        return np.abs(np.rad2deg(np.diff(np.unwrap(np.arctan2(d[:,1],d[:,0])))))
    return measures('01 贴眼边'),measures('02 外轮廓')

def interpolation(a,b):
    # Signed XZ area over a linearly driven shape-key interval is quadratic.
    # Check the interior extremum as well as the two stored key frames.
    def area(v):
        i,j,k=v[a['t']].transpose(1,0,2)
        return -np.cross(j-i,k-i)[:,1]
    lo,hi=area(a['v']),area(b['v'])
    quadratic=2.*(lo+hi-2.*area(.5*(a['v']+b['v'])))
    linear=hi-lo-quadratic
    station=np.clip(-linear/np.where(quadratic>0.,2.*quadratic,1.),0.,1.)
    require(np.min(np.minimum(np.minimum(lo,hi),lo+station*(linear+station*quadratic)))>0.,
            a['name']+' closure interpolation')

def extreme_profiles(face,rings):
    configs=[{},*({k:x} for k in ('weight','angle','length') for x in (-1.,1.))]
    configs.extend({'eyes':{'right':{k:x}}} for k in ('seat','arch','pivot','hook','wingZ','toe','wingX')
                   for x in cuts.LIMITS[k])
    turns=[]
    for k in cuts.STYLES:
        for patch in configs:
            guide=schema.lash_guide(dict(style=k,**patch))
            previous={}
            for phase in (0.,.25,.5,.75,1.):
                for part in lash_form.generate(face,rings,guide,closure=phase)['pieces']:
                    name=part['name']
                    if name not in ('上睫.L','下睫.L'):continue
                    check_mesh(part)
                    if name in previous:interpolation(previous[name],part)
                    previous[name]=part
                    if name!='上睫.L':continue
                    a,b=stroke_turns(part)
                    # Station 23 is the deliberately sharp wing. Tufts have
                    # their own topology and must never be counted as kinks.
                    tip=int(np.flatnonzero(np.isclose(lash_form.UP,1.))[0])-1
                    head=max(a[:7].max(),b[:7].max())
                    wing=np.delete(b,tip)[17:].max()
                    require(head<19. and wing<50.,f'{k} at {phase} {patch}: toe {head}, wing {wing}')
                    turns.append((head,wing))
    print('PASS profile endpoints',len(turns),'peak toe / non-tip wing degrees',np.max(turns,axis=0).round(3),flush=True)

def inspect_recipe(session,file):
    """Read settings only. No source blend, editing session or external output directory."""
    doc=manual_recipe.loads(file.read_text('utf-8-sig'))
    session.import_recipe(doc)
    actual=session.current['stage']
    require(actual['report']['cold_read'],'recipe cold read')
    rings=fields13.phys_rings(schema.params())
    face=actual['mesh']['Face']
    rim_surface.check(face,rings)
    guide=actual['recipe'].get('lashGuide',{})
    require('eyes' in guide,'a studio lash preset is required')
    rows=[]
    for t in (0.,.25,.5,.75,1.):
        mesh=lash_form.generate(face,rings,guide,closure=t)
        for p in mesh['pieces']:
            check_mesh(p)
            if p['label']!='上睫':continue
            inner,outer=stroke_turns(p)
            rows.append([inner[:7].max(),outer[:7].max(),np.delete(outer,22).max()])
    turns=[np.rad2deg(rim_surface.angles(face[ids][:,[0,2]]*[s,1.])).min()
           for ids,s in zip(rings,(-1.,1.))]
    report=session.lash_source(session.generation)
    require(report['verified'] and report['blinkTested'],'lash source readback')
    print('PASS recipe',guide['style'],'min rim degrees',np.round(turns,3),
          'max toe inner/outer, non-tip turn',np.max(rows,axis=0).round(3),
          'gap mm',round(actual['report']['rim_max_mm'],6),'triangles',report['triEquivalent'])

def target_checks(session):
    stamp=session.generation
    source=session.current['seed']['mesh']['Face']
    info=rim_design.details(source)
    for edge in rim_field.EDGES:
        wanted={'edge':edge,'bow_mm':info['right']['segments'][edge]['bow_mm']+.08}
        out=rim_target.solve(session,stamp,{},'right',wanted)
        require(out['boundaries']['left']['xyz_mm']==rim_design.details(source.round(5))['left']['xyz_mm'],'target leaked')
        require(abs(out['boundaries']['right']['segments'][edge]['bow_mm']-wanted['bow_mm'])<=.002,'arc target missed')
    require(stamp==session.generation,'target preview wrote state')

def protected_roundtrip(session):
    """Both old and new eye contours must survive locked lower-face edits."""
    from atelier13 import lower_core
    seed=session.current['seed']
    legacy=session._seed(session.current['ordinary'],legacy_rim=True)
    rings=fields13.phys_rings(schema.params())
    require(not np.array_equal(legacy['mesh']['Face'][rings],seed['mesh']['Face'][rings]),'no distinct historical anchor')
    for item in (seed,legacy):
        locked=lower_core.make(item,{'lipWidth':.12})
        session.import_recipe(locked)
        actual=session.current['stage']
        require(actual['report']['cold_read'] and actual['report']['lowerFace']['protected'],'protected replay')
        require(np.array_equal(item['mesh']['Face'][rings],actual['mesh']['Face'][rings]),'drifting locked rim')
        require(actual['recipe']==locked,'locked recipe changed')
    # A mismatched hash must fail after both candidates; do not replace a
    # portrait with a fresh lock on another anchor.
    stamp=session.generation
    locked['lowerFace']['anchor']='0'*64
    try:session.import_recipe(locked)
    except ValueError:pass
    else:raise AssertionError('accepted wrong protected rim')
    require(stamp==session.generation,'failed anchor changed session')
    session.start('Base')
    print('PASS protected replay both anchors and wrong-SHA rejection',flush=True)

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
        return rim_surface.project(seed['evaluate'](x)[0],rings)
    for k,p in rim_field.PRESETS.items():poses[k]=evaluate(p)
    if deep:
        extreme_profiles(face,rings)
        for name in seed['keys']:
            if name.startswith(('rim4.','rim4diff.','curve.')):
                for s in (-1,1):poses[name+str(s)]=evaluate({name:s})
        for key in list(rim_field.CATALOG)[1:]:
            for sign in (-1.,1.):
                for side in ('left','right'):
                    _,edge,prop=key.split('.')
                    data=rim_design.pair({},side,edge,{prop:sign})
                    q=evaluate(data)
                    opposite=rings[int(side=='left')]
                    require(np.allclose(q[opposite],face[opposite],atol=1.e-8,rtol=0.),'independent rim '+key)
                    rim_surface.check(q,rings)
        for style,values in cuts.RIM_EXAMPLES.items():
            poses['paired'+style]=evaluate(values)
        rng=np.random.default_rng(116)
        for index in range(12):
            data={k:float(rng.uniform(-.45,.45)) for k in seed['keys']
                  if k.startswith(('rim4.','curve.','rim4diff.'))}
            poses['combined'+str(index)]=evaluate(data)
    for label,q in poses.items():
        rim_surface.check(q,rings)
        rim_surface.check((q*.001).astype('f').astype('d')*1000.,rings)
        require(np.array_equal(rim_surface.project(q,rings),q),'projection drift '+label)
    require(np.array_equal(evaluate({}),face),'rim reset')
    for k in cuts.STYLES:
        g=schema.lash_guide({'style':k})
        neutral=lash_form.generate(face,rings,g)
        sample=trial_parts.generate(face,rings,lash=g)['Lashes']
        require(all(np.array_equal(neutral[f],sample[f]) for f in ('v','t','rgb')),k+' preview mismatched')
        for side,chart in neutral['charts'].items():
            require(len(chart['rim'])==26 and {'arch','seat'}<={n['id'] for n in chart['nodes']},'missing controls')
        for axis in ('arch','seat'):
            variants=[]
            for endpoint in cuts.LIMITS[axis]:
                change=cuts.merge(g,dict(edit={axis:endpoint}),'right')
                variant=lash_form.generate(face,rings,schema.lash_guide(change))
                require(np.array_equal(variant['t'],neutral['t']),axis+' topology')
                for original,part in zip(neutral['pieces'],variant['pieces'],strict=True):
                    check_mesh(part)
                    if part['eye']=='left' or part['label']=='下睫':
                        require(np.array_equal(part['v'],original['v']),axis+' leaked')
                    if part['name']=='上睫.L':
                        variants.append(part['v'][part['zones']['01 贴眼边']])
                reset=cuts.merge(change,dict(edit={axis:0.}),'right')
                require(np.array_equal(neutral['v'],lash_form.generate(face,rings,reset)['v']),axis+' reset')
            require(np.linalg.norm(variants[0]-variants[1],axis=1).max()>1.,axis+' ineffective')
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
                if label=='neutral':
                    for item in alt['pieces']:
                        if item['label']=='上睫':
                            a,b=stroke_turns(item)
                            require(max(a[:7].max(),b[:7].max())<16.,k+' toe kink')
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
    parser.add_argument('--read-recipe',type=Path,help='cold read one studio recipe in a disposable work directory')
    parser.add_argument('--anchors',action='store_true',help='verify current and legacy protected-face anchors')
    parser.add_argument('--blender',default=os.environ.get('BLENDER_BIN') or shutil.which('blender'))
    a=parser.parse_args();controls()
    if not (a.geometry or a.deep or a.write_samples or a.read_recipe or a.anchors):return
    require(a.blender and Path(a.blender).is_file(),'pass --blender')
    with tempfile.TemporaryDirectory(prefix='hx-lash-probe-') as d:
        session=Portrait(SimpleNamespace(work=d,blender=a.blender))
        if a.read_recipe:inspect_recipe(session,a.read_recipe)
        if not (a.geometry or a.deep or a.write_samples or a.anchors):return
        session.start('Base')
        if a.anchors:protected_roundtrip(session)
        seed=session.current['seed']
        require(seed['report']['bones']==89 and seed['report']['cold_read'],'unverified Base')
        if a.geometry or a.deep:
            target_checks(session)
            print('GEOMETRY PAIRS',geometry(seed,a.deep),flush=True)
        if a.write_samples:export_samples(session,a.write_samples.resolve(),a.paired)
if __name__=='__main__':main()
