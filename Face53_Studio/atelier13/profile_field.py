"""Signed, additive profile and palpebral fields on the Face53 rest chart.
All input and output distances are millimetres. Forward is -Y, up is +Z.
"""
import numpy as np


CATALOG = {
    'profile.mouthForward': ('口唇前移', '上唇、下唇和口腔一起前移，嘴角向面颊渐变，鼻尖和颏底不动。'),
    'profile.mouthLift': ('口唇上移', '整体抬高唇缝与口腔，缩短鼻下到唇线的距离。'),
    'profile.subnasalInset': ('鼻下内收', '在鼻尖下方向内收，让鼻下到上唇之间出现缓和转折。'),
    'profile.upperLip': ('上唇弧度', '让唇缝上方微微向前弯，保留闭口位置。'),
    'profile.lipChinFold': ('唇颏沟深度', '收回下唇和下巴之间的过渡面，衬出下唇。'),
    'profile.chinPad': ('颏前饱满度', '让下巴前侧向前鼓起，顺着颏底收回。'),
    'contour.almond': ('杏眼收尖', '收窄两端开口，让上眼缘顺着长弧进入内外眼角。'),
    'contour.lowerSweep': ('下睑尾弧', '让下眼缘中外段提早上弯，减少平底到眼尾的急转。'),
}


def _profile(q, b, M, fields, scale):
    skin, oral = b['skin'], b['oral']
    ref = M['ref']
    x, y, z = (ref - ref[np.isin(skin, M['mouth'])].mean(0)).T
    s = fields.smooth
    # The chart is fixed in rest coordinates. Use it for support only, so
    # actual head scale and ordinary edits don't shift the lip seam.
    side = s(41., 11., abs(x)) * s(31., 8., y)
    rise = s(24., 1., z) * s(-27., -3., z)
    base = side * rise
    cols = np.column_stack([
        -5.4 * base, 4.2 * base,
        3.17 * s(1.7, 9.8, z) * s(26., 11., z) * np.exp(-(x / 13.)**2),
        -1.16 * (s(.3, 3.4, z) * s(8.2, 3.6, z) - .6 * s(3.9, 8.1, z) * s(17., 8.1, z)) * np.exp(-(x / 9.)**2),
        1.95 * s(-1., -10., z) * s(-21., -10., z) * np.exp(-(x / 14.)**2),
        -3.4 * s(-5., -18., z) * s(-30., -18., z) * np.exp(-(x / 18.)**2),
    ])
    cols[:, 2:] *= side[:, None]
    hard = b['locked'].copy()
    hard |= (abs(x) > 46.) | (y > 34.) | (z >= 27.) | (z <= -28.)
    hard[M['eyes']] = True
    cols[hard] = 0.
    cols[np.isin(skin, oral), :2] = (-5.4, 4.2)
    # Regularise on the true triangle surface, respecting the locked lip ring.
    cols[:, :2] = fields.bound(q[skin], b['t'], 7.5 * scale, hard)(cols[:, :2])
    cols[:, 2:4] = fields.bound(q[skin], b['t'], 3.45 * scale, hard)(cols[:, 2:4])
    cols[:, 4:] = fields.bound(q[skin], b['t'], 4.5 * scale, hard)(cols[:, 4:])
    result = np.zeros((len(q), 3, 6))
    result[skin, 1] = cols
    result[:, 2, 1] = result[:, 1, 1]
    result[:, 1, 1] = 0.
    result[oral, 1, 0] = -5.4
    result[oral, 2, 1] = 4.2
    return result * scale


def _contour(q, b, M, fields, scale):
    skin, rims = b['skin'], b['rims']
    ref = M['ref'][M['loops'][1]]
    result = np.zeros((len(q), 3, 2))
    s = fields.smooth
    # Each lid has its own arc length. Stop at the physical corner and
    # retain the existing difference between inner and outer heights.
    for ids, lower in ((np.arange(15), True), (np.r_[0, 25:13:-1], False)):
        t = np.r_[0., np.cumsum(np.linalg.norm(np.diff(ref[ids], axis=0), axis=1))]
        t /= t[-1]
        inner = np.sin(np.minimum(1., t / .20) * (np.pi / 2.)) * s(.50, .20, t)
        outer = np.sin(np.minimum(1., (1. - t) / .16) * (np.pi / 2.)) * s(.48, .84, t)
        if not lower:
            outer = np.sin(np.minimum(1., (1. - t) / .135) * (np.pi / 2.))
            outer *= s(.56, .88, t) * (.42 + .58 * s(1., .895, t))
        delta = np.zeros((len(ids), 3, 2))
        delta[:, 0, 0] = 1.95 * inner - (1.8 if lower else 2.5) * outer
        delta[:, 1, 0] = .32 * inner - .7 * outer
        delta[:, 2, 0] = (.72 if lower else -.72) * inner + (.65 if lower else -1.15 * s(.7, .87, t)) * outer
        if lower:
            tail = s(.39, .83, t) * s(1., .83, t)
            delta[:, :, 1] = tail[:, None] * np.array([-.85, -.5, 1.45])
        for sign, loop in zip((-1., 1.), rims):
            result[loop[ids]] = delta * np.array([sign, 1., 1.])[None, :, None]
    hard = b['locked'].copy()
    hard[M['eyes']] = True
    hard |= (abs(M['ref'][:, 0]) < 6.) | (M['ref'][:, 2] < M['ref'][M['loops'][1], 2].min() - 28.)
    result[skin] = fields.bound(q[skin], b['t'], 21. * scale, hard)(result[skin])
    return result * scale


def weights(q, b, M, fields):
    """Compile signed endpoint columns, without changing the input basis."""
    skin = b['skin']
    scale = np.ptp(q[skin, 0]) / np.ptp(M['ref'][:, 0])
    delta = np.concatenate((_profile(q, b, M, fields, scale),
                            _contour(q, b, M, fields, scale)), axis=2)
    delta = fields.symmetric(M, delta)
    delta[skin[b['locked'] & ~np.isin(skin, b['oral'])]] = 0.
    delta[b['core']] = 0.
    if not np.isfinite(delta).all():
        raise ValueError('侧颜或眼眶权重无效。')
    return delta
