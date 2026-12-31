"""Local, versioned edits of the canonical FBX. Never edit the source on disk.

Legacy vertex IDs and all unedited polygons survive. Each new control point is
recorded as a point on an original radial edge (not a nearest-neighbour copy).
Loop UVs and normals interpolate in their own ORIGINAL polygon corner charts.
Slider support below is a MORPH mask; it is unrelated to armature skinning.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
VERSION='hx.body.surface/4'
V1_COUNT=17497
CENTERS=(11295,13209)
A=.5                 # fraction from spoke root to outer ring
INSET_M=.00022        # slight physical recess at the new ring, at rest
AMPLITUDES={'CK_Detail_Big':.006,'CK_Detail_Small':0.}
EXPECTED=({11291,11292,11293,11294,11296,11298,11303,11310,11368},
          {13171,13172,13208,13210,13211,13212,13214,13217,13218})

@dataclass
class Plan:
    tri:np.ndarray
    parent:np.ndarray       # original triangle ordinal for each output triangle
    ca:np.ndarray           # old triangle-corner index at start of interpolation
    cb:np.ndarray           # old triangle-corner index at end of interpolation
    mix:np.ndarray
    spokes:np.ndarray
    affected:np.ndarray
    def corners(self,original):
        old=np.asarray(original)
        a=old[self.ca];b=old[self.cb]
        f=self.mix.reshape(self.mix.shape+(1,)*(a.ndim-self.mix.ndim))
        return ((1-f)*a+f*b).astype(old.dtype,copy=False)
    def points(self,old):
        return np.concatenate([old,(1-A)*old[self.spokes[:,0]]+A*old[self.spokes[:,1]]]).astype(old.dtype,copy=False)

def plan(original):
    original=np.asarray(original,np.int32);tri=original;f=len(original)
    corner_take=np.arange(original.size,dtype=np.int32).reshape(original.shape)
    changed=np.zeros(f,bool)
    extra={};spokes=[];which={}
    for center,expected in zip(CENTERS,EXPECTED):
        hits=np.flatnonzero((tri==center).any(1))
        ring=sorted(set(map(int,tri[hits].ravel()))-{center})
        if set(ring)!=expected or len(hits)!=len(ring):raise ValueError('Body v1 original nine-spoke pole mismatch')
        for v in ring:
            extra[(center,v)]=V1_COUNT+len(spokes);spokes.append((center,v))
        for row in hits:
            changed[row]=True;which[int(row)]=center
    # Preserve the 18 first-loop IDs. The canonical 9→17 transition has 26
    # cross-ring edges per side; bisect every one, in deterministic index order.
    for center,expected in zip(CENTERS,EXPECTED):
        second=set(expected)
        fourth=set(map(int,tri[np.isin(tri,list(second)).any(1)].ravel()))-second-{center}
        transition=np.flatnonzero(np.isin(tri,list(second)).any(1)&np.isin(tri,list(fourth)).any(1))
        edges=set()
        for row in transition:
            face=tri[row]
            if not all(v in second or v in fourth for v in face):raise ValueError('unexpected transition triangle')
            lone_set=second if sum(v in second for v in face)==1 else fourth
            c=next(int(v) for v in face if v in lone_set)
            which[int(row)]=c;changed[row]=True
            for v in face:
                if v!=c:edges.add(tuple(sorted((c,int(v)))))
        if len(edges)!=26 or len(transition)!=26:raise ValueError('expected 26 transition edges')
        for c,b in sorted(edges):
            extra[(c,b)]=extra[(b,c)]=V1_COUNT+len(spokes);spokes.append((c,b))
    reps=np.ones(f,np.int32)
    reps[list(which)]=3
    parent=np.repeat(np.arange(f),reps)
    nt=tri[parent].copy()
    ca=corner_take[parent].copy();cb=ca.copy();alpha=np.zeros_like(ca,np.float64)
    starts=np.cumsum(reps)-reps
    for row,c in which.items():
        j=int(starts[row]);old=tri[row];k=int(np.flatnonzero(old==c)[0])
        k1=(k+1)%3;k2=(k+2)%3;b=int(old[k1]);d=int(old[k2])
        u,v=extra[c,b],extra[c,d]
        nt[j:j+3]=[[c,u,v],[u,b,d],[u,d,v]]
        co=corner_take[row];C,X,Y=map(int,co[[k,k1,k2]])
        ca[j:j+3]=[[C,C,C],[C,X,Y],[C,Y,C]]
        cb[j:j+3]=[[C,X,Y],[X,X,Y],[X,Y,Y]]
        alpha[j:j+3]=[[0,A,A],[A,0,0],[A,0,A]]
    return Plan(nt,parent,ca,cb,alpha,np.array(spokes,np.int32),changed)

def weight_rings(original,pl):
    """Three material rings: inserted spoke midpoints, original pole neighbours,
    then the exact second hop in the canonical triangulation (17 vertices).
    The ring classification is topological, never a proximity-based selection.
    """
    rings={}
    for c,expected in zip(CENTERS,EXPECTED):
        inner=tuple(map(int,np.flatnonzero(pl.spokes[:,0]==c)+V1_COUNT))
        second=tuple(sorted(expected))
        fourth=tuple(sorted(set(map(int,original[np.isin(original,second).any(1)].ravel()))-set(second)-{c}))
        pairs=pl.spokes
        cross=(np.isin(pairs[:,0],second)&np.isin(pairs[:,1],fourth))|(np.isin(pairs[:,1],second)&np.isin(pairs[:,0],fourth))
        third=tuple(map(int,np.flatnonzero(cross)+V1_COUNT))
        if tuple(map(len,(inner,second,third,fourth)))!=(9,9,26,17):raise ValueError('unexpected ring cardinality')
        for ring in (inner,second,third,fourth):
            e=pl.tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2)
            e=np.unique(np.sort(e[np.isin(e,ring).all(1)],axis=1),axis=0)
            if len(e)!=len(ring) or any(np.count_nonzero(e==v)!=2 for v in ring):raise ValueError('ring not closed')
        rings[c]=(inner,second,third,fourth)
    return rings


def round_positions(mesh,q):
    """Round the actual composed shape, not just an emergency single key.
    Tangential circle regularization preserves each vertex's normal depth and
    all material IDs. Check winding/area against the original evaluated surface;
    reduce the adjustment continuously if an extreme shape would fold.
    """
    if 'round_rings' not in mesh:return q
    out=q.copy();tri=mesh['triangles']
    for c,rings in mesh['round_rings'].items():
        normals=q[tri[(tri==c).any(1)]]
        n=np.cross(normals[:,1]-normals[:,0],normals[:,2]-normals[:,0]).sum(0)
        n=n/max(np.linalg.norm(n),1e-12);u=np.cross([0.,0.,1.],n);u=u/max(np.linalg.norm(u),1e-12);v=np.cross(n,u)
        xy=(q-q[c])@np.column_stack((u,v));target=xy.copy()
        mask=np.zeros(len(q),bool)
        for ring in rings[:3]:
            ids=np.asarray(ring,int);mask[ids]=True
            ang=np.arctan2(xy[ids,1],xy[ids,0]);order=np.argsort(ang);ids=ids[order];ang=ang[order]
            radius=np.linalg.norm(xy[ids],axis=1).mean();step=2*np.pi/len(ids)
            phase=float(np.mean(ang-np.arange(len(ids))*step))
            th=phase+np.arange(len(ids))*step
            target[ids]=radius*np.column_stack((np.cos(th),np.sin(th)))
        off=(target-xy)@np.stack((u,v));patch=tri[mask[tri].any(1)]
        raw=q[patch];a=np.cross(raw[:,1]-raw[:,0],raw[:,2]-raw[:,0]);al=np.linalg.norm(a,axis=1)
        for gain in (1.,.8,.6,.4,.2,.1,0.):
            test=q+gain*off;p=test[patch];b=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]);bl=np.linalg.norm(b,axis=1)
            if np.all(np.sum(a*b,axis=1)>=.2*al*bl) and np.all(bl>=.18*al):
                out[mask]=test[mask];break
    return out

def directions(rest,tri):
    """Average oriented area normal of the material pole, enforce exact pair symmetry."""
    ns=[]
    for c in CENTERS:
        f=tri[(tri==c).any(1)];p=rest[f]
        n=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]).sum(axis=0)
        ns.append(n/np.linalg.norm(n))
    mirror=np.array([-1,1,1])
    n=ns[0]+ns[1]*mirror;n/=np.linalg.norm(n)
    if n[1]>=-.5:raise ValueError('unexpected anterior normal orientation')
    return {CENTERS[0]:n,CENTERS[1]:n*mirror}

def _extend_skin(ii,ww,spokes):
    ids=[];weights=[]
    for c,b in spokes:
        merged={}
        for row,f in ((c,1-A),(b,A)):
            for j,w in zip(ii[row],ww[row]):
                if w>0:merged[int(j)]=merged.get(int(j),0)+f*float(w)
        pairs=sorted(merged.items(),key=lambda p:(-p[1],p[0]))
        # Deliberately do not truncate influences. All 18 audited points fit.
        if not 1<=len(pairs)<=4 or abs(sum(w for j,w in pairs)-1)>2e-6:raise ValueError('invalid interpolated skin')
        pairs+= [(0,0.)]*(4-len(pairs))
        ids.append([p[0] for p in pairs]);weights.append([p[1] for p in pairs])
    return np.vstack((ii,np.asarray(ids,dtype=ii.dtype))),np.vstack((ww,np.asarray(weights,dtype=ww.dtype)))

def migrate(body):
    """Migrate AFTER validating original FBX/rig89 rest hash & old weight folding."""
    old=body['rest'];ot=body['triangles'];pl=plan(ot);dirs=directions(old,ot)
    if len(old)!=V1_COUNT:raise ValueError('Body surface v2 needs canonical v1 order')
    rest=pl.points(old)
    for j,(c,b) in enumerate(pl.spokes[:18]):rest[V1_COUNT+j]-=INSET_M*dirs[c]
    out={**body,'rest':rest,'triangles':pl.tri,'triangle_material':body['triangle_material'][pl.parent],
         'deltas':{k:pl.points(d) for k,d in body['deltas'].items()},'body_topology':VERSION}
    rings=weight_rings(ot,pl)
    out['round_rings']=rings
    for name,amp in AMPLITUDES.items():
        d=np.zeros_like(out['deltas'][name])
        for c,(inner,second,third,fourth) in rings.items():
            d[[c,*inner]]=amp*dirs[c]
            d[list(second)]=.9*amp*dirs[c]
            d[list(third)]=.2*amp*dirs[c]
        out['deltas'][name]=d
    for prefix in ('','legacy_'):
        a,b=prefix+'bone_indices',prefix+'bone_weights'
        if a in body:out[a],out[b]=_extend_skin(body[a],body[b],pl.spokes)
    out['triangles_by_material']={i:pl.tri[out['triangle_material']==i] for i in np.unique(out['triangle_material'])}
    if 'object' in body:_layout(out,body,pl)
    return out

def _unit(v):
    return v/np.maximum(1e-12,np.linalg.norm(v,axis=-1,keepdims=True))

def _layout(out,old,pl):
    """Use original n-gons outside the edited patches (including 14k editable quads).
    Only affected polygons are locally triangulated to retain deterministic
    connectivity. Record donor corner IDs for every resulting loop."""
    me=old['object'].data
    owner=np.array([tr.polygon_index for tr in me.loop_triangles],np.int32)
    oldtl=old['triangle_loops'].ravel()
    a=oldtl[pl.ca];b=oldtl[pl.cb];owner2=owner[pl.parent]
    patch=set(map(int,owner[pl.affected]));src_poly=[];poly=[];ca=[];cb=[];f=[];triloops=[]
    for i,p in enumerate(me.polygons):
        if i in patch:
            # Original mesh traversal is polygon-major; preserve it globally.
            start,end=np.searchsorted(owner2,i),np.searchsorted(owner2,i,side='right')
            for j in range(start,end):
                startloop=len(ca);poly.append(tuple(map(int,pl.tri[j])));src_poly.append(i)
                ca.extend(a[j]);cb.extend(b[j]);f.extend(pl.mix[j])
                triloops.append((startloop,startloop+1,startloop+2))
        else:
            startloop=len(ca);poly.append(tuple(p.vertices));src_poly.append(i)
            loops=list(p.loop_indices);ca.extend(loops);cb.extend(loops);f.extend([0]*len(loops))
            for j in range(np.searchsorted(owner,i),np.searchsorted(owner,i,side='right')):
                triloops.append(startloop+old['triangle_loops'][j]-p.loop_start)
    ca=np.asarray(ca);cb=np.asarray(cb);f=np.asarray(f)[:,None]
    def corners(buf):return ((1-f)*buf[ca]+f*buf[cb]).astype(buf.dtype)
    out['polygons']=poly;out['source_polygons']=np.asarray(src_poly,np.int32)
    out['loop_vertices']=np.fromiter((v for p in poly for v in p),np.int32,count=len(ca))
    out['triangle_loops']=np.asarray(triloops,np.int32)
    if not np.array_equal(out['loop_vertices'][out['triangle_loops']],out['triangles']):
        raise ValueError('local surface migration changed unrelated tessellation')
    out['uvs']={k:corners(uv) for k,uv in old['uvs'].items()}
    out['corner_normals']=corners(old['corner_normals']); mixed=f[:,0]!=0
    out['corner_normals'][mixed]=_unit(out['corner_normals'][mixed])
    out['normals']=_unit(pl.points(old['normals']))
    out['raw_normal_deltas']={k:pl.points(d) for k,d in old['raw_normal_deltas'].items()}

def baked_mesh(m):
    """Rebuild only the Body object; original FBX asset and unrelated objects stay immutable."""
    import bpy
    orig=m['object'].data
    me=bpy.data.meshes.new(orig.name+' Surface4')
    me.from_pydata(m['world'].tolist(),[],m['polygons'])
    for material in orig.materials:me.materials.append(material)
    def polygon_field(key,dtype):
        v=np.empty(len(orig.polygons),dtype=dtype);orig.polygons.foreach_get(key,v)
        me.polygons.foreach_set(key,np.ascontiguousarray(v[m['source_polygons']]))
    polygon_field('material_index',np.int32);polygon_field('use_smooth',np.bool_)
    for layer in orig.uv_layers:
        dst=me.uv_layers.new(name=layer.name,do_init=False)
        dst.data.foreach_set('uv',np.ascontiguousarray(m['uvs'][layer.name],dtype=np.float32).ravel())
        dst.active_render=layer.active_render
    me.uv_layers.active_index=orig.uv_layers.active_index
    sharp=set(tuple(sorted(e.vertices)) for e in orig.edges if e.use_edge_sharp)
    seam=set(tuple(sorted(e.vertices)) for e in orig.edges if e.use_seam)
    for e in me.edges:
        key=tuple(sorted(e.vertices))
        if key in sharp:e.use_edge_sharp=True
        if key in seam:e.use_seam=True
    me.update()
    return me
