"""Write one neutral, editable eyelash study from a committed Face53 stage."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
runpy.run_path(str(ROOT / 'runtime_source_bootstrap.py'))['install'](ROOT)
sys.path.insert(0, str(ROOT))
import bpy
import numpy as np
from atelier13 import fields13, schema, trial_parts

INK = '01 睫片 · 四边面'
REF = '02 参考 · 可整组隐藏或删除'
TINT = 'Trial'
NOTES = '静态睁眼原型，未绑定。正视图左侧为角色右眼 .R，右侧为角色左眼 .L。'
REFERENCE = '脸壳、试戴眼面、眉和睑褶仅供核对。隐藏或删除参考集合及其内容即可单独修形。'


def check(ok, message):
    if not ok:
        raise ValueError(message)


def source(stage):
    doc = json.loads((stage / 'Portrait.hx.json').read_text(encoding='utf8'))
    schema.unpack(doc)
    guide = schema.lash_guide(doc.get('lashGuide'))
    check(guide is not None, '请先选定新款睫毛，提交后再另存源件。')
    receipt = json.loads((stage / 'receipt.json').read_text(encoding='utf8'))
    path = stage / 'points.npz'
    check(receipt.get('cold_read') is True and receipt.get('weights') == doc['weights']
          and receipt.get('mesh_sha') == schema.solver.sha(path), '提交回读或坐标文件校验失败。')
    with np.load(path, allow_pickle=False) as data:
        face, tri = data['Face'], data['t_Face']
    face_sha = hashlib.sha256(np.ascontiguousarray(face).tobytes()).hexdigest()
    check(face_sha == receipt['all_positions_sha']['Face'] and face.shape == (1351, 3)
          and np.isfinite(face).all(), '提交面部坐标校验失败。')
    params = schema.params()
    check(tri.dtype.kind in 'iu' and np.array_equal(tri, params['full_tri']), '提交面部索引不符。')
    underlying=face
    if 'lowerFace'in doc:
        from atelier13.lower_core import verified_support
        underlying=verified_support(np.load(stage/'eye_support.npy',allow_pickle=False),doc['lowerFace']['anchor'])
    parts = trial_parts.generate(underlying, fields13.phys_rings(params), lash=guide)
    return face, tri, guide, face_sha, parts, underlying


def components(quads, count):
    # Connected components in provider order, without re-welding narrow tips.
    graph = [set() for _ in range(count)]
    for a, b, c, d in quads.tolist():
        for i, j in ((a, b), (b, c), (c, d), (d, a)):
            graph[i].add(j)
            graph[j].add(i)
    seen = set()
    for start in range(count):
        if start in seen:
            continue
        todo, ids = [start], set()
        while todo:
            i = todo.pop()
            if i not in ids:
                ids.add(i)
                todo.extend(graph[i] - ids)
        seen.update(ids)
        yield np.array(sorted(ids))


def sheets(lashes):
    v, q, rgb = (lashes[k] for k in ('v', 'quads', 'rgb'))
    check(q.ndim == 2 and q.shape[1] == 4 and q.min() >= 0 and q.max() < len(v)
          and np.array_equal(q[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3), lashes['t']),
          '试戴四边面与预览不一致。')
    edges = np.stack((q, np.roll(q, -1, axis=1)), axis=-1).reshape(-1, 2)
    check(len(np.unique(edges, axis=0)) == len(edges), '睫片边线方向重复。')
    groups = list(components(q, len(v)))
    check(len(groups) == 4, '需要左右各一片上睫和下睫。')
    # trial_parts.generate emits -X upper/lower, then +X upper/lower.
    for ids, name in zip(groups, ('上睫.R', '下睫.R', '上睫.L', '下睫.L')):
        faces = q[np.isin(q[:, 0], ids)]
        local = np.searchsorted(ids, faces)
        upper = name.startswith('上')
        rows, cols = (61, 3) if upper else (29, 2)
        band = np.arange(rows * cols).reshape(rows, cols)
        check(len(ids) > band.size and len(faces) and (v[ids, 0].mean() < 0) == name.endswith('.R')
              and np.array_equal(np.sort(local[0]), band[:2, :2].ravel()),
              '睫带排列与修形选区不符。')
        # Selection sets only. No armature, modifiers or shape keys.
        zones = {'01 贴眼边': band[:, 0], '02 外轮廓': band[:, -1],
                 '03 分束': np.arange(band.size, len(ids))}
        if upper:
            zones['04 眼尾'] = band[36:52, 1:].ravel()
        yield name, v[ids], local, rgb[ids], zones


def complexion(v, tri):
    # Bake the fitting viewport's front-facing skin tint onto the removable shell.
    a, b, c = v[tri].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    normal /= np.sqrt(np.maximum(1e-15, np.linalg.norm(normal, axis=1)))[:, None]
    n = np.zeros(v.shape, dtype=float)
    for index in tri.T:
        np.add.at(n, index, normal)
    n /= np.maximum(1e-12, np.linalg.norm(n, axis=1))[:, None]
    x, z, y = n.T
    z = -z
    light = np.clip(-.42*x + .58*y + .69*z, -1., 1.)
    shine = .77 + .225*light + .09*np.maximum(0., .91*z + .35*y - .13*x)**8
    rim = .10*(1-np.maximum(0., z))**3*np.maximum(0., x + .32)
    return shine[:, None]*[237, 204, 161] + rim[:, None]*[193, 200, 215] + [0, 6, 17]


def geometry(face, tri, parts):
    for row in sheets(parts['Lashes']):
        yield INK, *row
    yield REF, '参考 · 脸壳', face, tri, complexion(face, tri), {}
    for key, name in (('Eyes', '眼面'), ('Brows', '眉'), ('Crease', '睑褶')):
        obj = parts[key]
        yield REF, '参考 · ' + name, obj['v'], obj['t'], obj['rgb'], {}


def rgba(c):
    s = np.clip(c / 255., 0., 1.)
    linear = np.where(s < .04045, s / 12.92, ((s + .055) / 1.055)**2.4)
    return np.column_stack((linear, np.ones(len(c)))).astype('f')


def pigment(name):
    mat = bpy.data.materials.new(name)
    if not mat.node_tree:  # Older Blender versions
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    color = tree.nodes.new('ShaderNodeVertexColor')
    color.layer_name = TINT
    emit = tree.nodes.new('ShaderNodeEmission')
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    color.location.x, output.location.x = -260, 240
    tree.links.new(color.outputs['Color'], emit.inputs['Color'])
    tree.links.new(emit.outputs['Emission'], output.inputs['Surface'])
    return mat


def build(meshes, guide, face_sha, ink=INK, notes=NOTES, refnote=REFERENCE):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '绘相 · ' + schema.LASH_STYLES[guide['style']]
    scene['说明'], scene['参考'] = notes, refnote
    scene['face_sha'] = face_sha
    scene['lashGuide'] = json.dumps(guide, sort_keys=True)
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.
    scene.unit_settings.length_unit = 'MILLIMETERS'
    scene.view_settings.view_transform = 'Standard'
    for label in (ink, REF):
        collection = bpy.data.collections.new(label)
        scene.collection.children.link(collection)
        mat = pigment(label)
        for group, name, xyz, polys, colors, zones in meshes:
            if group != label:
                continue
            check(np.isfinite(xyz).all() and colors.shape == xyz.shape and np.isfinite(colors).all(),
                  '睫片或参考顶点数据异常。')
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata((xyz * .001).tolist(), [], polys.tolist() if isinstance(polys,np.ndarray) else polys)
            mesh.update()
            attr = mesh.color_attributes.new(name=TINT, type='FLOAT_COLOR', domain='POINT')
            attr.data.foreach_set('color', rgba(colors).ravel())
            mesh.materials.append(mat)
            obj = bpy.data.objects.new(name, mesh)
            collection.objects.link(obj)
            for key, ids in zones.items():
                obj.vertex_groups.new(name=key).add(ids.tolist(), 1., 'REPLACE')
    bpy.context.view_layer.update()
    bpy.context.view_layer.objects.active = bpy.data.objects['上睫.R']
    # Orthographic front at the actual eye height. Keep edit overlays usable.
    xyz = np.vstack([v for group, _, v, *_ in meshes if group == ink]) * .001
    center = (xyz.max(axis=0) + xyz.min(axis=0)) * .5
    for area in bpy.context.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        view = area.spaces.active
        view.shading.type = 'SOLID'
        view.shading.light = 'FLAT'
        view.shading.color_type = 'VERTEX'
        view.shading.show_object_outline = False
        view.overlay.show_floor = view.overlay.show_ortho_grid = False
        view.overlay.show_axis_x = view.overlay.show_axis_y = view.overlay.show_cursor = False
        view.clip_start, view.clip_end = .00005, 5.
        view.region_3d.view_rotation = (2**-.5, 2**-.5, 0., 0.)
        view.region_3d.view_location = center
        view.region_3d.view_distance = float(np.ptp(xyz[:, 0])) * .89
        view.region_3d.view_perspective = 'ORTHO'


def verify(meshes, guide, face_sha):
    scene = bpy.context.scene
    check(set(scene.objects.keys()) == {g[1] for g in meshes}
          and set(scene.collection.children.keys()) == {INK, REF}
          and scene.unit_settings.scale_length == 1. and scene.unit_settings.system == 'METRIC'
          and scene.get('face_sha') == face_sha and json.loads(scene['lashGuide']) == guide,
          '源件的内容、单位或配方改变。')
    counts = {}
    for group, name, xyz, faces, colors, zones in meshes:
        obj = scene.objects[name]
        mesh = obj.data
        check(obj.type == 'MESH' and not obj.parent and not obj.modifiers and not mesh.shape_keys
              and not obj.animation_data and np.array_equal(obj.matrix_world, np.eye(4))
              and list(obj.users_collection) == [scene.collection.children[group]], name + ' 的层级或变换改变。')
        pos = np.array([v.co[:] for v in mesh.vertices])
        shading = mesh.color_attributes[TINT]
        actual = np.array([x.color[:] for x in shading.data])
        check(np.array_equal(pos, (xyz * .001).astype('f'))
              and np.array_equal([p.vertices[:] for p in mesh.polygons], faces)
              and shading.domain == 'POINT' and shading.data_type == 'FLOAT_COLOR'
              and np.array_equal(actual, rgba(colors))
              and mesh.materials[0].name == group, name + ' 回读顶点、面或颜色不符。')
        if group == INK:
            check(len(np.unique(pos, axis=0)) == len(pos) and len(pos)-len(mesh.edges)+len(faces) == 1,
                  name + ' 存在重合点或异常边线。')
            # Check Blender's actual tessellation after metre/float32 conversion.
            a, b, c = pos[[t.vertices[:] for t in mesh.loop_triangles]].transpose(1, 0, 2)
            check(len(a) == 2 * len(faces) and np.all(np.cross(b - a, c - a)[:, 1] < 0.),
                  name + ' 有折返或退化。请调整眼眶或睫毛参数。')
            for key, ids in zones.items():
                index = obj.vertex_groups[key].index
                found = [v.index for v in mesh.vertices if any(g.group == index for g in v.groups)]
                check(np.array_equal(found, ids), name + ' 修形选区改变。')
            counts[name] = dict(vertices=len(pos), quads=len(faces))
    return counts


def main(stage, dest):
    check(bpy.app.background, '仅用于独立后台进程。')
    check(not dest.exists(), '目标目录已存在。')
    face, tri, guide, face_sha, parts, support = source(stage)
    studio='eyes' in guide
    if studio:
        from atelier13 import lash_export as ex
        packets=ex.packets(support,guide)
        meshes=[]
        for name,items in ((ex.ART,packets['pieces']),(REF,packets['covers'])):
            for p in items:meshes.append((name,p['name'],p['v'],p['polys'],p['rgb'],p['zones']))
        meshes.append((REF,'参考 · 脸壳',face,tri,complexion(face,tri),{}))
        for key,label in (('Eyes','眼面'),('Brows','眉'),('Crease','睑褶')):
            m=parts[key]
            meshes.append((REF,'参考 · '+label,m['v'],m['t'],m['rgb'],{}))
        check(np.array_equal(packets['v'],parts['Lashes']['v']) and
              np.array_equal(packets['t'],parts['Lashes']['t']),'预览和源件不一致')
        build(meshes,guide,face_sha,ex.ART,ex.NOTE,ex.REFNOTE)
        ex.edit_addons(packets)
    else:
        meshes = list(geometry(face, tri, parts))
        build(meshes, guide, face_sha)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.lash-') as folder:
        target = Path(folder) / 'Lashes.blend'
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True)
        bpy.ops.wm.open_mainfile(filepath=str(target), load_ui=True, use_scripts=False)
        counts = (ex.verify(packets,meshes,guide,face_sha,rgba) if studio else verify(meshes, guide, face_sha))
        record = dict(verified=True, face_sha=face_sha, file_sha=schema.solver.sha(target),
                      style=guide['style'], lashGuide=guide, style_name=schema.LASH_STYLES[guide['style']],
                      objects=counts, vertices=sum(c['vertices'] for c in counts.values()),
                      quads=sum(c['quads'] for c in counts.values()), notes=NOTES,
                      references=REFERENCE, units='m', collection=INK, reference_collection=REF)
        if studio:
            record.update(collection=ex.ART,notes=ex.NOTE,references=ex.REFNOTE,
                          triangles=sum(c['triangles'] for c in counts.values()),
                          triEquivalent=sum(c['triEquivalent'] for c in counts.values()),
                          blinkTested=True,studio=True,localUV='LashLocal')
        (target.parent / 'lashes.json').write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding='utf8')
        check(not dest.exists(), '目标目录已存在。')
        target.parent.rename(dest)
    print('HUIXIANG_READY lashes')


if __name__ == '__main__':
    main(*(Path(p).absolute() for p in sys.argv[sys.argv.index('--') + 1:]))
