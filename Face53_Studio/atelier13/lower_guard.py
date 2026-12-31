"""Deterministic portrait mask in the rest chart. True means uneditable.
Runtime dependencies are NumPy only. Units of the accepted anchor are world mm.
"""
import numpy as np
from . import fields13

def mask(points,tri,M):
    q=np.asarray(points['Face'],dtype=float)
    t=np.asarray(tri['Face'])
    if q.shape!=(1351,3)or not np.array_equal(t,M['full_tri']):
        raise ValueError('当前头部与原始拓扑不一致。')
    use=M['used'];ref=M['ref'];x,y,z=ref.T
    uvref=ref[np.isin(use,M['mouth'])].mean(0)
    _,cy,cz=uvref
    circle=fields13.phys_rings(M)
    integer=M['used'][M['tri']]
    near=np.unique(integer[np.any(np.isin(integer,circle),axis=1)])
    anchors=np.ones(len(q),dtype=bool)
    anchors[use]=False
    oral=np.unique(t[M['groups']<2])
    ink=np.unique(t[M['groups']==2])
    # Keep the orbital ring, its first neighbours, the cranium, the
    # common cervical seam and the back half of the head invariant.
    stable=(z>=cz+57.) | (y>cy+73.)
    stable|=M['collar']
    stable|=np.isin(use,near)
    ears=points['PointedEars']
    scale=np.clip(np.ptp(q[use,0])/np.ptp(x),.6,1.6)
    for i in range(0,len(use),128):
        diff=q[use[i:i+128],None,:]-ears[None,:,:]
        stable[i:i+128]|=np.min(np.einsum('ijk,ijk->ij',diff,diff),axis=1)<(max(8.5,9.5*scale))**2
    stable|=M['pair'] & stable[M['mirror']]
    anchors[use]=stable
    if np.any(anchors[np.intersect1d(oral,use)]):raise ValueError('保护带与唇缘重合。')
    anchors[oral]=False
    anchors[ink]=False
    if not np.all(anchors[circle]):raise ValueError('未保护眼眶。')
    return anchors
