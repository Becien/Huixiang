"""Materialize the same localized collar surface used in the browser.

The solver's canonical indexed cage is immutable. This conversion runs only
on a disposable Blender preview/export object after the original stage has
been validated; a recipe always regenerates its original cage first. Do not
rebind a Face53 morph chart to the generated output.
"""
import numpy as np
from .neck_retopo import AFFECTED_FACE_IDS,refit_face,retile_face,STRIP_START,STRIP_END

VERSION='hx.neck.surface/3'


def _coords(rows,prop,n=3,dtype=np.float32):
    out=np.empty((len(rows),n),dtype=dtype)
    rows.foreach_get(prop,out.ravel())
    return out


def _weights(o):
    return tuple(tuple(sorted((g.group,float(g.weight)) for g in v.groups)) for v in o.data.vertices)


def _triangles(m):
    m.calc_loop_triangles()
    return (np.asarray([t.vertices[:] for t in m.loop_triangles],np.int32),
            np.asarray([t.loops[:] for t in m.loop_triangles],np.int32),
            np.asarray([t.polygon_index for t in m.loop_triangles],np.int32))


def cage_triangles(mesh):
    """Resolve only Blender's two diagonals of the same original collar quad.

    The solver and neck materializer index triangle rows in the authored order.
    Do not rewrite the actual cage or let a changed polygon masquerade as a flip.
    """
    from pathlib import Path
    import hashlib
    triangles, loops, owner = _triangles(mesh)
    reference_hash = 'e2d762ff255c188543bcdcc469aadee424a554b9aabf98d341edb728693a87a3'
    def fingerprint(a):
        return hashlib.sha256(np.ascontiguousarray(a, dtype='<i4').tobytes()).hexdigest()
    if fingerprint(triangles) == reference_hash:
        return triangles, loops, owner
    path = Path(__file__).resolve().parents[1]/'assets/native_source/preview_geometry.npz'
    with np.load(path, allow_pickle=False) as source:
        authored = source['Face__triangles']
    if fingerprint(authored) != reference_hash or triangles.shape != authored.shape or len(mesh.vertices) != 1351:
        raise ValueError('面壳与已登记的原生拓扑不符。')
    changes = np.flatnonzero(np.any(triangles != authored, axis=1))
    if np.any((changes < STRIP_START) | (changes >= STRIP_END)):
        raise ValueError('颈口以外的面壳三角剖分发生变化。')
    for idx in np.unique(owner[changes]):
        p = mesh.polygons[int(idx)]
        rows = np.flatnonzero(owner == idx)
        if len(rows) != 2 or p.loop_total != 4 or rows[0] < STRIP_START or rows[-1] >= STRIP_END:
            raise ValueError('颈口变化并非同一四边面的对角线切换。')
        corners = np.asarray(p.loop_indices[:], dtype=np.int32)
        vertices = np.asarray(p.vertices[:], dtype=np.int32)
        patterns = np.asarray([[[0,1,2],[0,2,3]], [[0,1,3],[1,2,3]]])
        for i in (0, 1):
            if (np.array_equal(triangles[rows], vertices[patterns[i]]) and
                    np.array_equal(loops[rows], corners[patterns[i]]) and
                    np.array_equal(authored[rows], vertices[patterns[1-i]])):
                triangles[rows] = authored[rows]
                loops[rows] = corners[patterns[1-i]]
                break
        else:
            raise ValueError('颈口面角、顶点或绕向发生变化。')
    return triangles, loops, owner

