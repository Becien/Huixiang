"""Static texture inputs for the local interactive viewport. Only current verified native material slots."""
from pathlib import Path
from native53.materials import material_plan
from native53.state import SOURCE_ROOT
from functools import lru_cache
import base64
@lru_cache(maxsize=10)
def image_source(rel):
    base=Path(SOURCE_ROOT).resolve()
    f=(base/rel).resolve(strict=True)
    if not f.is_relative_to(base/'Art') or f.suffix.lower()!='.png' or f.stat().st_size>8000000:
        raise ValueError('此材质不支持交互预览。')
    return 'data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode('ascii')
def surface(portrait,stamp):
    with portrait.lock:
        state=portrait._live(stamp)
        plan=material_plan(state['ordinary']['native_preset'])
        materials={k:a for k,a in plan['materials'].items() if k!='AK_BodySkin'}
        textures={a[i] for a in materials.values()for i in ('texture','emission') if a[i]}
        return dict(stamp=stamp,visible=plan['visible'],materials=materials,textures={s:image_source(s)for s in sorted(textures)})
