# SPDX-License-Identifier: GPL-3.0-or-later
"""A fixed open head surface derived from the authenticated solver cage.
The private scale proxy is never drawn or written to a production mesh.
All indices below belong exclusively to this version of the Human89 Face.
"""
import hashlib,json
import numpy as np

SCHEMA='hx.open-head/1'
CLOSED='15ec0192f95c9f41b3e9423b6b2b8f9e548160516ff90df916093bda2e9dbab9'
OPEN='2e2cee3b945491bad7e6cfdbd2342dd3c4b6161ab12ee04a26a1181cebc521c2'
SEAM=(774,775,777,783,784,974,976,979,982,987,990,1049,1050,1051,971,969,968,967,903,899,895,892,889,885,886,1079,1056,1054)
SKIP=(2054,2542)
KEEP=np.r_[0:1080,1311:1351]
RETAIN=np.r_[0:2054,2542:2618]
MAP=np.full(1351,-1,np.int32);MAP[KEEP]=np.arange(len(KEEP),dtype=np.int32)
for a in (KEEP,RETAIN,MAP):a.flags.writeable=False


def require(value,message):
    if not value:raise ValueError('Open head: '+message)


def digest(t):
    return hashlib.sha256(np.ascontiguousarray(t,dtype='<i4').tobytes()).hexdigest()


def validate(t):
    t=np.asarray(t)
    require(t.shape==(2130,3) and digest(t)==OPEN,'unexpected production layout')
    edges,counts=np.unique(np.sort(np.vstack([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]),1),axis=0,return_counts=True)
    outer=set(map(tuple,edges[counts==1]))
    require(all(tuple(sorted((i,j))) in outer for i,j in zip(SEAM,SEAM[1:]+SEAM[:1])),'hair rim was altered')
    require(len(np.unique(t))==1120 and t.max()==1119 and t.min()==0,'loose or invalid vertices')


def display(t):
    """The editor keeps its indexed vertex buffers but never submits the proxy triangles."""
    t=np.asarray(t)
    require(t.shape==(2618,3) and digest(t)==CLOSED,'wrong derived cage topology')
    visible=t[RETAIN]
    require((MAP[visible]>=0).all(),'proxy intersects the face')
    return visible


def materialize(obj):
    """Run only on the export / preview copy, after the neck refit. Preserve surviving loop data."""
    import bpy
    from .neck_surface import _coords,_weights,_triangles
    old=obj.data
    require(obj.type=='MESH' and obj.mode=='OBJECT' and not old.shape_keys and
            old.get('huixiang_derived_surface')=='hx.neck.surface/3' and len(old.vertices)==1351,
            'expected the verified neutral collar')
    original,oldloops,owners=_triangles(old)
    triangles=MAP[display(original)]
    validate(triangles)
    removed=set(owners[slice(*SKIP)])
    require(len(removed)==244 and not removed.intersection(owners[RETAIN]),'unexpected cap polygon provenance')
    xyz=_coords(old.vertices,'co')
    uv={layer.name:(_coords(layer.data,'uv',2),layer.active_render) for layer in old.uv_layers}
    rest=old.attributes.get('.face53_rest_v1')
    slots=[(s.link,s.material) for s in obj.material_slots]
    sharp={tuple(sorted(MAP[list(edge.vertices)])) for edge in old.edges if edge.use_edge_sharp}
    weights=_weights(obj);names=tuple(g.name for g in obj.vertex_groups)
    polygons=[p for p in old.polygons if p.index not in removed]
    loops=np.asarray([i for p in polygons for i in p.loop_indices],dtype=int)
    normals=_coords(old.corner_normals,'vector')[loops]
    mesh=bpy.data.meshes.new(old.name+'_open')
    try:
        mesh.from_pydata(xyz[KEEP].tolist(),[],[MAP[list(p.vertices)].tolist() for p in polygons])
        mesh.update()
        for _,mat in slots:mesh.materials.append(mat)
        for oldp,p in zip(polygons,mesh.polygons):
            p.material_index=oldp.material_index;p.use_smooth=oldp.use_smooth
        for name,(src,active) in uv.items():
            layer=mesh.uv_layers.new(name=name,do_init=False)
            layer.data.foreach_set('uv',np.ascontiguousarray(src[loops]).ravel())
            layer.active_render=active
        if uv:mesh.uv_layers.active_index=old.uv_layers.active_index
        for edge in mesh.edges:edge.use_edge_sharp=tuple(sorted(edge.vertices)) in sharp
        if rest is not None:
            data=mesh.attributes.new('.face53_rest_v1','FLOAT_VECTOR','POINT')
            data.data.foreach_set('vector',_coords(rest.data,'vector')[KEEP].ravel())
        for key,value in old.items():mesh[key]=value
        mesh.normals_split_custom_set(normals.tolist());mesh.update()
        actual,corners,_=_triangles(mesh)
        require(np.array_equal(actual,triangles),'triangle index drift')
        require(np.array_equal(loops[corners],oldloops[RETAIN]),'corner data shifted')
        for name,(src,_) in uv.items():
            require(np.array_equal(_coords(mesh.uv_layers[name].data,'uv',2),src[loops]),'UV mismatch '+name)
        require(np.array_equal(_coords(mesh.vertices,'co'),xyz[KEEP]),'surviving coordinates changed')
        obj.data=mesh
        if tuple(g.name for g in obj.vertex_groups)!=names:
            obj.vertex_groups.clear()
            for name in names:obj.vertex_groups.new(name=name)
        for j,i in enumerate(KEEP):
            for group,w in weights[i]:obj.vertex_groups[group].add([j],w,'REPLACE')
        require(_weights(obj)==tuple(weights[i]for i in KEEP),'surviving skin weights changed')
        for i,(link,mat) in enumerate(slots):
            obj.material_slots[i].link=link;obj.material_slots[i].material=mat
        # Do not add any non-bone weights. Store the *ordered* ring as metadata only.
        obj['HX_Hairline']=list(SEAM)
        mesh['hx_open_head']=SCHEMA
        bpy.context.view_layer.update()
        record=dict(schema=SCHEMA,vertices=len(mesh.vertices),triangles=len(triangles),
                    triangleSha256=OPEN,hairline=list(SEAM),sourceRanges=[[0,1080],[1311,1351]],
                    measurement='unrendered-cage')
        return record
    except BaseException:
        if obj.data==mesh:obj.data=old
        if mesh.users==0:bpy.data.meshes.remove(mesh)
        raise
