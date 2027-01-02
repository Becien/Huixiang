"""Portable studio lashes. Distances are fractions of this eye's aperture width.

Left/right are the front image, same convention as rim_design. Both use a local
X pointing outward and Z up. There is no stored face, world-space mesh or bone ID.
"""
from copy import deepcopy

STYLES = {'lune':'弧月','flight':'长翎','silk':'清羽','bouquet':'绒扇',
          'halo':'圆翘','dew':'垂弧','dash':'平锋','prism':'三翎'}
SIDES = ('left','right')
# Each eye carries an explicit editable snapshot so future changes to the
# library cannot change an already saved face.
LIMITS = dict(upper=[.012,.205], lower=[.003,.048], start=[.07,.55], end=[.48,.95],
              toe=[.022,.19], hook=[.28,1.], relief=[0.,1.],
              wingX=[.075,.415], wingZ=[-.18,.205], pivot=[0.,1.],
              arch=[-.040,.040], seat=[-.015,.035])
TUFT = dict(at=[.08,.98], dx=[-.23,.36], dz=[-.19,.285], width=[.009,.120],
            bend=[-.8,.8], lift=[0.,1.])
KINDS = ('upper','under','lower')
SECTIONS = {'keel':'三棱','diamond':'四棱','sheet':'薄片'}
MAX_TUFTS = 16

def _tuft(kind,at,dx,dz,width,bend=0.,lift=.42,section=None):
    return dict(kind=kind,at=at,dx=dx,dz=dz,width=width,bend=bend,lift=lift,enabled=True,
                section=section or ('sheet' if kind=='lower' else 'keel'))

def _eye(upper,lower,start,end,toe,wingX,wingZ,hook,relief,tufts,pivot=0.,show=True):
    return dict(upper=upper,lower=lower,start=start,end=end,toe=toe,wingX=wingX,wingZ=wingZ,
                hook=hook,relief=relief,pivot=pivot,arch=0.,seat=0.,showLower=show,tufts=[_tuft(*x) for x in tufts])

