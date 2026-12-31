"""Native Human53 ShapeDriver.cs mathematical port; raw percentages.

Profile's CK destinations form exact named mesh→shape mapping. No clamping
shape outputs to [-100,100], and no placeholder geometry. Dynamic BrowContact
is a second geometry-dependent phase; the 13 BrowSeat rails are zero until
that phase supplies their measured correction and possibly BrowHeight override.
"""
from __future__ import annotations
import math
from numbers import Real
from .state import PROFILE, flat_values, validate_preset

_BINDINGS=tuple((r['mesh'],r['key']) for r in PROFILE['shapes'])
_LOGICAL=tuple(sorted({key[3:] for _,key in _BINDINGS}))
_BROW_RAILS=tuple(f'BrowSeat{i:02d}' for i in range(13))
assert len(_BINDINGS)==len(set(_BINDINGS))==275 and len(_LOGICAL)==162

def clamp(v,a,b):
    return min(b,max(a,v))
def clamp01(v):
    return clamp(v,0.0,1.0)
def inverse_lerp(a,b,v):
    return clamp01((v-a)/(b-a)) if a!=b else 0.0
def smooth01(v):
    t=clamp01(v)
    return t*t*(3.0-2.0*t)
def pos(v):
    return clamp(v*2.0-100.0,0.0,100.0)
def neg(v):
    return clamp(100.0-v*2.0,0.0,100.0)
def shoulder(flat):
    """Exact BoneDriver.Shoulder shared with FitShoulder blendshape."""
    w=(flat['CustomizeShoulder']-50)*.02
    girth=clamp01((flat['CustomizeArm']-50)*.02)
    ribs=clamp01((flat['CustomizeUpperBody2']-50)*.02)
    return w if w>=0 else w*(1.0+w*(.26+.09*girth+.10*ribs))

def mesh_weights(logical):
    """Expand actual same-name weights across every profile destination."""
    out={}
    if set(logical)!=set(_LOGICAL):
        raise ValueError('Incomplete or unknown original CK logical mapping')
    for mesh, key in _BINDINGS:
        w=float(logical[key[3:]])
        if not math.isfinite(w):
            raise ValueError('Nonfinite CK weight '+key)
        out.setdefault(mesh,{})[key]=w
    return out

