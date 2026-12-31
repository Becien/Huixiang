"""Operate on a generated template in a separate Blender process. No source overwrite."""
import sys,runpy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if __name__=='__main__':runpy.run_path(str(ROOT/'runtime_source_bootstrap.py'))['install'](ROOT)
sys.path.insert(0,str(ROOT))
import bpy, numpy as np, json, hashlib
from mathutils.bvhtree import BVHTree
from mathutils import Vector
from face53 import common,service
from native53.state import validate_preset
from native53.geometry import MESH_NAMES
from contour12 import solver,attachments

def world(o):
    m=np.asarray(o.matrix_world,dtype=float)
    a=np.empty((len(o.data.vertices),3),np.float32)
    o.data.vertices.foreach_get('co',a.ravel())
    return (a@m[:3,:3].T+m[:3,3])*1000.

def write(o,a,b):
    v=o.data.vertices
    m=np.linalg.inv(np.array(o.matrix_world,dtype='d'))
    buf=np.empty((len(v),3),dtype=np.float32);v.foreach_get('co',buf.ravel())
    use=np.any(b!=a,axis=1)
    buf[use]=(b[use]*.001)@m[:3,:3].T+m[:3,3]
    v.foreach_set('co',buf.ravel());o.data.update();bpy.context.view_layer.update()

def triangles(o):
    m=o.data;m.calc_loop_triangles()
    return np.array([t.vertices[:] for t in m.loop_triangles],dtype=np.int32)

def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
def seal(objs,rig):
    ret={}
    for name,o in objs.items():
        d=o.data;uv={}
        for layer in d.uv_layers:
            buf=np.empty(len(d.loops)*2,dtype=np.float32)
            layer.data.foreach_get('uv',buf);uv[layer.name]=digest(buf)
        ret[name]=dict(uv=uv,groups=[g.name for g in o.vertex_groups],
            materials=[k.name for k in o.material_slots],
            poly=digest(np.array([(p.loop_start,p.loop_total,p.material_index) for p in d.polygons],dtype='<i4')),
            loops=digest(np.array([l.vertex_index for l in d.loops],dtype='<i4')),
            weights=digest(np.array([(v.index,g.group,g.weight) for v in d.vertices for g in v.groups],dtype='<f8')),
            matrix=digest(np.asarray(o.matrix_world,dtype='<f8')),position=digest(world(o)) if name not in ('Face',*attachments.TRACK) else 'editable')
    ret['rig']={b.name:[b.parent.name if b.parent else None,digest(np.array(b.matrix_local)),digest(np.array(rig.pose.bones[b.name].matrix_basis))] for b in rig.data.bones}
    return ret

def bvh(v,t):return BVHTree.FromPolygons(v.tolist(),t.tolist(),all_triangles=True,epsilon=0.)
def internal(tree,t):
    ids=list(map(set,t))
    return {(a,b)for a,b in tree.overlap(tree) if a<b and ids[a].isdisjoint(ids[b])}

def ear_support(points,tri,ear,ear_tri):
    # The ordinary sliders may bring a new triangle into the ear's actual
    # contact zone. Freeze it together with its reciprocal counterpart.
    eye=bvh(points,tri);shell=bvh(ear,ear_tri)
    fixed=set()
    for xyz in ear:
        hit=eye.find_nearest(Vector(xyz),2.5)
        if hit[0] is not None:fixed.update(tri[hit[2]])
    for i,xyz in enumerate(points):
        if shell.find_nearest(Vector(xyz),2.5)[0] is not None:fixed.add(i)
    d=solver.fields()
    keep=np.isin(d['used'],list(fixed))
    keep|=d['pair']&keep[d['mirror']]
    return d['used'][keep&~d['hard']].astype(int).tolist()

def safe_pairs(before,after,T,parts,original):
    old,new=bvh(before,T),bvh(after,T)
    a,b=internal(old,T),internal(new,T)
    pairs={'Face':{'source':len(a),'after':len(b),'added':len(b-a)}}
    support=set()
    for name,o in parts.items():
        if name=='Face':continue
        q=world(o);tt=triangles(o);ref=bvh(q,tt)
        ao=set(old.overlap(bvh(original[name],tt)));bo=set(new.overlap(ref))
        pairs[name]=dict(source=len(ao),after=len(bo),added=len(bo-ao))
        if name=='PointedEars':
            for pt in q:
                hit=old.find_nearest(Vector(pt),2.5)
                if hit[0] is not None:support.update(T[hit[2]])
            for j,p in enumerate(before):
                if ref.find_nearest(Vector(p),2.5)[0] is not None:support.add(j)
    ear=float(np.max(np.linalg.norm((before-after)[list(support)],axis=1))) if support else 0.
    return pairs,len(support),ear

def obtain():
    scene=bpy.context.scene
    parts={o.get('native53_role'):o for o in scene.objects if o.type=='MESH' and o.get('native53_role') in MESH_NAMES}
    rigs=[o for o in scene.objects if o.type=='ARMATURE']
    if set(parts)!=set(MESH_NAMES) or len(rigs)!=1:
        raise ValueError('需要全套原生九件和受支持的 53/89 骨的真实普通模板。')
    from native53.rig_profile import identify
    identify(rigs[0],scene)
    return parts,rigs[0]

