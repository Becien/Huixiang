# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply the authored Human89 Body topology, without solving a decimator at export."""
from pathlib import Path
import hashlib
import numpy as np

from .body_topology import VERSION

SCHEMA = 'huixiang.body-lod/1'
LIBRARY = 'BodyLOD.blend'
TEMPLATE = Path(__file__).resolve().parents[1]/'assets/native_source/rig89/body_lod_v1.npz'
# Hash the decoded correspondence, independent of ZIP metadata or zlib version.
CERTIFIED = {
    'Field': 'a2b4978525b6e07496041269551f226ffae7f9e6bf01774219a0ce70faf0f71b',
    'Lite': '96640813fdd1fcbb0bdfd69f5cf26a71b810fa6db613d33fdaa146fe5f90e0f3',
}
TIERS = tuple(CERTIFIED)
POINT = 'HX_SourceVertex'
CORNER = 'HX_SourceCorner'


def _check(test, reason):
    if not test:
        raise ValueError('BodyLOD: '+reason)


def _hash(*arrays):
    digest = hashlib.sha256()
    for a in arrays:
        digest.update(np.ascontiguousarray(a, dtype='<i4').tobytes())
    return digest.hexdigest()


def topology_hash(count, sizes, corners):
    return _hash([count, len(sizes), len(corners)], sizes, corners)


def _get(items, name, dim=1, dtype=np.int32):
    values = np.empty(len(items)*dim, dtype=dtype)
    items.foreach_get(name, values)
    return values if dim == 1 else values.reshape(-1, dim)


