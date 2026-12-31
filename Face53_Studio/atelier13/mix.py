"""Region-limited interpolation between two public portrait recipes on the current body."""
import math
from . import schema
from .session import safe_name,examples,_read,state,common
from contour12.session import _recipe
# Keep body, head scaling, ear length, iris, expression sheets, brows, makeup and color choices.
SHAPE='Form.FaceRound Form.ChinRound Form.ChinWidth CustomizeChinLength Form.Jaw CustomizeCheekFat CustomizeLoliFace Form.Round Form.Height Form.Width Form.Back Form.NoseDepth Form.MouthWidth Form.MouthHeight Form.MouthArc CustomizeEyeSize CustomizeTareme CustomizeEyeDist CustomizeEyeHeight'.split()
KEEP={'brow.clearance','brow.tilt','eyePart.irisScale'}
def blend(portrait,stamp,amount,*,name=None,recipe=None):
    if type(amount)not in (int,float)or not math.isfinite(amount)or not 0<=amount<=1:raise ValueError('混合比例必须是 0 到 1 之间的数值。')
    if (name is None)==(recipe is None):raise ValueError('选择一个配方名称或导入一个完整配方。')
    with portrait.lock:
        current=portrait._live(stamp)
        original=current['stage']
        portrait._check(original)
        if name is not None:
            key=safe_name(name)
            f=examples().get(key,portrait.presets/(key+'.hx.json'))
            if not f.is_file()or f.is_symlink()or f.stat().st_size>500000:raise ValueError('未找到配方。')
            recipe=_read(f)
        if 'lowerFace'in original['recipe']or (type(recipe)is dict and 'lowerFace'in recipe):
            raise ValueError('混合会重建眼部基准。请先用普通定型配方混合，最后再做保眼修形。')
        prev,a=schema.unpack(original['recipe']);dst,b=schema.unpack(recipe)
        if amount==0:return portrait.status()
        native=state.NativeState(prev['native_preset'])
        def lerp(v,w):return (1.-amount)*v+amount*w
        left=prev['native_preset'];right=dst['native_preset']
        native.set_controls({k:round(lerp(state._read(left,k),state._read(right,k)))for k in SHAPE})
        x,y=common.decode(prev['face53_v09']),common.decode(dst['face53_v09'])
        extended={k:x[k] if k in KEEP else lerp(x[k],y[k])for k in x}
        src=_recipe(native.preset,extended)
        fields={k:lerp(a.get(k,0),b.get(k,0))for k in sorted(set(a)|set(b))}
        baseline=original['report']['all_positions_sha']['Body']
        before=portrait.generation
        try:
            portrait._prepare(src,fields,'混合 · '+str(name or '外部配方')+' '+str(round(amount*100))+'%',original['recipe'].get('lashGuide'))
            portrait.current['origin']=current.get('origin',original['recipe'])
            portrait.current['pending_fit']=any(portrait.current['stage']['recipe'][k]!=portrait.current['origin'][k]for k in ('ordinary','values'))
            now=portrait.current['stage']['report']
            if now['all_positions_sha']['Body']!=baseline:raise ValueError('混合改变了身体坐标，已撤回。')
            return portrait.status()
        except Exception:
            portrait.current=current;portrait.generation=before
            raise
