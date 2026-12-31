"""Manual full-recipe files. Engine recipes and legacy MCP formats remain unchanged."""
import copy
import json
from . import schema
from native53.rig_profile import selected

FILE_SCHEMA='huixiang.manual-file/1'
LIMIT=500_000
_KEYS={'schema','rigProfile','recipe'}

def _validate(recipe):
    if not isinstance(recipe,dict) or recipe.get('schema')!=schema.SCHEMA:
        raise ValueError('这不是完整的绘相配方。仅体型、面部或导出清单文件不能单独载入；请选择完整的绘相 JSON。')
    try:
        ordinary=recipe.get('ordinary')
        face=ordinary.get('face53_v09') if isinstance(ordinary,dict) else None
        if not isinstance(face,dict) or set(face)!={'schema','template','values','options'}:
            raise ValueError('普通五官数据字段缺失或无法识别。')
        schema.unpack(recipe)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
        raise ValueError('配方不完整、参数无效或版本不兼容。未改动当前模型。'+str(exc)) from exc
    return copy.deepcopy(recipe)

def pack(recipe,profile=None):
    """Produce one complete JSON file without changing the strict engine format."""
    return {'schema':FILE_SCHEMA,'rigProfile':selected(profile),'recipe':_validate(recipe)}

def unpack(doc,profile=None):
    """Accept a complete old bare recipe or a v1 manual file with matching rig."""
    active=selected(profile)
    if isinstance(doc,dict) and doc.get('schema')==FILE_SCHEMA:
        if set(doc)!=_KEYS or doc.get('rigProfile') not in ('human53','human89'):
            raise ValueError('绘相文件的信息不完整或骨架版本无效。未改动当前模型。')
        saved=doc['rigProfile']
        if saved!=active:
            want='旧53骨' if saved=='human53' else '新版89骨'
            actual='旧53骨' if active=='human53' else '新版89骨'
            raise ValueError(f'此配方明确保存为{want}，当前为{actual}。未改动当前模型。请用相同骨架版本重新启动绘相（HUIXIANG_RIG_PROFILE={saved}）。')
        doc=doc['recipe']
    return _validate(doc)

def _pairs(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:
            raise ValueError('JSON 有重复字段：'+key[:80])
        obj[key]=value
    return obj

def _nonfinite(token):
    raise ValueError('JSON 不允许非有限数值：'+token)

def loads(text,profile=None):
    if not isinstance(text,str):
        raise ValueError('请选择 JSON 文件。')
    try:
        if not 0<len(text.encode('utf8'))<=LIMIT:
            raise ValueError('JSON 文件为空或大于 500 KB。')
        doc=json.loads(text.lstrip('\ufeff'),object_pairs_hook=_pairs,parse_constant=_nonfinite)
        json.dumps(doc,allow_nan=False)
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        raise ValueError('JSON 格式错误或文件过大。未改动当前模型。'+str(exc)) from exc
    return unpack(doc,profile)
