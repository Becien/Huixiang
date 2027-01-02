# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold inspect a native export. Run inside a disposable background Blender."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'Face53_Studio'), str(ROOT/'tools')]
sys.dont_write_bytecode = True


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def inspect(folder):
    import bpy
    import bmesh
    import numpy as np
    from mathutils.bvhtree import BVHTree
    from native53 import body_lod as lod, rig_profile

    def load(name):
        bpy.ops.wm.open_mainfile(filepath=str(folder/name), load_ui=False, use_scripts=False)
        sc = bpy.context.scene
        rig, = [o for o in sc.objects if o.type == 'ARMATURE']
        check(rig_profile.identify(rig, sc) == 'human89', 'wrong rig')
        if json.loads((folder/'export.json').read_text('utf8')).get('format')=='Human89 v3':
            check(rig.name==rig.data.name=='Human89Rig', name+' wrong armature name')
        return sc, rig

    def weights(obj):
        return [tuple(sorted((obj.vertex_groups[g.group].name, g.weight) for g in pt.groups))
                for pt in obj.data.vertices]

    def regions(obj):
        # Assign each triangle once, using summed influences of its three vertices.
        tags = ('footAndToes', 'thigh', 'upperArm', 'other')
        values = np.zeros((len(obj.data.vertices), len(tags)))
        for v in obj.data.vertices:
            for g in v.groups:
                name = obj.vertex_groups[g.group].name.removeprefix('Left').removeprefix('Right')
                region = (0 if name.startswith('Foot') or 'Toe' in name else 1 if name == 'UpperLeg'
                          else 2 if name.startswith('UpperArm') else 3)
                values[v.index, region] += g.weight
        triangles = np.array([t.vertices[:] for t in obj.data.loop_triangles])
        primary = np.argmax(values[triangles].sum(axis=1), axis=1)
        return dict(zip(tags, np.bincount(primary, minlength=len(tags)).tolist()))

    def pose(obj, rig):
        # Exercise both a hinge and forearm twists. The retained points must follow
        # their exact source counterparts even after reloading the independent rig.
        ids = ('LeftLowerLeg', 'RightLowerArm', 'LeftFoot', 'RightLowerArmTwist01')
        for key, axis, angle in zip(ids, (0, 1, 0, 1), (.85, .9, .35, .18)):
            b = rig.pose.bones[key]
            b.rotation_mode = 'XYZ'
            b.rotation_euler[axis] = angle
        bpy.context.view_layer.update()
        hidden = obj.hide_viewport
        obj.hide_viewport = False
        bpy.context.view_layer.update()
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        q = np.asarray([ev.matrix_world@pt.co for pt in ev.data.vertices])
        obj.hide_viewport = hidden
        for key in ids:
            rig.pose.bones[key].matrix_basis.identity()
        bpy.context.view_layer.update()
        return q

    meta = json.loads((folder/'export.json').read_text('utf8'))
    doc = meta['bodyLOD']
    check(doc['schema'] == lod.SCHEMA and doc['fitId'] == meta['fitId'], 'template fit')
    check(doc['sha256'] == hashlib.sha256((folder/lod.LIBRARY).read_bytes()).hexdigest(), 'library digest')
    check(doc['templateSHA256'] == hashlib.sha256(lod.TEMPLATE.read_bytes()).hexdigest(), 'template bytes')
    primary = folder/'Human89_Character.blend'
    scene, rig = load(primary.name if primary.is_file() else 'Native53_Character.blend')
    src = scene.objects['Body']
    check(not any(o.name.startswith('Body.') for o in scene.objects), 'visible duplicate body')
    top, maps = lod._read_maps(src.data, meta['rigData_sha256'], lod.TEMPLATE)
    check(top == doc['sourceTopology'], 'input topology')
    try:
        lod._read_maps(src.data, 'wrong rig', lod.TEMPLATE)
    except ValueError:
        pass
    else:
        raise AssertionError('wrong rig accepted')
    coords = np.asarray([src.matrix_world@pt.co for pt in src.data.vertices])
    breakdown = {'Hero': regions(src)}
    original_weights = weights(src)
    original_uv = {uv.name: lod._get(uv.data, 'uv', 2, '<f4') for uv in src.data.uv_layers}
    original_normals = lod._get(src.data.corner_normals, 'vector', 3, '<f4')
    original_pose = pose(src, rig)
    check(np.max(np.linalg.norm(original_pose-coords, axis=1)) > .02, 'motion not exercised')
    hero = len(src.data.loop_triangles)
    check(hero == doc['sourceTriangles'], 'Hero triangle count')
    lib, rig = load(lod.LIBRARY)
    check(lib['HX_FitId'] == meta['fitId'] and len(lib.objects) == 3, 'standalone contents')
    check(not any(im.packed_file for im in bpy.data.images), 'duplicated image')
    result = {'Hero': hero}
    for name in lod.TIERS:
        points, corners, faces = maps[name]
        row = doc['levels'][name]
        obj = lib.objects['Body.'+name]
        m = obj.data
        check(obj.find_armature() == rig and m.name == row['mesh'], name+' binding')
        breakdown[name] = regions(obj)
        check(row['vertices'] == len(m.vertices) and row['triangles'] == len(m.polygons) == len(faces), name+' sizes')
        check(np.array_equal(lod._get(m.attributes[lod.POINT].data, 'value'), points), name+' points')
        check(np.array_equal(lod._get(m.attributes[lod.CORNER].data, 'value'), corners), name+' corners')
        check(np.array_equal(lod._get(m.loops, 'vertex_index'), faces.ravel()), name+' faces')
        check(weights(obj) == [original_weights[i] for i in points], name+' skin')
        check(set(original_uv) == set(m.uv_layers.keys()), name+' channels')
        for u in m.uv_layers:
            check(np.array_equal(original_uv[u.name][corners], lod._get(u.data,'uv',2,'<f4')), name+' '+u.name)
        err = np.linalg.norm(original_normals[corners]-lod._get(m.corner_normals,'vector',3,'<f4'),axis=1)
        check(err.max() < .0026 and np.percentile(err,99) < .0003, name+' normals')
        bm = bmesh.new()
        try:
            bm.from_mesh(m)
            check(all(v.is_manifold for v in bm.verts), name+' split vertex fan')
            check(all(e.is_boundary or (e.is_manifold and e.is_contiguous) for e in bm.edges), name+' winding')
            check(all(f.calc_area() > 1.e-12 for f in bm.faces), name+' zero area')
        finally:
            bm.free()
        positions = np.asarray([obj.matrix_world@pt.co for pt in m.vertices])
        check(np.array_equal(positions, coords[points]), name+' morphology')
        check(np.max(np.linalg.norm(pose(obj,rig)-original_pose[points],axis=1)) < 2.e-6, name+' joint motion')
        tree = BVHTree.FromPolygons(positions.tolist(), faces.tolist(), all_triangles=True)
        distances = np.array([tree.find_nearest(p)[3] for p in coords])*1000
        check(np.isfinite(distances).all(), name+' distances')
        result[name] = dict(vertices=len(points), triangles=len(faces),
                            maxMM=round(float(distances.max()), 4), p99MM=round(float(np.percentile(distances,99)),4))
    check(hero > result['Field']['triangles'] > result['Lite']['triangles'] > 0, 'tier order')
    for label in ('footAndToes', 'thigh', 'upperArm'):
        check(breakdown['Hero'][label] > breakdown['Field'][label] > breakdown['Lite'][label] > 0,
              'missing regional reduction: '+label)
    print('BODY_REGIONS', json.dumps(breakdown), flush=True)
    print('BODY_LOD',json.dumps(result),flush=True)
    return result


if __name__ == '__main__':
    import bpy
    check(bpy.app.background and '--disable-autoexec' in sys.argv, 'background inspection only')
    inspect(Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True))