# Prototype families, not character meshes. A rounded crown, a long rising
# shoulder, a fine low arc and a denser outward fan use the same strip layout.
PROFILES = {
 'lune': _eye([.080,.128,.159,.171,.145],[.011,.019,.013],.205,.695,.122,.229,.028,.76,.48,[
    ('upper',.49,.050,.155,.066,-.21),('upper',.71,.113,.131,.086,-.24),
    ('upper',.91,.178,.061,.074,-.21),('lower',.62,.082,-.066,.040,.13),
    ('lower',.76,.075,-.080,.053,.15),('lower',.875,.075,-.050,.045,.15)]),
 'flight': _eye([.070,.104,.145,.164,.130],[.010,.015,.009],.163,.604,.148,.335,.124,.82,.64,[
    ('upper',.54,.229,.134,.080,-.22),('upper',.80,.206,.101,.066,-.25),
    ('under',.854,.139,-.064,.051,.17),('lower',.42,.037,-.042,.025,.13),
    ('lower',.61,.072,-.091,.049,.12),('lower',.735,.052,-.088,.030,.11),
    ('lower',.846,.055,-.065,.033,.18)]),
 'silk': _eye([.040,.074,.095,.101,.090],[.007,.012,.007],.262,.61,.114,.236,.006,.91,.24,[
    ('upper',.46,.094,.090,.047,-.24),('upper',.827,.136,.061,.049,-.24),
    ('lower',.69,.069,-.042,.028,.22)]),
 'bouquet': _eye([.09,.139,.170,.183,.158],[.016,.024,.020],.142,.799,.131,.27,.067,.75,.76,[
    ('upper',.235,-.108,.099,.059,.19),('upper',.50,.123,.143,.074,-.24),
    ('upper',.691,.177,.122,.087,-.27),('upper',.84,.196,.114,.080,-.24),
    ('upper',.937,.202,.036,.065,-.24),('under',.93,.113,-.064,.040,.11),
    ('lower',.218,-.062,-.041,.026,-.18),('lower',.39,.039,-.072,.032,.09),
    ('lower',.586,.052,-.096,.052,.18),('lower',.715,.069,-.097,.044,.14),
    ('lower',.817,.095,-.073,.055,.16),('lower',.91,.103,-.041,.035,.2)]),
 'halo': _eye([.045,.115,.168,.185,.137],[.009,.019,.014],.29,.67,.079,.268,.021,.66,.71,[
    ('upper',.68,.154,.119,.071,-.19),('upper',.205,-.050,-.054,.035,.13),
    ('lower',.568,.044,-.039,.018,.12),('lower',.652,.046,-.034,.020,.19)],pivot=.22),
 'dew': _eye([.033,.084,.117,.128,.094],[.007,.015,.011],.376,.694,.068,.157,-.065,.59,.39,[
    ('upper',.625,.097,.171,.085,-.115,.36),
    ('lower',.566,.044,-.059,.026,.16),('lower',.627,.033,-.044,.021,.14),
    ('lower',.693,.026,-.020,.012,.08)],pivot=.91),
 'dash': _eye([.092,.132,.106,.132,.104],[.009,.013,.010],.23,.67,.117,.299,.035,.69,.21,[
    ('upper',.456,.085,.069,.075,.06,.30),('upper',.707,.076,.054,.062,-.06,.27)],
    pivot=.30,show=False),
 'prism': _eye([.070,.125,.177,.196,.155],[.010,.019,.010],.212,.565,.146,.355,.036,.78,.64,[
    ('upper',.28,-.105,.086,.055,.22,.45,'diamond'),
    ('upper',.56,.092,.139,.088,-.17,.64,'diamond'),
    ('upper',.807,.168,.102,.073,-.20,.57,'diamond'),
    ('under',.98,.170,-.156,.059,.10,.43,'sheet'),
    ('lower',.22,-.038,-.030,.016,-.12),
    ('lower',.57,.049,-.054,.043,.11),('lower',.763,.074,-.053,.043,.16),
    ('lower',.916,.084,-.034,.032,.13)],pivot=.12)
}
# Optional matching examples. Applying a lash style never silently changes a face.
RIM_EXAMPLES={
    'lune':{'rim4.form':0.16, 'rim4.top.curve':0.28, 'rim4.top.angle':0.07, 'rim4.bottom.curve':0.26, 'rim4.inner.length':0.21, 'rim4.outer.length':0.23},
    'flight':{'rim4.form':0.8, 'rim4.top.curve':-0.56, 'rim4.top.angle':0.39, 'rim4.bottom.angle':0.16, 'rim4.outer.angle':-0.14},
    'silk':{'rim4.form':0.58, 'rim4.top.curve':-0.29, 'rim4.top.length':0.22, 'rim4.top.angle':-0.11, 'rim4.bottom.curve':0.11},
    'bouquet':{'rim4.form':0.31, 'rim4.top.curve':0.19, 'rim4.top.length':-0.31, 'rim4.top.angle':0.12, 'rim4.inner.length':0.22, 'rim4.outer.length':0.33},
    'halo':{'rim4.form':-0.42, 'rim4.top.length':-0.56, 'rim4.top.curve':0.33, 'rim4.top.angle':0.16, 'rim4.inner.length':0.49, 'rim4.outer.length':0.52, 'rim4.bottom.curve':0.65, 'rim4.bottom.length':-0.36},
    'dew':{'rim4.form':-0.46, 'rim4.top.length':-0.62, 'rim4.top.curve':0.35, 'rim4.top.angle':-0.55, 'rim4.inner.length':0.51, 'rim4.outer.length':0.51, 'rim4.bottom.curve':0.63, 'rim4.bottom.length':-0.22},
    'dash':{'rim4.form':0.98, 'rim4.top.curve':-0.73, 'rim4.top.angle':-0.3, 'rim4.bottom.curve':0.43, 'rim4.inner.length':0.27, 'rim4.outer.length':0.34},
    'prism':{'rim4.form':0.34, 'rim4.top.curve':-0.27, 'rim4.top.angle':0.24, 'rim4.inner.length':0.25, 'rim4.outer.length':0.3, 'rim4.bottom.curve':0.28},
}
DEFAULTS = {k:_tuft(k,.66,.12 if k!='lower' else .068,.135 if k=='upper' else -.076,
                     .061 if k!='lower' else .04,-.18 if k=='upper' else .15) for k in KINDS}

def catalog():
    return dict(profiles=deepcopy(PROFILES),limits=deepcopy(LIMITS),tuftLimits=deepcopy(TUFT),
                defaults=deepcopy(DEFAULTS),sections=SECTIONS.copy(),maxTufts=MAX_TUFTS,
                pairedRims=deepcopy(RIM_EXAMPLES),
                units='单眼眼孔宽度的倍数。正面画面左右，各自向外为 +X，向上为 +Z。')

