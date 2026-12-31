"""Manual full-recipe files. Engine recipes and legacy MCP formats remain unchanged."""
import copy
import json
from . import schema
from native53.rig_profile import selected

FILE_SCHEMA='huixiang.manual-file/1'
LIMIT=500_000
_KEYS={'schema','rigProfile','recipe'}

def _validate(recipe):
    recipe=schema.current_face_shell(recipe)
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
    """Accept a tagged portrait or a manual envelope explicitly identifying this rig."""
    active=selected(profile)
    if isinstance(doc,dict) and doc.get('schema')==FILE_SCHEMA:
        if set(doc)!=_KEYS or doc.get('rigProfile')!=active:
            raise ValueError('绘相仅载入明确标记 Human89 骨架的完整配方。未改动当前模型。')
        doc=doc['recipe']
        if type(doc) is dict and 'rigProfile' not in doc:
            doc={**doc,'rigProfile':active}  # older explicit Human89 envelope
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