def materialize(face):
    """Replace only the derived object's mesh; never modify its source datablock.

    Preserve vertex IDs/weights, material and both source UV layers, and keep
    every old polygon unless its diagonal requires explicit triangulation.
    The whole narrow collar strip becomes explicit triangles. If moving the
    local vertices would incidentally change any additional implicit Blender
    quad diagonal, explicitly retain that quad's original source triangles.
    Thus all 2618 output triangles match the browser, independent of geometry.
    """
    import bpy
    m=face.data
    if m.get('huixiang_derived_surface'):
        raise ValueError('Neck: refusing to refine an already derived surface')
    if face.type!='MESH' or m.shape_keys or face.mode!='OBJECT':
        raise ValueError('Neck: expected a rest-baked canonical Face object')
    src_xyz=_coords(m.vertices,'co')
    matrix=np.asarray(face.matrix_world,dtype=np.float64)
    world=src_xyz.astype(np.float64)@matrix[:3,:3].T+matrix[:3,3]
    fitted=refit_face(world)
    new_xyz=src_xyz.copy()
    changed=np.flatnonzero(np.any(fitted!=world,axis=1))
    new_xyz[changed]=(fitted[changed]-matrix[:3,3])@np.linalg.inv(matrix[:3,:3]).T
    old_t,old_l,owner=cage_triangles(m)
    new_t,take=retile_face(old_t)
    strip=np.arange(STRIP_START,STRIP_END)
    # Reconnect across original quad boundaries only within this continuous
    # annulus, with identical corner UVs per vertex/half and materials.
    # Outside the strip the old exact polygon/loop provenance is untouched.
    changed_rows=np.flatnonzero(np.any(old_t!=new_t,axis=1))
    split=set(map(int,owner[strip]))
    if not set(changed_rows)<=set(strip) or set(np.flatnonzero(np.isin(owner,list(split))))!=set(strip):
        raise ValueError('Neck: unexpected annulus scope')
    for start in (STRIP_START,STRIP_START+18):
        rows=np.arange(start,start+18)
        if not np.all(np.isin(take[rows]//3,rows)):
            raise ValueError('Neck: annulus corner crossed a UV half')
        owners=np.unique(owner[rows])
        if len({(m.polygons[j].material_index,m.polygons[j].use_smooth) for j in owners})!=1:
            raise ValueError('Neck: annulus crosses a material or smoothing boundary')
        for layer in m.uv_layers:
            uv=_coords(layer.data,'uv',2)[old_l[rows]].reshape(-1,2)
            ids=old_t[rows].ravel()
            if any(not np.all(uv[ids==i]==uv[ids==i][0]) for i in np.unique(ids)):
                raise ValueError('Neck: annulus crosses a UV boundary: '+layer.name)
    triangles_by_poly=[[] for _ in m.polygons]
    for j,i in enumerate(owner):
        triangles_by_poly[i].append(j)
    selected_uv=m.uv_layers.active_index if m.uv_layers else 0
    source_uv={layer.name:(_coords(layer.data,'uv',2),layer.active_render) for layer in m.uv_layers}
    weights=_weights(face)
    groups=tuple(g.name for g in face.vertex_groups)
    slots=[(s.link,s.material) for s in face.material_slots]
    normals=_coords(m.corner_normals,'vector')
    sharp={tuple(sorted(e.vertices[:])) for e in m.edges if e.use_edge_sharp}
    # Preserve original Face53 raw rest coordinates as provenance, NOT a new
    # compatible correction chart; its original topology/rest seal must fail
    # closed if somebody tries to edit this output as a canonical solver cage.
    rest=m.attributes.get('.face53_rest_v1')
    old_rest=None if rest is None else _coords(rest.data,'vector')
    known={'position','.face53_rest_v1','.select_vert','.edge_verts','.select_edge',
           'sharp_edge','material_index','.select_poly','.corner_vert','.corner_edge',*source_uv}
    # Blender 5.3 exposes the encoded split normals as a mesh attribute. The
    # integer pair is relative to the original smooth fan, so transfer the
    # decoded vectors above by loop provenance, never copy the raw pair.
    custom=m.attributes.get('custom_normal')
    if custom is not None:
        if (custom.domain!='CORNER' or custom.data_type!='INT16_2D' or not m.has_custom_normals
                or len(custom.data)!=len(m.loops) or len(normals)!=len(m.loops)
                or not np.isfinite(normals).all()):
            raise ValueError('Neck: invalid custom normal layout or values')
        known.add('custom_normal')
    unknown=sorted(a.name for a in m.attributes if a.name not in known)
    if unknown:
        raise ValueError('Neck: unknown indexed mesh attribute; cannot silently discard it: '+', '.join(unknown))

    # Each loop has an explicit old loop owner. This is exact corner copy,
    # not UV lookup from neighbouring geometry.
    def create(split_polys):
        faces=[];provenance=[];parents=[]
        for p in m.polygons:
            if p.index in split_polys:
                for j in triangles_by_poly[p.index]:
                    faces.append(new_t[j].tolist())
                    provenance.extend(old_l.ravel()[take[j]].tolist())
                    parents.append(p.index)
            else:
                faces.append(p.vertices[:]);provenance.extend(p.loop_indices[:]);parents.append(p.index)
        obj=bpy.data.meshes.new(m.name+'_neck_v3')
        try:
            obj.from_pydata(new_xyz.tolist(),[],faces)
            obj.update()
            check,_,_=_triangles(obj)
            return obj,np.asarray(provenance,np.int32),parents,check
        except Exception:
            bpy.data.meshes.remove(obj);raise

    derived=None
    try:
        derived,loops,parents,tri=create(split)
        if not np.array_equal(tri,new_t):
            # Freeze any affected tessellation of otherwise unchanged surface
            # in ORIGINAL row order; do not allow accidental extra flips.
            if tri.shape!=new_t.shape:raise ValueError('Neck: derived triangle count changed')
            extra=set(map(int,owner[np.any(tri!=new_t,axis=1)]))
            if extra<=split:raise ValueError('Neck: explicit triangle layout differs')
            split|=extra
            bpy.data.meshes.remove(derived);derived=None
            derived,loops,parents,tri=create(split)
            if not np.array_equal(tri,new_t):raise ValueError('Neck: failed to retain original unaffected tessellation')
        for link,material in slots:
            if material is None:raise ValueError('Neck: missing source material')
            derived.materials.append(material)
        for p,i in zip(derived.polygons,parents):
            p.material_index=m.polygons[i].material_index;p.use_smooth=m.polygons[i].use_smooth
        for name,(uv,rendered) in source_uv.items():
            layer=derived.uv_layers.new(name=name,do_init=False)
            layer.data.foreach_set('uv',np.ascontiguousarray(uv[loops]).ravel())
            layer.active_render=rendered
        if derived.uv_layers:derived.uv_layers.active_index=selected_uv
        for e in derived.edges:e.use_edge_sharp=tuple(sorted(e.vertices[:])) in sharp
        if old_rest is not None:
            attr=derived.attributes.new('.face53_rest_v1','FLOAT_VECTOR','POINT')
            attr.data.foreach_set('vector',old_rest.ravel())
        for key,value in m.items():derived[key]=value
        derived['huixiang_derived_surface']=VERSION
        # Only the neck and adjoining triangle fans need fresh smooth normals.
        # Keep authored split normals across the entire unaffected head.
        n=normals[loops].copy()
        affected=np.isin(old_t,AFFECTED_FACE_IDS).any(1)|np.isin(new_t,AFFECTED_FACE_IDS).any(1)
        affected[strip]=True
        near=np.unique(np.concatenate([old_t[affected].ravel(),new_t[affected].ravel()]))
        loop_vertices=np.asarray([l.vertex_index for l in derived.loops],int)
        n[np.isin(loop_vertices,near)]=0.
        derived.normals_split_custom_set(n.tolist())
        derived.update()
        if custom is not None and not derived.has_custom_normals:
            raise ValueError('Neck: derived mesh lost custom normals')
        actual,lt,parent_new=_triangles(derived)
        if not np.array_equal(actual,new_t):
            raise ValueError('Neck: actual triangulation differs after attribute binding')
        if not np.array_equal(np.asarray([m.loops[i].vertex_index for i in loops]),loop_vertices):
            raise ValueError('Neck: loop attribute attached to wrong vertex')
        for layer in derived.uv_layers:
            wanted=source_uv[layer.name][0][old_l.ravel()[take]].reshape(-1,2)
            got=_coords(layer.data,'uv',2)[lt].reshape(-1,2)
            if not np.array_equal(got,wanted):
                raise ValueError('Neck: final UV/triangle provenance differs: '+layer.name)
        # Verify the physical surface before assigning the object. Affected
        # polygons must not collapse or invert relative to their old normals.
        a=world[old_t];b=fitted[new_t]
        orig_n=np.cross(a[:,1]-a[:,0],a[:,2]-a[:,0])
        final_n=np.cross(b[:,1]-b[:,0],b[:,2]-b[:,0])
        moved=np.isin(new_t,AFFECTED_FACE_IDS).any(1)
        moved[strip]=True
        # Reconnection changes row ordinals; compare against incident source
        # oriented area normals rather than unrelated former triangle rows.
        reference=orig_n.copy()
        for j in changed_rows:
            # New rows may cross old quad boundaries; compare with actual
            # incident source triangles around the new triangle's vertices.
            reference[j]=orig_n[np.isin(old_t,new_t[j]).any(1)].sum(0)
        if np.any(np.linalg.norm(final_n[moved],axis=1)<1e-10) or np.any(np.sum(reference[moved]*final_n[moved],axis=1)<=0):
            raise ValueError('Neck: impossible degenerate/inverted collar surface in current preset')
        # Weights and group order are part of the original indexed rig
        # contract. Rebuild the group's storage on the new Mesh if necessary.
        face.data=derived
        if tuple(g.name for g in face.vertex_groups)!=groups:
            face.vertex_groups.clear()
            for group in groups:face.vertex_groups.new(name=group)
        for i,pairs in enumerate(weights):
            for j,w in pairs:face.vertex_groups[j].add([i],w,'REPLACE')
        if _weights(face)!=weights or tuple(g.name for g in face.vertex_groups)!=groups:
            raise ValueError('Neck: native vertex binding changed')
        for i,(link,mat) in enumerate(slots):
            face.material_slots[i].link=link;face.material_slots[i].material=mat
        bpy.context.view_layer.update()
        # The position conversion back to local mesh coordinates is float32
        # just like the original Blender commit.
        actual_xyz=_coords(derived.vertices,'co')@matrix[:3,:3].T+matrix[:3,3]
        error=float(np.max(np.linalg.norm(actual_xyz-fitted,axis=1))*1000.)
        if error>.001:raise ValueError('Neck: final geometry precision exceeds 1 µm')
        return dict(version=VERSION,vertices=len(derived.vertices),triangles=len(actual),
                    changed_vertices=len(changed),changed_triangles=len(changed_rows),
                    triangulated_source_polygons=sorted(split),weights_unchanged=True,
                    uv_layers_exact=list(source_uv),material_slots_unchanged=True,
                    max_coordinate_error_mm=error)
    except Exception:
        if derived is not None:
            if face.data==derived:face.data=m
            if derived.users==0:bpy.data.meshes.remove(derived)
        raise
