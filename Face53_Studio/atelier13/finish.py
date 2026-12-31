"""Final fitting policy. Dimensions are native slider units, never centimetres."""
from copy import deepcopy
from native53 import state
ID='huixiang_finish'
VERSION='hx.character-finish/3'
LEGACY_VERSION='hx.character-finish/1'
R2_VERSION='hx.character-finish/2'
VOLUME=('CustomizeBoobs',)
OLD_VOLUME=('CustomizeBoobs','CustomizeSuperBoobs','CustomizeHyperBoobs')
FIELDS=tuple(k for k,v in state.FIELDS.items() if v['tab']=='胸型' and not v['toggle'])
ADJUSTABLE=VOLUME+('Bust.Depth','Bust.Shade')
OLD_FIELDS=tuple(k for k,v in state.SOURCE_FIELDS.items() if v['tab']=='胸型' and not v['toggle'])
R2_FIELDS=tuple(k for k in OLD_FIELDS if k not in state.RETIRED_SHAPES)+tuple(state.CHEST_POSE_FIELDS)
def specs_for(version):
    if version==LEGACY_VERSION:return {k:state.SOURCE_FIELDS[k] for k in OLD_FIELDS}
    if version==R2_VERSION:return {k:(state.SOURCE_FIELDS if k in state.SOURCE_FIELDS else state.FIELDS)[k] for k in R2_FIELDS}
    return {k:state.FIELDS[k] for k in FIELDS}
def check_mapping(d,version=VERSION):
    specs=specs_for(version)
    return type(d)==dict and set(d)==set(specs) and all(type(d[k])==int and specs[k]['min']<=d[k]<=specs[k]['max'] for k in specs)
def raise20(name,raw,version=VERSION):
    adjust=OLD_FIELDS if version==LEGACY_VERSION else OLD_VOLUME+('Bust.Depth','Bust.Shade') if version==R2_VERSION else ADJUSTABLE
    if name not in adjust:return raw
    spec=specs_for(version)[name]
    return max(spec['min'],min(spec['max'],(raw*6+2)//5))
def adjusted(before,version=VERSION):
    return {k:raise20(k,x,version) for k,x in before.items()}
def trace(p):
    record=p.get(ID)
    if record is None:return None
    if not isinstance(record,dict) or set(record)!={'schema','factor','before','after','mode'} or record['schema'] not in (VERSION,R2_VERSION,LEGACY_VERSION) or record['factor']!=1.2 or record['mode']not in ('auto','flat'):
        raise ValueError('定稿记录不明，请从未经定稿的配方重新制作。')
    version=record['schema'];s,t=record['before'],record['after']
    if not check_mapping(s,version) or not check_mapping(t,version) or (adjusted(s,version) if record['mode']=='auto' else s)!=t:
        raise ValueError('定稿前后记录不一致。')
    if version!=VERSION:
        # Original bytes remain archived in the preset. Adapt presentation and
        # restoration to current controls exactly as the native recipe migration.
        def new(d):
            out={k:d[k] if k in d else state.FIELDS[k]['initial'] for k in FIELDS}
            total=d['CustomizeBoobs']+2*d['CustomizeSuperBoobs']+4*d['CustomizeHyperBoobs']
            out['CustomizeBoobs']=min(150,total)
            if version==LEGACY_VERSION:
                f=min(1,max(0,total/50));fraction=f*f*(2-f)
                mm=max(0,d['CustomizeNipple']-50)*.06*fraction*(p['values']['CustomizeHeight']/160.)
            else:
                mm=d['CustomizeNipple']*.1
                for k in ('ChestPose.Horizontal','ChestPose.Vertical'):out[k]=round(50+d[k]/2)
            out['CustomizeNipple']=min(100,round(mm*100/6))
            return out
        return {**record,'before':new(s),'after':new(t)}
    return record
def plan(preset,mode='auto'):
    if mode not in ('auto','flat','restore'):raise ValueError('定稿方式无效。')
    p=state.validate_preset(preset)
    here={k:state._read(p,k)for k in FIELDS}
    marked=trace(p)
    flat=all(here[k]==0 for k in VOLUME)
    result=deepcopy(here)
    why='automatic'
    if mode=='restore':
        if marked is None:why='untouched'
        else:
            if here!=marked['after']:
                raise ValueError('定稿后又改过胸型。为保留手动值，请先另存或打开定稿前的配方。')
            result=deepcopy(marked['before']);del p[ID];why='restored'
    elif marked:
        why='finalized' if here==marked['after'] else 'manual-after-finish'
    elif flat:
        why='flat'
    else:
        if mode=='flat':why='flat-by-design'
        else:result=adjusted(here)
        p[ID]=dict(schema=VERSION,factor=1.2,mode=mode,before=deepcopy(here),after=deepcopy(result))
    for k,v in result.items():state._set(p,k,v)
    report=dict(schema=VERSION,mode=mode,reason=why,changed=p!=preset,flat=flat or (p.get(ID)or{}).get('mode')=='flat',
                before=here,after=result,record=p.get(ID),capped=[k for k in ADJUSTABLE if why=='automatic' and (here[k]*6+2)//5>state.FIELDS[k]['max']])
    return p,report
def finish(session,stamp,mode='auto',commit=False,mesh=False):
    if type(commit)is not bool:raise ValueError('提交标记必须是布尔值。')
    with session.lock:
        c=session._live(stamp)
        session._check(c['stage'])
        target,report=plan(c['ordinary']['native_preset'],mode)
        if not commit:return dict(stamp=stamp,preview_only=True,finish=report)
        if report['changed']:
            from .lower_service import plain
            plain(c)
            session._prepare(dict(c['ordinary'],native_preset=target),c['stage']['recipe']['values'],c['label'],c['stage']['recipe'].get('lashGuide'))
        answer=session.status(mesh=mesh)
        answer.update(preview_only=False,finish=report)
        return answer

def export(session,stamp,purpose='auto',name=None):
    """Apply a single composition policy for UI and MCP. Exact never edits the scene."""
    if name is not None:
        from .named_export import checkname
        checkname(name)
    if purpose not in ('auto','character','flat','exact'):
        raise ValueError('请选择自动、角色、平胸或原样导出。')
    with session.lock:
        c=session._live(stamp)
        if purpose=='exact' or (purpose=='auto' and not c['pending_fit']):
            return session.export(stamp,name)
        q=finish(session,stamp,'flat' if purpose=='flat' else 'auto',True)
        return dict(session.export(q['stamp'],name),finish=q['finish'])
