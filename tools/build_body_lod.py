# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline Human89 topology authoring. Never run the optimizer while exporting a portrait.

From the application root, run in a fresh Blender with -b --factory-startup -P
tools/build_body_lod.py -- <new-file.npz>. Only fixed point, corner and triangle index buffers ship.
"""
from collections import defaultdict
from pathlib import Path
import sys
import numpy as np


def _mirror(xyz, loops, sizes):
    # Geometrically coincident island boundaries have different one-ring centres.
    def means(ids, a):
        return np.stack([np.bincount(ids, weights=q) for q in a.T], axis=1) / np.bincount(ids)[:, None]
    faces = np.repeat(np.arange(len(sizes)), sizes)
    centre = means(loops, means(faces, xyz[loops])[faces])
    reflected = xyz * (-1, 1, 1)
    grid = defaultdict(list)
    for i, cell in enumerate(np.rint(xyz * 10).astype(int)):
        grid[tuple(cell)].append(i)
    pair = np.full(len(xyz), -1, int)
    for i, cell in enumerate(np.rint(reflected * 10).astype(int)):
        options = grid.get(tuple(cell), ())
        if options:
            wanted = centre[i] * (-1, 1, 1)
            pair[i] = min(options, key=lambda k: np.sum((centre[k] - wanted)**2))
    pair[(pair < 0) | (pair[pair] != np.arange(len(pair)))] = -1
    return pair


def _edges(tri):
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    return np.unique(np.sort(e, axis=1), axis=0, return_counts=True)


def _quadrics(v, tri):
    a, b, c = v[tri].transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    n /= np.maximum(np.linalg.norm(n, axis=1)[:, None], 1.e-12)
    plane = np.column_stack([n, -(a*n).sum(1)])
    Q = np.zeros((len(v), 4, 4))
    np.add.at(Q, tri.ravel(), np.repeat(plane[:, :, None]*plane[:, None, :], 3, axis=0))
    return Q


def _anatomy(xyz, bones, names):
    """Zones are measured once on the canonical rest, in mm. No actor-specific cut planes."""
    joints = dict(zip(names, bones))
    x, _, z = xyz.T
    x = abs(x)
    wrist = abs(joints['LeftHand'][0])
    elbow = abs(joints['LeftLowerArm'][0])
    shoulder = abs(joints['LeftUpperArm'][0])
    ankle = joints['LeftFoot'][2]
    knee = joints['LeftLowerLeg'][2]
    hip = joints['LeftUpperLeg'][2]
    arm = (x > shoulder+52) & (z > hip)
    feet = z < ankle+50
    hand = x > wrist-10
    thigh = (z > knee+55) & (z < hip-65)
    shin = (z > ankle+55) & (z < knee-60)
    upper = arm & (x < elbow-34)
    forearm = (x > elbow+35) & (x < wrist-34)
    along = thigh | upper | shin | forearm
    joint = ((abs(z-knee) < 37) | ((abs(x-elbow) < 28) & arm) |
             ((abs(x-wrist) < 18) & arm) | (abs(z-ankle) < 24))
    # A mm of deviation is more visible at a wrist than on a broad thigh.
    scale = np.select([joint, hand, feet, along], [.55, .47, .58, 1.65], default=1.)
    scale[shin] = 1.19
    locked = (z > joints['Neck'][2]-8) & (x < 90)
    # Guard longitudinal endpoints and ground contacts on both sides of each foot.
    for side in (xyz[:, 0] < 0, xyz[:, 0] > 0):
        toe = joints['LeftToes'][1]
        for section in (xyz[:, 1] < toe+15, xyz[:, 1] >= toe+15):
            ids = np.where(feet & side & section)[0]
            for axis in range(3):
                a = xyz[ids, axis]
                locked[ids[[a.argmin(), a.argmax()]]] = True
    return scale, locked


def _corner_area(uv, q):
    a, b, c = (uv[i] for i in q)
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _normal(xyz, f):
    a, b, c = (xyz[i] for i in f)
    x, y, z = b[0]-a[0], b[1]-a[1], b[2]-a[2]
    u, v, w = c[0]-a[0], c[1]-a[1], c[2]-a[2]
    return y*w-z*v, z*u-x*w, x*v-y*u


def _dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def _distance2(a, b):
    return (a[0]-b[0])**2+(a[1]-b[1])**2+(a[2]-b[2])**2


def author(v, tri, corners, loops, sizes, uv, bone_index, weights, names, bind, samples):
    v = np.asarray(v, dtype=float)*1000.
    tri = np.array(tri, dtype=int)
    corners = np.array(corners, dtype=int)
    mirrored = _mirror(v, loops, sizes)
    scale, locked = _anatomy(v, bind[:, :3, 3]*1000., names)
    rows = np.arange(len(v))
    edge, counts = _edges(tri)
    boundary = np.unique(edge[counts != 2])
    locked[boundary] = True
    locked[(mirrored < 0) | (mirrored == rows)] = True
    # Do not redirect a corner onto an ambiguous UV wedge.
    canonical = np.full(len(v), -1, int)
    canonical[loops] = np.arange(len(loops))
    if np.any(canonical < 0):
        raise ValueError('Loose vertex on the source surface')
    split = np.zeros(len(v), bool)
    for layer in uv:
        split[loops[np.any(abs(layer - layer[canonical[loops]]) > 1.e-7, axis=1)]] = True
    locked |= split
    skin = np.zeros((len(v), len(names)), dtype=float)
    np.add.at(skin, (rows[:, None], bone_index), weights)
    # The same kept vertices must also support bent joints and extreme body proportions.
    scenarios = [(v, 1.), *samples]
    quadrics = [(_quadrics(points, tri), np.column_stack([points, np.ones(len(v))]), factor)
                for points, factor in scenarios]
    xyz = v.tolist()
    coords = [np.asarray(u, dtype=float).tolist() for u in uv]
    poses = [a.tolist() for a, _ in scenarios]
    normals = [[_normal(pts, f) for f in tri.tolist()] for pts in poses]
    base_areas = [[_corner_area(layer, f) for f in corners.tolist()] for layer in coords]
    tiers = {}
    for name, tolerance in [('Field', 1.40), ('Lite', 4.20)]:
        for iteration in range(32):
            edge, count = _edges(tri)
            edge = edge[count == 2]
            a, b = np.vstack([edge, edge[:, ::-1]]).T
            ma, mb = mirrored[a], mirrored[b]
            eligible = (a < ma) & ~locked[a] & ~locked[ma] & ~split[b] & ~split[mb] & (mb >= 0)
            eligible &= (ma != b) & (mb != b) & (np.sign(v[a, 0]) == np.sign(v[b, 0]))
            a, b, ma, mb = [i[eligible] for i in (a, b, ma, mb)]
            def cost(i, j):
                plane = np.zeros(len(i))
                for matrix, hom, factor in quadrics:
                    point = hom[j]
                    error = np.einsum('ij,ijk,ik->i', point, matrix[i], point)
                    plane = np.maximum(plane, factor*np.sqrt(np.maximum(error, 0)/6.))
                length = np.linalg.norm(v[j]-v[i], axis=1)
                delta = abs(skin[i]-skin[j]).sum(1)
                return (plane + .019*length + .048*length*delta) / scale[i]
            score = np.maximum(cost(a, b), cost(ma, mb))
            valid = np.nonzero(score <= tolerance)[0]
            ordered = valid[np.argsort(score[valid].round(6), kind='stable')]
            faces = tri.tolist()
            charts = corners.tolist()
            adj = [set() for _ in v]
            for k, f in enumerate(faces):
                for i in f:
                    adj[i].add(k)
            busy = set()
            chosen = []
            def neighbours(i):
                return {j for k in adj[i] for j in faces[k] if i != j}
            def feasible(i, j, near):
                # The link condition prevents folds across a hole or pinch.
                if j not in near or len(near & neighbours(j)) != 2 or len(adj[i] & adj[j]) != 2:
                    return False
                for k in adj[i]-adj[j]:
                    f = faces[k].copy()
                    h = f.index(i)
                    f[h] = j
                    for points, original in zip(poses, normals):
                        normal = _normal(points, f)
                        old = original[k]
                        dot, size = _dot(normal, old), _dot(normal, normal)
                        if dot <= 0 or dot**2 < .4*size*_dot(old, old):
                            return False
                    normal = _normal(xyz, f)
                    size = _dot(normal, normal)
                    p0, p1, p2 = (xyz[l] for l in f)
                    total = _distance2(p0,p1)+_distance2(p1,p2)+_distance2(p2,p0)
                    if 12*size < .024*total**2:
                        return False
                    chart = charts[k].copy()
                    chart[h] = canonical[j]
                    for layer, areas in zip(coords, base_areas):
                        area = areas[k]
                        if _corner_area(layer, chart)*area < .06*area**2:
                            return False
                return True
            for i, j, u, w in zip(*(r[ordered].tolist() for r in (a, b, ma, mb))):
                if i in busy or j in busy or u in busy or w in busy:
                    continue
                near, other = neighbours(i), neighbours(u)
                if near & other or not feasible(i, j, near) or not feasible(u, w, other):
                    continue
                chosen.extend(((i, j), (u, w)))
                busy.update([i, u, *near, *other])
            if not chosen:
                break
            old, new = np.array(chosen).T
            for matrix, _, _ in quadrics:
                matrix[new] += matrix[old]
            replacement = rows.copy()
            replacement[old] = new
            mapped = replacement[tri]
            changed = mapped != tri
            corners[changed] = canonical[mapped[changed]]
            keep = (mapped != np.roll(mapped, 1, axis=1)).all(1)
            if (~keep).sum() != 2*len(old):
                raise ValueError('Non-manifold collapse')
            tri, corners = mapped[keep], corners[keep]
            normals = [[original[k] for k in np.nonzero(keep)[0]] for original in normals]
            base_areas = [[values[k] for k in np.nonzero(keep)[0]] for values in base_areas]
        else:
            raise RuntimeError('reduction did not converge')
        if not np.array_equal(loops[corners], tri) or np.max(corners) >= 65536:
            raise ValueError('Invalid corner mapping')
        tiers[name] = corners.astype('<u2')
        print(name, iteration, 'passes', flush=True)
    return tiers

def _isolate_fans(flat_ids):
    """Keep touching chart fans separate. Both vertices still sample one source point."""
    src, inverse = np.unique(flat_ids, return_inverse=True)
    faces = inverse.reshape(-1, 3)
    if np.max(src) >= 65536:
        raise ValueError('template needs wider vertex indices')
    edges, count = _edges(faces)
    if count.max() != 2:
        raise ValueError('non-manifold edge')
    ends = np.bincount(edges[count == 1].ravel(), minlength=len(src))
    points = src.tolist()
    for point in np.flatnonzero(ends > 2):
        # Connected components in the link graph are the individual vertex fans.
        links = defaultdict(list)
        for f in np.flatnonzero((faces == point).any(1)):
            for v in faces[f]:
                if v != point:
                    links[v].append(f)
        pending = {f for items in links.values() for f in items}
        first = True
        while pending:
            stack = [min(pending)]
            component = set()
            while stack:
                f = stack.pop()
                if f not in pending:
                    continue
                pending.remove(f)
                component.add(f)
                for v in faces[f]:
                    if v != point:
                        stack.extend(links[v])
            if not first:
                for f in component:
                    faces[f, faces[f] == point] = len(points)
                points.append(src[point])
            first = False
    order = np.argsort(points, kind='stable')
    ordered = np.asarray(points)[order]
    indices = np.argsort(order)[faces]
    if not np.array_equal(ordered[indices], flat_ids):
        raise ValueError('split changed source vertex correspondence')
    return ordered.astype('<u2'), indices.astype('<u2')


def _pose(source, ev, rotations):
    """Skin additional calibration poses on the adjusted Human89 neutral rest."""
    from mathutils import Matrix
    body = ev['meshes']['Body']
    positions = body['world']
    result = np.zeros_like(positions)
    world = ev['bone_matrices']
    transforms = {}
    def transform(index):
        if index < 0:
            return np.eye(4)
        if index not in transforms:
            matrix = transform(source['parent_indices'][index])
            name = source['bone_names'][index]
            if name in rotations:
                axis, degrees = rotations[name]
                rot = np.asarray(Matrix.Rotation(np.deg2rad(degrees), 3, axis))
                pivot = world[index, :3, 3]
                local = np.eye(4)
                local[:3, :3] = rot
                local[:3, 3] = pivot - rot @ pivot
                matrix = matrix @ local
            transforms[index] = matrix
        return transforms[index]
    for i in range(len(source['bone_names'])):
        weight = (body['bone_weights']*(body['bone_indices'] == i)).sum(1)
        if weight.any():
            op = transform(i)
            result += (positions @ op[:3, :3].T + op[:3, 3])*weight[:, None]
    return result


def samples(source):
    from native53.geometry import evaluate_geometry
    from native53.state import default_preset
    bend = {'LeftLowerLeg': ('X', 68), 'LeftLowerArm': ('Y', -65), 'RightLowerLeg': ('X', 38),
            'RightLowerArm': ('Y', 38), 'LeftFoot': ('X', -18)}
    heels = {'LeftFoot': ('X', 32), 'LeftToes': ('X', -32),
             'RightFoot': ('X', 19), 'RightToes': ('X', -19)}
    stride = {'LeftUpperLeg': ('X', -35), 'RightUpperLeg': ('X', 24),
              'LeftUpperArm': ('Y', 72), 'RightUpperArm': ('Y', -60), 'RightLowerLeg': ('X', 82),
              'LeftLowerArm': ('Z', -74), 'RightLowerArm': ('Z', 40)}
    for height, width, length, factor, poses in [
        (160, 50, 50, 1., [(heels, .82), (stride, .82)]),
        (181, 89, 90, .69, [(bend, .68)]),
        (148, 12, 15, .75, []),
    ]:
        preset = default_preset()
        preset['values'].update(CustomizeHeight=height, CustomizeThighs=width,
                                CustomizeArm=width, CustomizeLowerLeg=width, CustomizeButt=width,
                                CustomizeThighsLength=length, CustomizeLowerLegLength=length,
                                CustomizeShoulder=width, CustomizeUpperBody2=width, CustomizeBoobs=width)
        preset['limb']['ArmLength'] = length
        ev = evaluate_geometry(source, preset, brow_weights={})
        yield ev['meshes']['Body']['world']*1000., factor
        for pose, gain in poses:
            yield _pose(source, ev, pose)*1000., gain


def build(path):
    from native53.geometry import load_source
    from native53.body_lod import topology_hash
    source = load_source(rig_profile='human89')
    m = source['meshes']['Body']
    loops = m['loop_vertices']
    sizes = np.asarray([len(p) for p in m['polygons']])
    tiers = author(m['rest'], m['triangles'], m['triangle_loops'], loops, sizes,
                   list(m['uvs'].values()), m['bone_indices'], m['bone_weights'],
                   source['bone_names'], source['bind_world'], list(samples(source)))
    topology = topology_hash(len(m['rest']), sizes, loops)
    buffers = {}
    for key, chart in tiers.items():
        points, faces = _isolate_fans(loops[chart])
        buffers[key+'Points'] = points
        buffers[key+'Corners'] = chart.ravel()
        buffers[key] = faces
        print(key, len(points), 'points', len(faces), 'triangles', flush=True)
    with path.open('xb') as f:
        np.savez_compressed(f, source=topology, rig=source['rig_data_sha256'],
                            surface=m['body_topology'], **buffers)
    print('BodyLOD', path.name, path.stat().st_size, topology)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'Face53_Studio'))
    build(Path(sys.argv[sys.argv.index('--')+1]))
