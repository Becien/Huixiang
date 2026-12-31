"""Local posterior collar repair for the original 1351-point head (v2 output).

The rear three-quarter reference resolves to the Face 578--580 edge. A legacy
quad strip connects the 20-sample collar to the 16-sample nape with two long,
cross-column diagonals on ONE side. In particular a triangle is formed from
three consecutive vertices of the *same* collar ring. Its tilted edge changes
the actual outer profile; smooth shading cannot fix it.

Keep all source vertices, shape-key addresses and the entire shared 20-point
Body/Face rim. Re-route those two diagonals like the opposite side, and gently
space the two existing support rows along local anatomical columns. All point
operations are affine/local, not fixed XYZ offsets; each side uses its own
coordinates, preserving the input's asymmetry, transforms and length scale.
Positions can be in metres or millimetres. Call once on the original evaluated
mesh, never on the previous preview. No dependence on the screenshot camera.
"""
from functools import lru_cache
import numpy as np


# (rim landmark, upper nape, upper rim neighbours, edge parameter to the
# interpolated cranial guide, nape height fraction, original->guide blend)
_UPPER = ((1317,579,965,966,.40,.650,.90), (1325,592,1047,1048,.40,.650,.90),
          (1318,581,966,970,.225,.647,.55), (1324,594,1048,1052,.225,.647,.55))
# (shared rim, lower support, upper support, nape, lower-t, upper-t, blends)
_COLUMNS = ((1316,1336,576,577,.225,.465,.30,.28),
            (1326,1346,589,590,.225,.465,.30,.28),
            (1317,1337,578,579,.202,.533,.70,.86),
            (1325,1345,591,592,.202,.533,.70,.86),
            (1318,1338,580,581,.205,.483,.70,.86),
            (1324,1344,593,594,.205,.483,.70,.86))
AFFECTED_FACE_IDS = tuple(sorted({u[1] for u in _UPPER} |
                                 {i for c in _COLUMNS for i in c[1:3]}))
# Match the mirrored side's spokes: 1337--578 and 1338--580 instead of
# 1336--580 and 1337--1339. Both diagonals lie inside the same UV island.
_FLIPS = ((1336,580,1337,578), (1337,1339,1338,580))


def refit_face(face_xyz):
    """Return new coordinates, retaining original order and all 20 seam points."""
    q=np.asarray(face_xyz)
    if q.shape!=(1351,3) or q.dtype.kind!='f':
        raise ValueError('Neck v2: expected original indexed floating-point Face(1351,3)')
    y=q.copy()
    for lo,top,a,b,f,t,g in _UPPER:
        hi=(1-f)*q[a]+f*q[b]
        y[top]=(1-g)*q[top]+g*((1-t)*q[lo]+t*hi)
    for lo,l,u,top,t,s,g,h in _COLUMNS:
        y[l]=(1-g)*q[l]+g*((1-t)*q[lo]+t*y[top])
        y[u]=(1-h)*q[u]+h*((1-s)*q[lo]+s*y[top])
    return y


@lru_cache(maxsize=4)
def _map(shape,buffer):
    original=np.frombuffer(buffer,dtype='<i4').reshape(shape)
    t=original.copy()
    take=np.arange(t.size,dtype=np.int32).reshape(t.shape)
    for a,b,expected_c,expected_d in _FLIPS:
        rows=np.flatnonzero((t==a).any(1)&(t==b).any(1))
        if len(rows)!=2:
            raise ValueError('Neck v2: missing native edge '+str((a,b)))
        j,k=map(int,rows)
        u=t[j].tolist();v=t[k].tolist()
        if u[(u.index(a)+1)%3]!=b:a,b=b,a
        if v[(v.index(b)+1)%3]!=a:
            raise ValueError('Neck v2: collar winding mismatch')
        c=next(x for x in u if x not in (a,b));d=next(x for x in v if x not in (a,b))
        if {c,d}!={expected_c,expected_d}:
            raise ValueError('Neck v2: triangle neighbourhood is not the original head')
        # Select from the SAME former quad, never nearest UV or some other UV
        # island of e.g. 580. Retain each row's original corners when possible.
        mates={i:(w,take[w].copy()) for w in rows for i in t[w]}
        for row,old,new in ((j,u,[c,a,d]),(k,v,[c,d,b])):
            previous=take[row].copy()
            for col,vid in enumerate(new):
                if vid in old:take[row,col]=previous[old.index(vid)]
                else:
                    other,uv=mates[vid]
                    old_other=(u if other==j else v)
                    take[row,col]=uv[old_other.index(vid)]
            t[row]=new
    if not np.array_equal(original.ravel()[take],t):
        raise AssertionError('Neck corner provenance changed vertex identity')
    t.flags.writeable=False;take.flags.writeable=False
    return t,take


def retile_face(face_triangles):
    """Return (new triangles, tri-corner indices into original flat loop array).
    No rows are added and the material of each row is retained. The repair
    operates only on the original collar; unknown layouts fail closed.
    """
    t=np.asarray(face_triangles)
    if t.ndim!=2 or t.shape[1]!=3 or t.dtype.kind not in 'iu':
        raise ValueError('Neck v2: expected indexed Face triangles')
    new,src=_map(t.shape,np.ascontiguousarray(t,dtype='<i4').tobytes())
    return new.astype(t.dtype,copy=True),src.copy()