def _read_maps(mesh, rig_hash, template):
    sizes = _get(mesh.polygons, 'loop_total')
    loops = _get(mesh.loops, 'vertex_index')
    fingerprint = topology_hash(len(mesh.vertices), sizes, loops)
    tiers = {}
    with np.load(template, allow_pickle=False) as data:
        buffers = {key+suffix for key in TIERS for suffix in ('Points', 'Corners', '')}
        _check(set(data.files) == {'source', 'rig', 'surface'} | buffers, 'unexpected template fields')
        _check(str(data['surface']) == VERSION and str(data['rig']) == rig_hash, 'wrong surface or rig')
        _check(str(data['source']) == fingerprint, 'source topology differs from the prefab')
        previous = np.arange(len(mesh.vertices))
        for tier in TIERS:
            buffers = [data[tier+suffix] for suffix in ('Points', 'Corners', '')]
            _check(all(a.dtype == np.uint16 and a.size for a in buffers), tier+' buffer type')
            points, src, faces = (a.astype(np.int32) for a in buffers)
            _check(points.ndim == src.ndim == 1 and faces.shape == (len(src)//3, 3)
                   and src.max() < len(loops) and faces.max() < len(points), tier+' corner index')
            _check(_hash(points, src, faces) == CERTIFIED[tier], tier+' uncertified correspondence')
            _check(len(points) < len(previous) and np.isin(points, previous).all()
                   and np.array_equal(points[faces.ravel()], loops[src])
                   and np.all(faces != np.roll(faces, 1, axis=1)), tier+' point selection')
            tiers[tier] = (points, src, faces)
            previous = points
    return fingerprint, tiers


def _object(scene, body, rig, tier, mapping):
    import bpy
    points, corners, faces = mapping
    original = body.data
    data = bpy.data.meshes.new('HX.Body.'+tier)
    obj = bpy.data.objects.new('Body.'+tier, data)
    scene.collection.objects.link(obj)
    obj.parent = rig
    obj.matrix_parent_inverse = body.matrix_parent_inverse.copy()
    obj.matrix_basis = body.matrix_basis.copy()
    pos = _get(original.vertices, 'co', 3, np.float32)[points]
    _check(np.isfinite(pos).all(), 'non-finite coordinates')
    data.from_pydata(pos.tolist(), [], faces.tolist())
    _check(not data.validate(verbose=False, clean_customdata=False), tier+' invalid geometry')
    _check(np.array_equal(_get(data.loops, 'vertex_index'), faces.ravel()), 'corner order changed')
    for key, domain, rows in [(POINT, 'POINT', points), (CORNER, 'CORNER', corners)]:
        layer = data.attributes.new(name=key, type='INT', domain=domain)
        layer.data.foreach_set('value', rows)
    for uv in original.uv_layers:
        layer = data.uv_layers.new(name=uv.name, do_init=False)
        layer.data.foreach_set('uv', _get(uv.data, 'uv', 2, np.float32)[corners].ravel())
        layer.active_render = uv.active_render
    data.uv_layers.active_index = original.uv_layers.active_index
    data.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
    data.update()
    normals = _get(original.corner_normals, 'vector', 3, np.float32)[corners]
    # A nearly parallel split normal can quantize to Blender's automatic normal.
    # Feed the measured error back only for affected corners, then check the readback.
    request = normals.copy()
    for _ in range(4):
        data.normals_split_custom_set(request.tolist())
        data.update()
        delta = normals - _get(data.corner_normals, 'vector', 3, np.float32)
        bad = np.linalg.norm(delta, axis=1) > .0025
        if not bad.any():
            break
        request[bad] += .25*delta[bad]
        request[bad] /= np.linalg.norm(request[bad], axis=1, keepdims=True)
    else:
        raise ValueError('BodyLOD: '+tier+' normal reconstruction failed')
    groups = [obj.vertex_groups.new(name=g.name) for g in body.vertex_groups]
    for dest, src in enumerate(points.tolist()):
        influences = original.vertices[src].groups
        _check(1 <= len(influences) <= 4 and abs(sum(g.weight for g in influences)-1.) < 2.e-6,
               'invalid source skin')
        for group in influences:
            groups[group.group].add([dest], group.weight, 'REPLACE')
    armature = obj.modifiers.new(name='Human89 rest binding', type='ARMATURE')
    armature.object = rig
    armature.use_vertex_groups = True
    armature.use_deform_preserve_volume = False
    data.update()
    return obj, dict(mesh=data.name, vertices=len(points), triangles=len(faces),
                     mapSHA256=_hash(points, corners, faces),
                     topologySHA256=topology_hash(len(points), np.full(len(faces), 3), faces.ravel()))


def export(body, rig, folder, native):
    """Write a small standalone geometry library. The main scene has one full Body only."""
    import bpy
    _check(native['rigProfile'] == 'human89' and len(rig.data.bones) == 89, 'requires Human89')
    _check(native['surfaceRevision'] == VERSION, 'source revision mismatch')
    _check(not any('HX.Body.'+tier in bpy.data.meshes for tier in TIERS), 'library mesh name collision')
    _check(not body.data.shape_keys and body.parent == rig, 'expected the committed, baked Body')
    _check(len(body.data.materials) == 1 and not any(_get(body.data.polygons, 'material_index')),
           'unsupported material partition')
    fingerprint, mappings = _read_maps(body.data, native['rigData_sha256'], TEMPLATE)
    path = Path(folder)/LIBRARY
    _check(not path.exists(), 'refusing to replace a library')
    meta = dict(schema=SCHEMA, file=LIBRARY, fitId=native['fitId'], surface=VERSION,
                rigData_sha256=native['rigData_sha256'], sourceTopology=fingerprint,
                sourceVertices=len(body.data.vertices), sourceTriangles=len(body.data.loop_triangles),
                templateSHA256=hashlib.sha256(TEMPLATE.read_bytes()).hexdigest(), levels={})
    scene = bpy.data.scenes.new('Human89 Body LOD')
    try:
        scene.collection.objects.link(rig)
        scene['native53_rig_profile'] = native['rigProfile']
        scene['native53_rig_data_sha256'] = native['rigData_sha256']
        scene['HX_FitId'] = native['fitId']
        for tier, mapping in mappings.items():
            obj, row = _object(scene, body, rig, tier, mapping)
            obj.hide_render = obj.hide_viewport = tier != 'Field'
            meta['levels'][tier] = row
        scene.view_layers[0].update()
        # No material or image dependency. A reuses its own skin, UV pages and shoe rest.
        bpy.data.libraries.write(str(path), {scene}, compress=True)
        meta['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        return meta
    finally:
        for obj in list(scene.objects):
            if obj.type == 'MESH':
                data = obj.data
                bpy.data.objects.remove(obj, do_unlink=True)
                if not data.users:
                    bpy.data.meshes.remove(data)
        bpy.data.scenes.remove(scene)
