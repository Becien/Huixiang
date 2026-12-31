"""Registered Human53 v0.2 shape-control masks, no bone/skin weights.
Authored as pure indexed rest-space endpoint DISPLACEMENTS, never absolute output.
Metres/world xyz; return vectors in that same space. Requires NumPy only, no network."""
from pathlib import Path
import numpy as np

TOPOLOGY="13aed2a67f4b0b53445eac3827a784f5090c08120e06cd75bb17c032f55a3dc5"
_DATA = None
def _bank():
    global _DATA
    if _DATA is None:
        with np.load(Path(__file__).with_name('jaw_radius_E_v1.npz'),allow_pickle=False) as bank:
            _DATA = tuple(np.array(bank[k],dtype=np.float64) for k in ('rest','round','sharp'))
    return _DATA

def bind_world(rest_xyz, topology_signature):
    """Return (round displacement, sharp displacement, diagnostics) or raise ValueError.
    Failure must gate this axis only, not a legacy native-body export or unrelated sliders.
    On v<0 multiply sharp displacement by abs(v); on v>=0 multiply round by v.
    Zero is exact neutral. Clear former jaw.chinRadius coefficients, do not layer both."""
    if topology_signature != TOPOLOGY:
        raise ValueError('下颏圆钝：未标定的 Face 顶点拓扑，不能复制 E 权重。')
    ref, pos, neg = _bank()
    q=np.asarray(rest_xyz,dtype=np.float64)
    if q.shape!=ref.shape or not np.isfinite(q).all():
        raise ValueError('下颏圆钝：Face 顶点顺序或坐标无效。')
    # Any proper affine similarity + axial head scaling within tested range is allowed;
    # estimate from all indexed positions, reject local facial reshaping and mirror/shear.
    origin=ref.mean(0); target=q.mean(0)
    aff=np.linalg.lstsq(ref-origin,q-target,rcond=None)[0]
    scale=np.linalg.norm(aff,axis=1)
    if not (np.linalg.det(aff)>0 and scale.min()>=.5 and scale.max()<=2.0):
        raise ValueError('下颏圆钝：异常尺度或镜像变换，保留原生捏人输出。')
    axes=aff/scale[:,None]
    if np.max(abs(axes@axes.T-np.eye(3)))>.006:
        raise ValueError('下颏圆钝：检测到未标定的形变或剪切，保留原生捏人输出。')
    err=np.linalg.norm((ref-origin)@aff+target-q,axis=1)
    maxmetric=float(err.max()/scale.min()*1000)
    if maxmetric>.04:
        raise ValueError(f'下颏圆钝：该静止脸非 E 的整体平移/旋转/缩放（最大残差 {maxmetric:.3f}mm）。需要在本脸重新标定，未应用 E 权重。')
    return pos@aff,neg@aff,{'rest_max_residual_mm':maxmetric, 'affine_scales':scale.tolist(),
         'model':'E indexed, three-dimensional two-endpoint jaw cage; cheeks/lips/eyes/skinning separate'}
