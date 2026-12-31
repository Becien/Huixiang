"""Fast static/material validation; no user project or Blender writes.
Run: python -B -X utf8 tools/test_body_viewport.py
"""
from pathlib import Path
import base64,json,threading,sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio'
sys.path.insert(0,str(ROOT))
from native53.state import default_preset
from portrait_view import surface

class Fixture:
    lock=threading.RLock()
    def _live(self,stamp):
        assert stamp=='fixture'
        return {'ordinary':{'native_preset':default_preset()}}

atlas=json.loads((ROOT/'atelier13/viewport_uv.json').read_text('utf8'))['Body']
t=np.frombuffer(base64.b64decode(atlas['indices']),dtype='<u2')
uv=np.frombuffer(base64.b64decode(atlas['uv']),dtype='<f4')
assert atlas['material']=='AK_BodySkin' and atlas['encoding']=='le-u16-f32/base64'
assert len(t)==92946 and len(uv)==185892 and t.max()==17514 and np.isfinite(uv).all()
p=Fixture();legacy=surface(p,'fixture')
base=surface(p,'fixture',include_body=True)
known=[k for k in base['textures'] if k.startswith('Art/Paint/') or k in ('Art/Neutral/FaceBare.png','Art/ReferenceLocal/RefOption.png')]
draft=surface(p,'fixture',{'CustomIsSkinColorFree':True,'CustomizeSkinColorR':110,'CustomizeSkinColorG':196,'CustomizeSkinColorB':232},known,True)
assert 'AK_BodySkin' not in legacy['materials']
assert 'Art/Paint/BodyTone.png' not in legacy['textures']
assert {'Art/Paint/BodyTone.png','Art/Paint/RibMask.png'} <= base['textures'].keys()
assert draft['materials']['AK_BodySkin']['tint_srgb']==[110/255,196/255,232/255]
assert not (set(known)&draft['textures'].keys())
assert sum(map(len,draft['textures'].values()))<sum(map(len,base['textures'].values()))*.2
print('PASS source atlas cardinality, native skin RGB, static texture transfer cache and face-only compatibility')
