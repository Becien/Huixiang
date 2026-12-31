"""Four independently adjustable spans of the native open eyelid loop (mm).
Use the same clockwise station numbers on both eyes. X is outward, Z up.
"""
import numpy as np

EDGES = {
    'top': list(range(25, 15, -1)),
    'inner': [25, 0, 1, 2, 3, 4],
    'bottom': list(range(4, 11)),
    'outer': list(range(16, 9, -1)),
}
CATALOG = {'rim4.form': ('四段特征', '上缘舒展，内外侧倾斜过渡到较短的下缘。负值使眼孔更圆。')}
for _name, _label, _bend in (
        ('top', '上缘', '向上拱起，增加上睑的弧高'),
        ('inner', '内侧缘', '向鼻侧弯，打开内眼角'),
        ('bottom', '下缘', '向下弯，放松下睑中段'),
        ('outer', '外侧缘', '向耳侧弯，打开外眼角')):
    _prefix = 'rim4.' + _name + '.'
    _angle = '外端升高，内端降低' if _name in ('top', 'bottom') else '下端向耳侧转，上端向鼻侧转'
    CATALOG[_prefix + 'length'] = (_label + '长度', '沿' + _label + '的弦向两头伸长，相邻两段跟随。')
    CATALOG[_prefix + 'curve'] = (_label + '弧度', _label + '中部' + _bend + '，尽量保留两端。')
    CATALOG[_prefix + 'angle'] = (_label + '角度', '围绕' + _label + '中点旋转，' + _angle + '。')

PRESETS = {
    'classic': {'rim4.form': .97, 'rim4.top.curve': -.70, 'rim4.top.angle': .15,
                'rim4.inner.angle': -.25, 'rim4.outer.angle': .21,
                'rim4.bottom.curve': -.12, 'eye.fan': -.18, 'eye.growth': .14},
    'sharp': {'rim4.form': .86, 'rim4.top.curve': -.28, 'rim4.top.angle': .30,
              'rim4.outer.angle': -.27, 'rim4.bottom.angle': .28,
              'rim4.inner.curve': -.25, 'rim4.outer.curve': -.22,
              'eye.fan': .27, 'eye.growth': -.155},
    'soft': {'rim4.form': .79, 'rim4.top.curve': .06, 'rim4.bottom.length': -.30,
             'rim4.inner.curve': .16, 'rim4.outer.angle': -.19, 'eye.growth': .08},
}


def _turn(v):
    return np.stack((-v[..., 1], v[..., 0]), axis=-1)


def _controls(p):
    """Build XZ displacements in each segment's own chord and normal frame."""
    delta = np.zeros((26, 2, len(CATALOG)))
    x0, z0 = p.min(0)
    width, height = np.ptp(p, axis=0)
    # Four joins and a shallow, slightly asymmetric crest. Preserve the
    # non-uniform edge density by reusing within-span arc length fractions.
    corners = {25: (.004, .695), 16: (1.012, .810), 4: (.215, .026), 10: (.755, .045)}
    for n, (name, ids) in enumerate(EDGES.items()):
        a, b = ids[0], ids[-1]
        chord = p[b] - p[a]
        length = np.linalg.norm(chord)
        axis = chord / length
        normal = (1 if name in ('top', 'outer') else -1) * _turn(axis)
        s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p[ids], axis=0), axis=1))]
        u = (s / s[-1])[:, None]
        bow = 4. * u * (1. - u)
        start, end = np.asarray([corners[a], corners[b]]) * [width, height] + [x0, z0]
        v = end - start
        outside = (1 if name in ('top', 'outer') else -1) * _turn(v) / np.linalg.norm(v)
        crest = 1. + (.20 if name == 'top' else .06) * (u - .5)
        target = start + u * v + bow * crest * outside * height * (.164, .052, .025, .068)[n]
        delta[ids, :, 0] = target - p[ids]
        j = 1 + 3 * n
        # Warp the chord but retain the local bow height. The angle column
        # is the tangent of a rotation about the midpoint, with zero
        # first-order length change. Corners carry both incident spans.
        delta[ids, :, j] = (u - .5) * axis * width * (.136, .092, .126, .10)[n]
        delta[ids, :, j + 1] = bow * normal * height * (.12, .055, .068, .066)[n]
        delta[ids, :, j + 2] = _turn(p[ids] - .5 * (p[a] + p[b])) * (.115, .231, .165, .212)[n]
        for other in EDGES.values():
            if other == ids or not {a, b}.intersection((other[0], other[-1])):
                continue
            adj = other if other[0] in (a, b) else other[::-1]
            s = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p[adj], axis=0), axis=1))]
            f = 1. - s / s[-1]
            delta[adj, :, j:j+3] = (f ** 2 * (3. - 2. * f))[:, None, None] * delta[adj[0], :, j:j+3]
    # Round each join by a fraction of its two adjacent edge lengths. Keep
    # each corner a single shared vertex and the entire lower span visible.
    target = p + delta[:, :, 0]
    for k, fraction in ((25, .128), (16, .145), (4, .138), (10, .125)):
        delta[k, :, 0] += fraction * (target[k-1] + target[(k+1) % 26] - 2. * target[k])
    return delta


def weights(q, b, M, fields):
    """Signed columns on both real rims with a surface extension into the skin."""
    skin, rims = b['skin'], b['rims']
    p = q[rims[1]][:, (0, 2)]
    result = np.zeros((len(q), 3, len(CATALOG)), dtype=np.float64)
    d = _controls(p)
    u = (p[:, 0] - p[:, 0].min()) / np.ptp(p[:, 0])
    depth = (.17 + .24 * u[:, None]) * d[:, 0] - (.16 + .13 * u[:, None]) * d[:, 1]
    for sign, loop in zip((-1., 1.), rims):
        result[loop, 0] = sign * d[:, 0]
        result[loop, 1] = depth
        result[loop, 2] = d[:, 1]
    ref = M['ref']
    scale = np.ptp(q[skin, 0]) / np.ptp(ref[:, 0])
    hard = b['locked'].copy()
    hard[M['eyes']] = True
    center = ref[M['loops'][1]].mean(0)
    x, y, z = ref.T
    hard |= (abs(x) < 6.) | (abs(z - center[2]) > 37.) | (y > center[1] + 31.)
    result[skin] = fields.bound(q[skin], b['t'], 22. * scale, hard)(result[skin])
    result = fields.symmetric(M, result)
    result[skin[b['locked']]] = 0.
    result[b['core']] = 0.
    return result

