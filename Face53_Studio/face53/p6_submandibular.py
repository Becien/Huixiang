"""Independent broad lower sagittal jaw/neck-transition height station.

Native chin projection/height, higher gonion rotation, and shell width/depth
already exist. The actual low posterior underside needs a separate vertical
support, not a displaced neck ring or a target-specific vertex edit.
"""
import numpy as np
IDS=('jaw.submandibularLift',)
def extend(q,role,lm,deltas,backing=None):
    from .morph import ramp,bell
    if role!='face':return
    W,H,L=(lm[k]for k in ('W','H','lower'));f=lm['p0_features'];chin=lm['chin'];my=float(f['mouth_y']);mz=float(f['mouth_z']);nf=float(lm['neck'][:,1].min());x,y,z=q.T;ax=abs(x)
    # Source-derived sagittal zone just anterior to real front neck insertion.
    # Preserve the whole exact neck loop and its immediate first transition.
    nd=np.min(np.linalg.norm(q[:,None,:]-lm['neck'][None,:,:],axis=2),axis=1)
    neck=ramp(nd,.008*W,.085*W)
    posterior=ramp(y,my+.105*W,my+.245*W)*ramp(y,nf+.16*W,nf+.015*W)
    low=ramp(z,chin-.24*L,chin-.025*L)*ramp(z,mz+.045*L,chin+.12*L)
    lateral=ramp(ax,.37*W,.135*W)
    # Broad positive lift shortens/raises submandibular transition while keeping
    # anterior chin, mouth, upper jaw, face attachment and all neck vertices fixed.
    deltas['jaw.submandibularLift'][:,2]+=.030*H*neck*posterior*low*lateral