def evaluate(preset, expression_small_iris=0.0, basis=False, *, validated=False, brow_corrections=None):
    """Return all raw source CK weights + material-driving auxiliaries.
    Pupil input is an independent expression contribution, sampled BEFORE
    customization. There is no expression engine in this function.
    brow_corrections optionally replaces only BrowHeight/BrowSeat00..12 after
    geometry-dependent BrowContact, and must contain all 13 rail values.
    """
    if type(basis) is not bool or not isinstance(expression_small_iris,Real) or isinstance(expression_small_iris,bool) or not math.isfinite(expression_small_iris):
        raise ValueError('Invalid expression contribution or basis flag')
    p=preset if validated else validate_preset(preset)
    v=flat_values(p)
    weights=dict.fromkeys(_LOGICAL,0.0)
    visited=set()
    def write(name,w):
        if name not in weights:
            raise ValueError('Unbound source CK_'+name)
        weights[name]=float(w)
        visited.add(name)
    def pair(a,b,x):
        write(a,pos(x));write(b,neg(x))
    def between(prefix,samples,x,gain):
        # Index() leaves a null name if a listed anchor has no bound CK
        # (e.g. Support_80). Write(null,...) in source is explicitly a no-op.
        for i,s in enumerate(samples):
            name=prefix+str(s)
            if name not in weights:
                continue
            w=0.
            if x==s:w=1.
            elif x<s and i>0 and x>samples[i-1]:
                w=inverse_lerp(samples[i-1],s,x)
            elif x>s and i+1<len(samples) and x<samples[i+1]:
                w=1.0-inverse_lerp(s,samples[i+1],x)
            write(name,100.0*gain*w)
    integrated=v['CustomizeBoobs']+2*v['CustomizeSuperBoobs']+4*v['CustomizeHyperBoobs']
    t=clamp01(integrated/50.0)
    shadow=t*t*(3.-2.*t)*(v['Bust.Shade']/50.)
    rotation=-.1*clamp(integrated-200,0.,350.)+.05*clamp(integrated-350,0.,350.)
    if basis:
        return {'weights':weights,'mesh_weights':mesh_weights(weights),
                'integrated':integrated,'shadow':0.,'rotation_degrees':0.,
                'raw_brow_height':2*v['Form.BrowHeight']-100,
                'brow_contact_applied':False,'basis':True,'computed_static_shape_count':0}
    # Body(): source binding compensation, shape pairs and integrated chest.
    small_head=0. if v['CustomizeAdjustHeight'] else neg(v['CustomizeHead'])*.01
    neck=pos(v['CustomizeNeckThick'])
    write('NeckThick',neck*(1.-.0048*neck*small_head))
    write('NeckSlim',neg(v['CustomizeNeckThick']))
    write('ToeClearance',100.)
    write('FitHipFold',100.)
    def length(x):return (x-50)*(1. if x<50 else 2.)
    write('FitNeck',2*v['CustomizeNeck']-100)
    write('FitShoulder',100.*shoulder(v))
    write('FitArmLength',2*v['Limb.ArmLength']-100)
    write('FitShin',length(v['CustomizeLowerLegLength']))
    write('FitThigh',length(v['CustomizeThighsLength']))
    write('FitLumbar',length(v['CustomizeUpperBodyLength']))
    write('FitRibs',length(v['CustomizeUpperBodyLength2']))
    close=neg(v['CustomizeLegInterval'])
    write('FitLegClose',close)
    write('FitLegOpen',pos(v['CustomizeLegInterval']))
    write('FitCloseThigh',close*pos(v['CustomizeThighs'])*.01)
    write('FitCloseCalf',close*pos(v['CustomizeLowerLeg'])*.01)
    pair('Thigh_Big','Thigh_Slim',v['CustomizeThighs'])
    pair('Calf_Big','Calf_Slim',v['CustomizeLowerLeg'])
    pair('Arm_Big','Arm_Slim',v['CustomizeArm'])
    waist=v['CustomizeWaist']*(1.-.0028*pos(v['CustomizeUpperBody']))
    torso=pos(v['CustomizeUpperBody'])*(1.-.0022*v['CustomizeWaist'])
    write('Torso_Wide',torso)
    write('Torso_Slim',neg(v['CustomizeUpperBody']))
    pair('Chest_Wide','Chest_Slim',v['CustomizeUpperBody2'])
    write('Waist_Wide',waist)
    pair('Butt_Big','Butt_Small',v['CustomizeButt'])
    write('Butt_Flatten',clamp01((v['CustomizeButt']-50)*.1)*100.)
    fraction=t*t*(2.-t)
    base_weight=100.*fraction
    parameter=50.*fraction if integrated<50 else integrated
    # Absolute length of the localized edit in the evaluated character's metres.
    write('Detail_Big',v['CustomizeNipple']*160./v['CustomizeHeight'])
    write('Detail_Small',0.)
    growth=clamp(2*integrated-100,0.,2000.)
    write('Breast_Rest',100.-base_weight)
    write('Breast_Base',base_weight)
    write('Breast_Big',growth)
    sn=math.sin(math.radians(-rotation))/math.sin(math.radians(25))
    cs=(1.-math.cos(math.radians(rotation)))/(1.-math.cos(math.radians(25)))
    write('Breast_BaseSwing',100.*sn)
    write('Breast_BaseArc',100.*cs)
    write('Breast_GrowthSwing',growth*sn/13.)
    write('Breast_GrowthArc',growth*cs/13.)
    between('Support_',PROFILE['support'],integrated,1.)
    between('WaistFollow_',PROFILE['follow'],parameter,waist*.01)
    between('TorsoFollow_',PROFILE['follow'],parameter,(torso-.5*neg(v['CustomizeUpperBody']))*.01)
    between('ChestFollow_',PROFILE['follow'],parameter,(pos(v['CustomizeUpperBody2'])-.5*neg(v['CustomizeUpperBody2']))*.01)
    h=s=u=b=0. # Four retired source shape keys are always zero.
    d=(v['Bust.Depth']-50)*.02
    power=h*h+s*s+u*u+b*b+d*d
    scale=base_weight*(1.+.58*smooth01(inverse_lerp(50,330,integrated)))/math.sqrt(1.+1.25*max(0.,power-1))
    scale*=1.-.28*(.01*neg(v['CustomizeUpperBody2']))*smooth01(inverse_lerp(2.5,5.,power))*smooth01(inverse_lerp(42,94,integrated))
    for name,value in [('BustHeight',h),('BustSpacing',s),('BustUpper',u),('BustBreadth',b),('BustDepth',d)]:
        write(name,value*scale)

    # Face(): signed local identity controls and linked form compensation.
    extremes=.02*(abs(v['Form.Height']-50)+abs(v['Form.Width']-50)+abs(v['Form.Back']-50))
    soften=smooth01(inverse_lerp(1.12,2.62,extremes))
    sharp=1.-.01*v['Form.Round']
    write('Skull_Round',v['Form.Round']+80.*soften*sharp*sharp)
    pair('Crown_High','Crown_Low',v['Form.Height'])
    pair('Cranium_Wide','Cranium_Narrow',v['Form.Width'])
    pair('Occiput_Deep','Occiput_Flat',v['Form.Back'])
    round_=v['Form.FaceRound']*.01
    cheeks=pos(v['CustomizeCheekFat'])*.01
    square=inverse_lerp(61,100,v['Form.Jaw'])
    jaw=pos(v['Form.Jaw'])
    if jaw>22:jaw=22.+(jaw-22.)/(1.+1.25*round_+.98*cheeks)
    write('Jaw_Wide',jaw)
    write('Jaw_Narrow',neg(v['Form.Jaw']))
    write('FaceRound',v['Form.FaceRound']/(1.+.32*cheeks+.16*square))
    write('ChinRound',v['Form.ChinRound']*(1.-.0036*v['Form.FaceRound']))
    for k in ('ChinWidth','NoseDepth','MouthWidth','MouthHeight','MouthArc','BrowHeight','BrowTilt'):
        write(k,2*v['Form.'+k]-100)
    face=100.*(1.-clamp01((v['CustomizeHeight']-120)*.025)) if v['CustomizeAdjustHeight'] else v['CustomizeLoliFace']
    pair('Face_Soft','Face_Mature',face)
    pair('EyeSize_Big','EyeSize_Small',v['CustomizeEyeSize'])
    pair('EyeDist_Wide','EyeDist_Narrow',v['CustomizeEyeDist'])
    pair('EyeHeight_Up','EyeHeight_Down',v['CustomizeEyeHeight'])
    pair('Tareme_Up','Tareme_Down',v['CustomizeTareme'])
    pair('BrowThick','BrowThin',v['CustomizeMayuThick'])
    pair('LashThick','LashThin',v['CustomizeMatsugeThick'])
    pair('LashLong','LashShort',v['CustomizeMatsugeLength'])
    write('BrowDog',v['CustomizeMayuDog'])
    write('CheekRound',400.*cheeks/(1.+.75*round_+.5*square))
    write('CheekSharp',neg(v['CustomizeCheekFat']))
    pair('ChinLong','ChinShort',v['CustomizeChinLength'])
    write('EyeDark',101. if v['CustomizeEyeDark'] else 0.)
    write('EarElf',v['CustomizeEarElf'])
    write('Yaeba_L',100. if v['CustomizeYaeba'] else 0.)
    write('Yaeba_R',100. if v['CustomizeYaeba'] else 0.)
    delta=v['CustomizeHitomiSize']-30
    balance=expression_small_iris-delta*(1.5 if delta<0 else 1.9)
    write('Pupil_Big',max(-balance,0.))
    write('Pupil_Small',max(balance,0.))
    # Every source CK except explicit geometry-dependent BrowSeat rail writes
    # must be evaluated. This makes future profile drift fail closed.
    missing=set(_LOGICAL)-visited
    if missing!=set(_BROW_RAILS):
        raise RuntimeError('Original CK evaluation coverage mismatch: '+','.join(sorted(missing)))
    if brow_corrections is not None:
        required=set(_BROW_RAILS)
        if not isinstance(brow_corrections,dict) or not required.issubset(brow_corrections) or set(brow_corrections)-required-{'BrowHeight'}:
            raise ValueError('Invalid geometry-dependent brow corrections')
        for k,w in brow_corrections.items():
            if not isinstance(w,Real) or isinstance(w,bool) or not math.isfinite(w):
                raise ValueError('Invalid brow value')
            if k in required and not -120.0001<=w<=180.0001:
                raise ValueError('BrowSeat exceeds source clamp [-120,180]')
            write(k,w)
    return {'weights':weights,'mesh_weights':mesh_weights(weights),
            'integrated':integrated,'shadow':shadow,'rotation_degrees':rotation,
            'raw_brow_height':2*v['Form.BrowHeight']-100,
            'brow_contact_applied':brow_corrections is not None,'basis':False,
            'computed_static_shape_count':len(set(_LOGICAL)-set(_BROW_RAILS))}