def _require(cond,msg):
    if not cond:raise ValueError('睫片 · '+msg)

def _number(value,limits,label):
    a,b=limits
    _require(type(value) in (int,float) and a<=value<=b,f'{label} 须在 {a} 到 {b} 之间')
    return float(value)

def _valid_eye(style,patch):
    default=PROFILES[style]
    _require(type(patch) is dict and not set(patch)-set(default),'眼侧配置包含未知字段')
    eye={**default,**patch}
    for k in ('upper','lower'):
        a=eye[k]
        _require(type(a) is list and len(a)==len(default[k]),k+' 控制点数量不符')
        eye[k]=[_number(x,LIMITS[k],k) for x in a]
    for k in LIMITS.keys()-{'upper','lower'}:
        eye[k]=_number(eye[k],LIMITS[k],k)
    _require(eye['end']-eye['start']>=.12-1e-9,'下睫起止至少相隔 0.12')
    _require(type(eye['showLower']) is bool,'下睫开关须为布尔值')
    items=eye['tufts']
    _require(type(items) is list and len(items)<=MAX_TUFTS,f'每眼副睫限 {MAX_TUFTS} 束')
    eye['tufts']=[]
    for a in items:
        _require(type(a) is dict and a.get('kind') in KINDS,'副睫类型应为 upper、under 或 lower')
        t=DEFAULTS[a['kind']]
        _require(not set(a)-set(t),'副睫包含未知字段')
        row={**t,**a}
        _require(type(row['enabled']) is bool,'副睫开关须为布尔值')
        _require(type(row['section']) is str and row['section'] in SECTIONS,'副睫截面须为三棱、四棱或薄片')
        for k,limits in TUFT.items():row[k]=_number(row[k],limits,k)
        _require(row['dx']**2+row['dz']**2>=.025**2-1e-10,'梢端过近，请拉开根梢距离')
        _require(not row['enabled'] or row not in eye['tufts'],'存在完全重合的副睫')
        eye['tufts'].append(row)
    return eye

def eyes(style,data):
    _require(type(data) is dict and not set(data)-set(SIDES),'眼侧仅支持 left 和 right')
    return {s:_valid_eye(style,data.get(s,{})) for s in SIDES}

def merge(old,patch,side):
    """MCP patch convenience. 'edit' is a command only, never stored in a recipe."""
    old=old or {}
    patch=dict(patch)
    style=patch.get('style',old.get('style','split'))
    if not isinstance(style,str):raise ValueError('请指定睫毛款式。')
    if old.get('style')!=style:
        old={k:v for k,v in old.items() if k!='eyes'}
    if 'edit' in patch:
        _require(style in STYLES and 'eyes' not in patch,'edit 只用于可编辑款，不能和 eyes 同传')
        change=patch.pop('edit')
        _require(type(change) is dict,'edit 需要当前眼的局部修改')
        target=eyes(style,old.get('eyes',{}))
        for s in SIDES:
            if side in ('both',s):target[s].update(change)
        patch['eyes']=target
    return {**old,**patch}

# Pure parameter API, also usable in a Blender job without opening the editor.
LASH_STYLES={'swept':'细长上挑','split':'双束外翘','fan':'浓睫短扇','level':'平直眼尾',**STYLES}
LASH_PARAMS={'weight':'上睫厚度','length':'眼尾长度','angle':'眼尾上翘','fan':'分叉张开','lower':'下睫浓度'}
def lash_guide(v):
    if v is None:return None
    if type(v)is not dict or set(v)-set(LASH_PARAMS)-{'style','eyes'}:
        raise ValueError('请指定已登记的睫毛款式、调节轴或眼侧配置。')
    style=v.get('style','split')
    if type(style)is not str or style not in LASH_STYLES:raise ValueError('请选择可用的睫毛款式。')
    u={'style':style}
    for name in LASH_PARAMS:
        x=v.get(name,0.)
        if type(x)not in(int,float)or not -1.<=x<=1.:raise ValueError('睫毛数值应当在 −1 至 1 之间。')
        u[name]=float(x)
    if style in STYLES:u['eyes']=eyes(style,v.get('eyes',{}))
    elif 'eyes'in v:raise ValueError('独立控制点和副睫仅适用于可编辑款。')
    return u
