"""Independent lateral contour morph, not an old chest-bottom-width slider.

The source authored Breadth Y component is a compact smooth envelope; its
actual XYZ displacement is NOT reused. Build a symmetric pure-X expansion
about each local apex, using this envelope on the immutable indexed surface.
That makes the new width independent of angular bone spreading, translations,
depth and detail protrusion. Migrated topology supplies interpolated envelope.
"""
import numpy as np

CONTROL='Bust.OuterWidth'
HALF_WIDTH_SCALE=.20
CENTER_IDS=(11295,13209)

def coefficient(volume, value):
    """Neutral 50; signed change, fades to zero with no authored volume."""
    t=np.clip(float(volume)/50.,0.,1.)
    fraction=t*t*(2.-t)
    return (float(value)-50.)/50.*float(fraction)

def delta(mesh):
    """Pure-X vertex displacement at maximum nominal amplitude."""
    q=mesh['rest'];raw=mesh['deltas']['CK_BustBreadth']
    envelope=np.clip(raw[:,1]/.0034,0.,1.)
    # This is the author-provided locality envelope only, not the old
    # deformation. Use the material apex pair as stable centres.
    center=np.mean(np.abs(q[list(CENTER_IDS),0]))
    dx=(q[:,0]-np.sign(q[:,0])*center)*envelope*HALF_WIDTH_SCALE
    out=np.zeros_like(q,dtype=np.float64);out[:,0]=dx
    return out

def apply(mesh, q, preset):
    value=preset['bust'].get('OuterWidth',50)
    volume=preset['values']['CustomizeBoobs']
    strength=coefficient(volume,value)
    if strength==0:return q
    return q+strength*delta(mesh)
