"""Local posterior collar repair for the original 1351-point head (v3 output).

The rear three-quarter reference resolves to the Face 578--580 edge. A legacy
quad strip connects the 20-sample collar to the 16-sample nape with two long,
cross-column diagonals on ONE side. In particular a triangle is formed from
three consecutive vertices of the *same* collar ring. Its tilted edge changes
the actual outer profile; smooth shading cannot fix it.

Keep all source vertices, shape-key addresses and the entire shared 20-point
Body/Face rim. Retile the entire two-sided annulus with symmetric monotone spokes, and gently
space the two existing support rows along local anatomical columns. All point
operations are affine/local, not fixed XYZ offsets; each side uses its own
coordinates, preserving the input's asymmetry, transforms and length scale.
Positions can be in metres or millimetres. Call once on the original evaluated
mesh, never on the previous preview. No dependence on the screenshot camera.
"""
from functools import lru_cache
import hashlib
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
# Whole 20-to-16 annulus band: walk monotonically along its two rows.
# Each face has an edge on one row and two cross-row edges. The necessary
# two collapses per half are staggered; there is no same-row triangle or
# long diagonal crossing multiple anatomical columns.
STRIP_START, STRIP_END = 2582, 2618
_RIGHT = ((1331,1332,953),(1332,570,953),(1332,1333,570),
          (1333,571,570),(1333,1334,571),(1334,573,571),
          (1334,1335,573),(1335,576,573),(1335,1336,576),
          (1336,1337,576),(1337,578,576),(1337,1338,578),
          (1338,580,578),(1338,1339,580),(1339,582,580),
          (1339,1340,582),(1340,973,582),(1340,1341,973))
_MIRROR = {953:953,973:973,570:583,571:584,573:586,576:589,
           578:591,580:593,582:595}
_MIRROR.update({1331+i:1331+(20-i)%20 for i in range(11)})
# New left rows run from front to back just like the source left rows.
_LEFT = tuple(tuple(_MIRROR[x] for x in (r[0],r[2],r[1])) for r in _RIGHT)
_OUTER_SPACING = ((1319,1339,580,582,.55,.43,.75),
                  (1323,1343,593,595,.55,.43,.75),
                  (1320,1340,582,973,.20,.46,.70),
                  (1322,1342,595,973,.20,.46,.70),
                  (1321,1341,973,973,0.,.46,.70))
AFFECTED_FACE_IDS = tuple(sorted(set(AFFECTED_FACE_IDS)|{r[1] for r in _OUTER_SPACING}))


def refit_face(face_xyz):
    """Return new coordinates, retaining original order and all 20 seam points."""
    q=np.asarray(face_xyz)
    if q.shape!=(1351,3) or q.dtype.kind!='f':
        raise ValueError('Neck v3: expected original indexed floating-point Face(1351,3)')
    y=q.copy()
    for lo,top,a,b,f,t,g in _UPPER:
        hi=(1-f)*q[a]+f*q[b]
        y[top]=(1-g)*q[top]+g*((1-t)*q[lo]+t*hi)
    for lo,l,u,top,t,s,g,h in _COLUMNS:
        y[l]=(1-g)*q[l]+g*((1-t)*q[lo]+t*y[top])
        y[u]=(1-h)*q[u]+h*((1-s)*q[lo]+s*y[top])
    # Smooth the rear support loop between seam and upper loop. The original
    # 1339--1341 row abruptly doubles triangle height at the back of the head.
    # Use angular neighbour interpolation to maintain circumferential columns.
    for rim,mid,a,b,f,t,g in _OUTER_SPACING:
        upper=(1-f)*y[a]+f*y[b]
        y[mid]=(1-g)*q[mid]+g*((1-t)*q[rim]+t*upper)
    return y


@lru_cache(maxsize=4)
def _map(shape,buffer):
    original=np.frombuffer(buffer,dtype='<i4').reshape(shape)
    if original.shape!=(2618,3) or hashlib.sha256(original[STRIP_START:STRIP_END].tobytes()).hexdigest()!='f3f59c01315e49fb39416644bc518e7394e976d1b59a2ef7c49566e07bf2a1dc':
        raise ValueError('Neck v3: native collar topology does not match')
    t=original.copy()
    take=np.arange(t.size,dtype=np.int32).reshape(t.shape)
    for start,replacement in ((STRIP_START,_RIGHT),(STRIP_START+18,_LEFT)):
        stop=start+18
        old=original[start:stop]
        new=np.asarray(replacement,dtype=np.int32)
        if set(old.ravel())!=set(new.ravel()):
            raise ValueError('Neck v3: unexpected native collar layout')
        # Within each HALF of this strip UVs belong to one continuous chart.
        # At the back seam the mirrored half intentionally has another UV.
        # The Blender materializer additionally checks exact loop attributes.
        pool={}
        for i in range(start,stop):
            for j,v in enumerate(original[i]):
                pool.setdefault(int(v),i*3+j)
        for i,row in enumerate(new,start):
            for j,v in enumerate(row):
                take[i,j]=pool[int(v)]
        t[start:stop]=new
    if not np.array_equal(original.ravel()[take],t):
        raise AssertionError('Neck corner provenance changed vertex identity')
    t.flags.writeable=False;take.flags.writeable=False
    return t,take


def retile_face(face_triangles):
    """Return (new triangles, tri-corner indices into original flat loop array).
    No rows are added and each half of the collar retains its material. The repair
    operates only on the original collar; unknown layouts fail closed.
    """
    t=np.asarray(face_triangles)
    if t.ndim!=2 or t.shape[1]!=3 or t.dtype.kind not in 'iu':
        raise ValueError('Neck v3: expected indexed Face triangles')
    new,src=_map(t.shape,np.ascontiguousarray(t,dtype='<i4').tobytes())
    return new.astype(t.dtype,copy=True),src.copy()
