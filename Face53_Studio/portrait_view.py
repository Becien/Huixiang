"""Static texture inputs for the local interactive viewport. Only current verified native material slots."""
from pathlib import Path
from native53.materials import material_plan
from native53.state import SOURCE_ROOT, NativeState
from functools import lru_cache
import base64
@lru_cache(maxsize=10)
def image_source(rel):
    base=Path(SOURCE_ROOT).resolve()
    f=(base/rel).resolve(strict=True)
    if not f.is_relative_to(base/'Art') or f.suffix.lower()!='.png' or f.stat().st_size>8000000:
        raise ValueError('此材质不支持交互预览。')
    return 'data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode('ascii')
def surface(portrait,stamp,native=None,known=None,include_body=False):
    """Exact source material plan for a committed or draft native preset.
    Client may omit already-decoded static textures by supplying their paths.
    Does not change the portrait, commit or preset."""
    if native is not None and not isinstance(native,dict):
        raise ValueError('原生材质草稿需为控制表。')
    if known is not None and (not isinstance(known,list) or len(known)>32 or any(not isinstance(v,str) for v in known)):
        raise ValueError('无效材质缓存列表。')
    with portrait.lock:
        state=portrait._live(stamp)
        preset=state['ordinary']['native_preset']
        if native:
            draft=NativeState(preset);draft.set_controls(native);preset=draft.preset
        plan=material_plan(preset)
        materials={k:v for k,v in plan['materials'].items() if include_body or k!='AK_BodySkin'}
        textures={a[i] for a in materials.values() for i in ('texture','emission','rib_mask') if a[i]}
        return dict(stamp=stamp,visible=plan['visible'],materials=materials,textures={s:image_source(s) for s in sorted(textures-set(known or []))})

def body_geometry(portrait,stamp):
    import hashlib, numpy as np
    with portrait.lock:
        stage=portrait._live(stamp)['stage']; f=stage['path']/'points.npz'
        with f.open('rb') as src:
            if hashlib.file_digest(src,'sha256').hexdigest()!=stage['report']['mesh_sha']:
                raise ValueError('全身缓存已发生变化。')
        with np.load(f,allow_pickle=False) as pts:
            return dict(stamp=stamp,v=np.round(pts['Body'],4).ravel().tolist(),t=pts['t_Body'].ravel().tolist())

def committed_surface(portrait,request):
    return surface(portrait,request['stamp'],include_body=True,known=request.get('known'))
