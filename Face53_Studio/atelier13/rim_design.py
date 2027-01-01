"""Four-edge art direction, applied to the actual 26-station aperture.
The parameters are normalized requests. Measurements always come from the mesh."""
import numpy as np
import math
from . import fields13,rim_field,rim_core,schema

TITLES={'top':'上缘','inner':'内侧','bottom':'下缘','outer':'外侧'}
QUAD={'classic':'经典短底','sharp':'上挑长眶','soft':'柔和高眶'}
GUIDE={'classic':'长上缘、短下缘，眼头与眼尾各有一段斜边。',
       'sharp':'横向舒展，眼尾略高，适合检查外侧收梢。',
       'soft':'较高的眶孔和柔和上弧，底边依然清楚。'}
SIDES=('both','left','right')
from . import lash_profiles

def catalog():
    care=sorted(set(rim_core.CATALOG)|{k for item in rim_field.PRESETS.values()for k in item})
    return dict(segments=[dict(id=k,name=TITLES[k],stations=ids)for k,ids in rim_field.EDGES.items()],
         styles=[dict(id=k,name=QUAD[k],help=GUIDE[k],values=vals)for k,vals in rim_field.PRESETS.items()],
         managed=care,axes=['length','curve','angle'],
         lashes=dict(styles=schema.LASH_STYLES,axes=schema.LASH_PARAMS,studio=lash_profiles.catalog()),
         scale='滑块从 −1 到 1。长度为正视弦长，弧度用最大有符号弧高表示，角度为弦与向外水平线的夹角。角度按眼头向眼尾或上端向下端计。左右按正面图像划分。')
def details(face,M=None):
    q=np.asarray(face,dtype=float).reshape(-1,3)
    rings=fields13.phys_rings(schema.params()if M is None else M)
    out={}
    for loop in rings:
        xyz=q[loop].copy()
        side='right'if np.mean(xyz[:,0])>0 else'left'
        p=xyz[:,[0,2]];p[:,0]*=1. if side=='right'else -1.
        per={}
        for key,ids in rim_field.EDGES.items():
            r=p[ids];vec=r[-1]-r[0];mag=float(np.linalg.norm(vec))
            if mag<1e-6:raise ValueError('眼角重合，请收回最近的改动。')
            direction=1. if key in ('top','outer')else -1.
            normal=direction*np.array([-vec[1],vec[0]])/mag
            dist=(r-r[0])@normal
            bend=float(dist[int(np.argmax(abs(dist)))])
            per[key]=dict(length_mm=round(mag,4),bow_mm=round(bend,4),
                angle_deg=round(math.degrees(math.atan2(vec[1],vec[0])),4),
                arc3d_mm=round(float(np.linalg.norm(np.diff(xyz[ids],axis=0),axis=1).sum()),4),
                vertices=loop[np.asarray(ids)].tolist())
        out[side]=dict(segments=per,ring=loop.tolist(),xyz_mm=xyz.round(4).tolist())
    return out
def units(v,field):
    if type(v)not in (int,float)or not -1<=v<=1:raise ValueError('请输入 −1 到 1 的数值。'+field)
    return float(v)
def pair(values,side,edge,args):
    if side not in SIDES or edge not in rim_field.EDGES or type(args)is not dict or set(args)-{'length','curve','angle'}:
        raise ValueError('请选择眶缘、左右眼和有效的参数。')
    for prop,value in args.items():
        v=units(value,prop)
        key='rim4.'+edge+'.'+prop;other='rim4diff.'+edge+'.'+prop
        prev=values.get(key,0.);offset=values.get(other,0.)
        left=prev-offset if side=='right'else v
        right=prev+offset if side=='left'else v
        for k,x in ((key,(left+right)*.5),(other,(right-left)*.5)):
            if abs(x)<1.e-9:values.pop(k,None)
            else:values[k]=round(x,8)
    return values
def controls(values):
    sides={}
    for sign,side in [(-1,'left'),(1,'right')]:
        edge={}
        for k in rim_field.EDGES:
            edge[k]={}
            for prop in ('length','curve','angle'):
                tail=k+'.'+prop
                edge[k][prop]=round(values.get('rim4.'+tail,0.)+sign*values.get('rim4diff.'+tail,0.),8)
        sides[side]=edge
    return sides
def design(session,stamp,*,preset=None,side='both',edges=None,form=None,target=None,lashes=None,reset_lashes=False,commit=False):
    if type(commit)is not bool or type(reset_lashes)is not bool or side not in SIDES:raise ValueError('请检查提交开关与左右标记。')
    if lashes is not None and reset_lashes:raise ValueError('选择与重置睫毛不能同时进行。')
    with session.lock:
        c=session._live(stamp);current=c['stage']['recipe']
        val=dict(current['values']);look=current.get('lashGuide')
        if reset_lashes:look=None
        if lashes is not None:
            if type(lashes)is not dict:raise ValueError('请传入睫毛参数字典。')
            look=schema.lash_guide(lash_profiles.merge(look,lashes,side))
        if preset=='lash':
            if side!='both' or not look or 'eyes' not in look:raise ValueError('套用配套眼眶需要可编辑款和双眼范围。')
            for k in rim_core.CATALOG:val.pop(k,None)
            val.update(lash_profiles.RIM_EXAMPLES[look['style']])
        elif preset is not None:
            if preset not in QUAD:raise ValueError('请选择已有四边眶型。')
            for k in catalog()['managed']:val.pop(k,None)
            val.update(rim_field.PRESETS[preset])
        if edges is not None:
            if type(edges)is not dict:raise ValueError('edges 应为眼眶各段的参数字典。')
            for k,arg in edges.items():pair(val,side,k,arg)
        if form is not None:val['rim4.form']=units(form,'form')
        if target is not None:
            from .rim_target import solve
            val=solve(session,stamp,val,side,target)['values']
        raw=session.draft(stamp,val,True);val=raw['values']
        face=raw['xyz']
        # Build the requested topology before mutating the portrait.
        if look and 'eyes'in look:
            from . import lash_form
            data=lash_form.generate(np.asarray(face).reshape(-1,3),fields13.phys_rings(schema.params()),look)
        if commit:
            if val!=current['values']or look!=current.get('lashGuide'):
                session.apply(stamp,val,True,lash=look)
            result=session.status()
            face=session.current['stage']['mesh']['Face']
        else:
            result=dict(stamp=stamp,preview_only=True,values=val,peak_mm=raw['peak_mm'])
        result.update(preview_only=not commit,form=val.get('rim4.form',0.),eyes=controls(val),
                      boundaries=details(face),lashGuide=look)
        if look and 'eyes'in look:
            if commit:data=lash_form.generate(np.asarray(face).reshape(-1,3),fields13.phys_rings(schema.params()),look)
            result['lashFit']={s:dict(width_mm=d['width'],controls=len(d['nodes']),
                blades=sum(v['enabled'] for v in look['eyes'][s]['tufts']),
                triangles=sum(len(p['t']) for p in data['pieces'] if p['eye']==s))
                for s,d in data['charts'].items()}
        if target is not None:result['target']=target
        return result
