"""Face53 v1. Rest-space, bilaterally symmetric, anatomical cage fields.
Target is one registered, neutral Human53 template, not arbitrary head meshes.
This module neither constructs geometry nor bakes a posing expression."""
from collections import Counter, defaultdict
import hashlib, json, math
import numpy as np

from . import common
import importlib
PARAM_IDS = PARAMETER_IDS = common.IDS
_P7_AXIS="mouth.mentolabialProjection"
_EXT_FIELDS = {
    'p2_rim_cage': ('rim.upper.25.lateral', 'rim.upper.25.vertical', 'rim.upper.25.depth', 'rim.upper.50.lateral', 'rim.upper.50.vertical', 'rim.upper.50.depth', 'rim.upper.75.lateral', 'rim.upper.75.vertical', 'rim.upper.75.depth', 'rim.lower.25.lateral', 'rim.lower.25.vertical', 'rim.lower.25.depth', 'rim.lower.50.lateral', 'rim.lower.50.vertical', 'rim.lower.50.depth', 'rim.lower.75.lateral', 'rim.lower.75.vertical', 'rim.lower.75.depth'),
    'p1_midface': ('midface.eyeBandHeight', 'orbit.innerCanthusX', 'orbit.outerCanthusX', 'orbit.innerCanthusZ', 'orbit.outerCanthusZ', 'orbit.innerCanthusDepth', 'orbit.outerCanthusDepth','lid.upperHeight','lid.lowerHeight','lid.lowerPeakU','lid.upperDepth','lid.lowerDepth'),
    'p0_contour': ('skull.height','skull.backDepth','skull.foreheadBulge','face.breadth','face.height','jaw.angleHeight','jaw.cornerRound','jaw.chinWidth','jaw.chinProjection','nose.rootDepth'),
    'p0_features': ('nose.vertical','nose.length','nose.tipLift','mouth.width','mouth.height','mouth.projection','mouth.cornerY'),
    'p0_orbit': ('orbit.spacing','orbit.height','orbit.depth','lid.openBias','lid.upperFlat','eyePart.irisScale','brow.clearance','brow.tilt'),
    "p3_shell_sections": ('shell.chinShoulder.medial.depth', 'shell.chinShoulder.anterior.width', 'shell.chinShoulder.anterior.depth', 'shell.chinShoulder.side.width', 'shell.chinShoulder.side.depth', 'shell.chinShoulder.posterolateral.width', 'shell.chinShoulder.posterolateral.depth', 'shell.jawBody.medial.depth', 'shell.jawBody.anterior.width', 'shell.jawBody.anterior.depth', 'shell.jawBody.side.width', 'shell.jawBody.side.depth', 'shell.jawBody.posterolateral.width', 'shell.jawBody.posterolateral.depth', 'shell.buccal.medial.depth', 'shell.buccal.anterior.width', 'shell.buccal.anterior.depth', 'shell.buccal.side.width', 'shell.buccal.side.depth', 'shell.buccal.posterolateral.width', 'shell.buccal.posterolateral.depth', 'shell.malar.medial.depth', 'shell.malar.anterior.width', 'shell.malar.anterior.depth', 'shell.malar.side.width', 'shell.malar.side.depth', 'shell.malar.posterolateral.width', 'shell.malar.posterolateral.depth', 'shell.forehead.medial.depth', 'shell.forehead.anterior.width', 'shell.forehead.anterior.depth', 'shell.forehead.side.width', 'shell.forehead.side.depth', 'shell.forehead.posterolateral.width', 'shell.forehead.posterolateral.depth', 'shell.templeTop.medial.depth', 'shell.templeTop.anterior.width', 'shell.templeTop.anterior.depth', 'shell.templeTop.side.width', 'shell.templeTop.side.depth', 'shell.templeTop.posterolateral.width', 'shell.templeTop.posterolateral.depth'),
    "p6_submandibular": ("jaw.submandibularLift",),
}
def _modules():
    result={}
    for name in _EXT_FIELDS:
        try: result[name]=importlib.import_module('.'+name,__package__)
        except ModuleNotFoundError as e:
            if e.name!=__package__+'.'+name:raise
    return result
REST = ".face53_rest_v1"
SIGN = "face53_rest_signature_v1"
_STATE = {}
_LAST = {}
def sm(t):
    t = np.clip(t,0.,1.)
    return t*t*t*(10+t*(-15+6*t))
def ramp(x,a,b): return sm((x-a)/(b-a))
def bell(x,c,r): return 1.-sm(abs(x-c)/r)
def _read(data, field):
    a=np.empty(len(data)*3,np.float32); data.foreach_get(field,a); return a.reshape(-1,3)
def _world(a,m): return a.astype(np.float64)@m[:3,:3].T + m[:3,3]
def _toposig(me):
    edges=np.empty(len(me.edges)*2,np.int32);me.edges.foreach_get('vertices',edges)
    loops=np.empty(len(me.loops),np.int32);me.loops.foreach_get('vertex_index',loops)
    starts=np.empty(len(me.polygons),np.int32);me.polygons.foreach_get('loop_start',starts)
    return hashlib.sha256(edges.tobytes()+loops.tobytes()+starts.tobytes()).hexdigest()
def _stable_toposig(me):
    # Compare exact indexed faces/corners and canonical edge set independent of
    # Blender FBX importer edge enumeration nondeterminism.
    ed=np.empty(len(me.edges)*2,np.int32);me.edges.foreach_get('vertices',ed)
    ed=np.sort(ed.reshape(-1,2),axis=1);ed=ed[np.lexsort((ed[:,1],ed[:,0]))]
    loops=np.empty(len(me.loops),np.int32);me.loops.foreach_get('vertex_index',loops)
    starts=np.empty(len(me.polygons),np.int32);me.polygons.foreach_get('loop_start',starts)
    return hashlib.sha256(ed.tobytes()+loops.tobytes()+starts.tobytes()).hexdigest()
def _role(o):
    if o.type!='MESH': return None
    n=o.name.lower().replace(' ','_')
    if n=='face': return 'face'
    if n in ('eye_l','eye_r','eyes','left_eye','right_eye','eye.l','eye.r'): return 'eye'
    if n in ('brows','brow','eyebrows','lashes','eyelashes','lash','eyelash','eyebrow'):return 'lash' if 'lash' in n else 'brow'
    if n in ('teeth','tongue','mouth','oral','mouthinterior'):return 'oral'
    return None

def _boundaries(mesh, world):
    # Topology equivalence ONLY for inspecting boundaries across FBX split normals/UV.
    # Never weld or rewrite mesh. Integral micron bins weld only coincident corners.
    keys=np.round(world*1e6).astype(np.int64)
    _,ix,inv=np.unique(keys,axis=0,return_inverse=True,return_index=True)
    p=world[ix]; counter=Counter()
    for poly in mesh.polygons:
        vs=inv[np.asarray(poly.vertices)]
        for a,b in zip(vs,np.roll(vs,-1)):
            if a!=b: counter[tuple(sorted((int(a),int(b))))]+=1
    g=defaultdict(set)
    for (a,b),n in counter.items():
        if n==1:g[a].add(b);g[b].add(a)
    groups=[]; rem=set(g)
    while rem:
        seed=next(iter(rem)); todo=[seed]; group=set()
        while todo:
            a=todo.pop()
            if a in group:continue
            group.add(a);todo.extend(g[a]-group)
        rem-=group
        if len(group)<3 or any(len(g[a])!=2 for a in group):continue
        ids=[seed]; prev=None; cur=seed
        while len(ids)<len(group):
            nxt=next((a for a in g[cur] if a!=prev and a!=seed),None)
            if nxt is None: break
            ids.append(nxt); prev,cur=cur,nxt
        if len(ids)==len(group):groups.append(p[ids])
    return groups
def _inter(x,pts,col):
    # Top/bottom path; project onto the frontal plane; keep one ordinate per U.
    xx=np.abs(pts[:,0]);order=np.argsort(xx);xx=xx[order]
    uniq,ind=np.unique(xx,return_index=True)
    return np.interp(x,uniq,pts[order,col][ind])
def _eye(points):
    pts=points.copy(); low=int(np.argmin(abs(pts[:,0])))
    pts=np.roll(pts,-low,axis=0); hi=int(np.argmax(abs(pts[:,0])))
    a=pts[:hi+1]; b=np.vstack((pts[0],pts[:hi-1:-1]))
    upper,lower=(a,b) if a[:,2].mean()>b[:,2].mean() else (b,a)
    lo,hiX=abs(pts[0,0]),abs(pts[hi,0]); E=hiX-lo
    xs=np.linspace(lo,hiX,101); aa=_inter(xs,upper,2)-_inter(xs,lower,2)
    return dict(points=points,upper=upper,lower=lower,x0=lo,E=E,A=float(aa.max()),
        zmid=float((_inter(lo+.5*E,upper,2)+_inter(lo+.5*E,lower,2))/2),
        ymid=float((_inter(lo+.5*E,upper,1)+_inter(lo+.5*E,lower,1))/2),
        slope=float((pts[hi,1]-pts[0,1])/E))
def _landmarks(mesh,q):
    zmin,zmax=q[:,2].min(),q[:,2].max(); H=zmax-zmin;W=np.ptp(q[:,0]);loops=_boundaries(mesh,q)
    if not (.1 < H < .35 and .08 < W < .25): raise ValueError("Invalid neutral face-shell scale / unrecognized head")
    eyes=[]
    for sg in [-1,1]:
        hits=[p for p in loops if len(p)>=12 and np.all(sg*p[:,0]>0)
             and .15*W<np.ptp(p[:,0])<.48*W and zmin+.24*H<p[:,2].mean()<zmin+.7*H]
        if len(hits)!=1:raise ValueError("Expected one closed eye-aperture boundary per side")
        eyes.append(_eye(hits[0]))
    neck=[p for p in loops if len(p)>=12 and np.ptp(p[:,0])>.2*W and p[:,2].mean()<zmin+.25*H]
    if len(neck)!=1:raise ValueError("Expected one intact neck ring")
    eZ=np.mean([e['zmid'] for e in eyes])
    chinmask=(abs(q[:,0])<.12*W)&(q[:,1]<eyes[1]['ymid']+.13*W)
    if not np.any(chinmask):raise ValueError("No anterior chin landmark")
    chin=float(np.min(q[chinmask,2])); lower=eZ-chin
    nosereg=(abs(q[:,0])<.085*W)&(q[:,2]>chin+.28*lower)&(q[:,2]<eZ-.14*lower)
    nose=q[nosereg][np.argmin(q[nosereg,1])]
    mouthloops=[p for p in loops if len(p)<=15 and .018*W < np.max(abs(p[:,0])) < .18*W and
                chin+.16*lower<p[:,2].mean()<chin+.57*lower and p[:,1].mean()<eyes[1]['ymid']+.08*W]
    mouthZ=float(np.mean([p[:,2].mean() for p in mouthloops])) if mouthloops else chin+.32*lower
    return dict(W=W,H=H,eyes=eyes,neck=neck[0],chin=chin,nose=nose,mouthZ=mouthZ,eZ=eZ,lower=lower)
def _eye_backing(mesh,q):
    # The imported eye has four geometrically detached islands. Only the broad
    # scleral support is permitted to deform. The painted iris + small optical
    # islands retain exact neutral coordinates and texels (no pupil stretching).
    _,iv=np.unique(np.round(q*1e6).astype(np.int64),axis=0,return_inverse=True)
    parent=np.arange(int(iv.max())+1)
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for edge in mesh.edges:
        a,b=iv[list(edge.vertices)];parent[root(a)]=root(b)
    labels=np.array([root(i) for i in iv])
    ids=[np.flatnonzero(labels==g) for g in np.unique(labels)]
    support=max(ids,key=lambda v:np.ptp(q[v,0])*np.ptp(q[v,2]))
    if np.ptp(q[support,0])<.035 or np.ptp(q[support,2])<.035:raise ValueError('Eye backing registration failed')
    mask=np.zeros(len(q));mask[support]=1;return mask
def _base_displacements(q, role, lm, backing=None):
    W,H,chin,eZ,L= (lm[k] for k in ('W','H','chin','eZ','lower'))
    x,y,z=q.T; ax=abs(x);sg=np.sign(x);u=ax/W; v=(z-chin)/L
    mouthZ=lm['mouthZ']; nose=lm['nose']; eY=np.mean([e['ymid'] for e in lm['eyes']])
    # Neck anchor measured against the real imported boundary including the nape.
    nd=np.min(np.linalg.norm(q[:,None,:]-lm['neck'][None,:,:],axis=2),axis=1)
    neck=ramp(nd,.018*W,.12*W)
    # A view-independent boundary lock, not a screen projection.
    nr=np.concatenate([e['points'] for e in lm['eyes']])
    ed=np.min(np.linalg.norm(q[:,None,:]-nr[None,:,:],axis=2),axis=1)
    eyeprotect=ramp(ed,.009*W,.10*W)
    mouthprotect=ramp(np.sqrt((ax/(.15*W))**2+((z-mouthZ)/(.16*L))**2),.9,1.55)
    side=ramp(ax,.075*W,.27*W)
    front=ramp(y,eY+.63*W,eY+.11*W) # temple/jaw fades around skull, not across both sides.
    cheek=neck*front*side*eyeprotect*mouthprotect
    zeros=lambda: np.zeros((len(x),3),dtype=np.float64)
    deltas={k:zeros() for k in PARAM_IDS}
    def field(id,axis,val):deltas[id][:,axis]=val
    if role=='face':
        # Width, volume and profile are intentionally different vector components.
        field('skull.breadth',0,sg*.030*W*ramp(z,eZ+.17*L,eZ+.73*L)*ramp(ax,.06*W,.37*W))
        field('cheek.zygWidth',0,sg*.0175*W*cheek*bell(v,.80,.38)*ramp(u,.17,.36))
        field('cheek.buccalWidth',0,sg*.0175*W*cheek*bell(z,mouthZ+.055*L,.39*L)*ramp(u,.12,.32))
        field('cheek.buccalDepth',1,-.025*W*cheek*bell(v,.51,.47)*bell(u,.27,.25)*ramp(y,eY+.15*W,eY-.035*W))
        # Independently sculpt anterior lower-cheek sweep and posterior jaw corners.
        field('cheek.lowerSweep',0,sg*.0125*W*cheek*bell(v,.30,.29)*bell(u,.25,.19)*ramp(y,eY+.30*W,eY+.04*W))
        field('jaw.angleWidth',0,sg*.020*W*neck*side*bell(v,.34,.45)*bell((y-eY)/W,.17,.35)*ramp(u,.15,.33))
        field('jaw.chinLength',2,-.03*H*neck*ramp(z,mouthZ-.05*L,chin+.025*L)*bell(u,0,.26)*ramp(y,eY+.26*W,eY+.055*W))
        field('jaw.chinRadius',0,sg*.009*W*neck*bell(v,.10,.20)*bell(u,.125,.125)*ramp(y,eY+.27*W,eY+.06*W)*mouthprotect)
        # Compact nose-tip, blend bridge/ala; nasal graphic follows same rest field.
        field('nose.tipDepth',1,-.025*W*bell(ax,0,.125*W)*bell(z,nose[2],.24*L)*ramp(y,nose[1]+.16*W,nose[1]+.018*W))
    if role in ('face','oral'):
        # C2 rise from chin to nasal base, then falls to brow line. Mouth & its cavity
        # inherit the continuous map. Motion on the throat/neck ring is disallowed.
        nz=float(nose[2])-.08*L
        seg=np.clip((z-chin)/(nz-chin),0.,1.)
        # Linear interior keeps relative landmarks (mouth fraction) stable; ease only the join boundaries.
        seg=seg*sm(seg/.15)+(1-seg)*sm((seg-.85)/.15)
        # Support runs to the actual lower eyelid at each X, not a fixed horizontal
        # cutoff below both eye corners. This avoids squeezing a horizontal strip of cheek.
        boundaryZ=np.where(x<0,_inter(ax,lm['eyes'][0]['lower'],2),_inter(ax,lm['eyes'][1]['lower'],2))-.007*L
        w=np.where(z<nz,seg,ramp(z,boundaryZ,nz))
        field('face.midLowerSplit',2,-.035*H*w*neck*ramp(y,eY+.25*W,eY+.025*W)*ramp(ax,.47*W,.29*W))
    if role not in ('face','eye','lash','brow'):return deltas
    for i,e in enumerate(lm['eyes']):
        sign=(-1,1)[i]; E,A,x0=e['E'],e['A'],e['x0']; t=(ax-x0)/E
        upper,lower=e['upper'],e['lower']; top=_inter(ax,upper,2);bot=_inter(ax,lower,2)
        zc=(top+bot)*.5; yc=(_inter(ax,upper,1)+_inter(ax,lower,1))*.5
        # Smooth support extends past corners into the periorbital socket; cut away temple and back of head.
        ht=(top-bot)*.5;normal_y=yc # curved rim rather than a flat projection
        vol=ramp(t,-.55,-.08)*ramp(t,1.55,1.08)*ramp(abs(z-zc),1.75*A,.58*A)*ramp(abs(y-normal_y),.73*E,.24*E)*(sign*x>=0)
        # Rigid UV sheet should not be squeezed by aperture or dragged with its own painted pupil.
        # Its normal overscan must be verified on the template. Eyelid/lining/lashes share full field.
        if role=='eye': vol=vol*backing
        # t outside [0,1] supports corners, not extra half-displacements. Ratio
        # stays smooth in the support; broaden lateral anchor to avoid pinching cheek.
        dx=.2*E*np.clip(t-.5,-.65,.65)*vol
        deltas['orbit.width'][:,0]+=sign*dx;deltas['orbit.width'][:,1]+=dx*e['slope']
        ar=np.maximum(ht,A*.14)
        lidSide=np.clip((z-zc)/ar,-1,1)
        b=np.sin(np.pi*np.clip(t,0,1))**2
        for key,coef,mask in [('orbit.aperture',.18,b),('lid.innerOpen',.18,bell(t,.22,.21)),('lid.outerOpen',.20,bell(t,.80,.19))]:
            # Up/down share the same continuous eyelid function: corners cannot separate.
            dz=(coef*.5*A)*mask*vol*lidSide
            deltas[key][:,2]+=dz
        upper_alpha=ramp((z-zc)/ar,-.45,.85); peak=b*.15*E*upper_alpha*vol
        deltas['lid.upperPeakU'][:,0]+=sign*peak;deltas['lid.upperPeakU'][:,1]+=peak*e['slope']
        # Rigid rotation in the local tangent plane for socket plus its margin, fade beyond.
        slope=e['slope']; tang=np.array([sign,slope,0.0])/math.sqrt(1+slope*slope)
        center=np.array([sign*(x0+.5*E),e['ymid'],e['zmid']])
        h=(q-center)@tang; dz0=z-e['zmid']
        # Store angular tangent term separately so apply can evaluate sin/cos exactly per dial.
        ky='orbit.tilt'; dk=deltas[ky]; dk+= (-dz0*vol)[:,None]*tang
        dk[:,2]+=h*vol
        if '_tilt_radial' not in deltas:deltas['_tilt_radial']=zeros()
        dr=deltas['_tilt_radial'];dr+=(h*vol)[:,None]*tang;dr[:,2]+=dz0*vol
    return deltas
def _displacements(q, role, lm, backing=None):
    ds=_base_displacements(q,role,lm,backing)
    for mod in _modules().values():mod.extend(q,role,lm,ds,backing)
    return ds
_CACHE=None
def _objects(context):
    return sorted([(o,_role(o)) for o in context.scene.objects if _role(o)],key=lambda kv:kv[0].name)
def _read_bind(context):
    global _CACHE
    objs=_objects(context); faces=[o for o,r in objs if r=='face']
    if len(faces)!=1:raise ValueError("Open the registered face-shell template; one mesh named Face is required")
    identity=[]; records=[]
    for o,role in objs:
        if o.mode!='OBJECT' or o.data.shape_keys:raise ValueError(f"{o.name}: canonical object mode, no existing shape keys required")
        me=o.data;m=np.asarray(o.matrix_world,dtype=float)
        if not np.isfinite(m).all() or abs(np.linalg.det(m[:3,:3]))<1e-12:raise ValueError("Unusable mesh transform")
        attr=me.attributes.get(REST); stored=me.get(SIGN)
        if (attr is None)!=(stored is None): raise ValueError(f"{o.name}: rest data missing; never rebind a deformed edit")
        ts=_toposig(me)
        if attr is None:
            if context.scene.get('face53_rest_initialized_v1'):
                raise ValueError(f'{o.name}: missing registered rest. Reopen an intact template; refusing to capture edited positions.')
            buf=_read(me.vertices,'co')
            attr=me.attributes.new(REST,'FLOAT_VECTOR','POINT')
            attr.data.foreach_set('vector',buf.ravel())
            stored=ts+':'+hashlib.sha256(buf.tobytes()).hexdigest()
            me[SIGN]=stored
        if attr.data_type!='FLOAT_VECTOR' or attr.domain!='POINT' or len(attr.data)!=len(me.vertices):raise ValueError("Corrupt rest geometry")
        a=_read(attr.data,'vector'); sig=ts+':'+hashlib.sha256(a.tobytes()).hexdigest()
        if sig!=stored:raise ValueError(f"{o.name}: topology/rest mismatch (expected canonical indexed topology)")
        identity.append((o.as_pointer(),me.as_pointer(),sig,tuple(m.flat)));records.append((o,role,a,m))
    context.scene['face53_rest_initialized_v1']=True
    from . import native_optional as optional
    opts=optional._rest_all(context,[(o,role,a,m,{}) for o,role,a,m in records])
    opt_identity=tuple((o.name,o.as_pointer(),o.data.as_pointer(),o.data.get(optional.SIGN),tuple(np.asarray(o.matrix_world,float).flat),bool(o.hide_render)) for o in context.scene.objects if o.name in opts)
    ear=context.scene.objects.get('PointedEars')
    if ear is None or ear.type!='MESH':raise ValueError('Missing actual PointedEars; face attachment lock unavailable')
    eco=_read(ear.data.vertices,'co');emat=np.asarray(ear.matrix_world,float)
    ear_identity=(ear.as_pointer(),ear.data.as_pointer(),_stable_toposig(ear.data),hashlib.sha256(eco.tobytes()).hexdigest(),tuple(emat.flat))
    key=(tuple(identity),opt_identity,ear_identity)
    if _CACHE is not None and _CACHE[0]==key:return _CACHE[1]
    of,_,af,mf=next(r for r in records if r[1]=='face')
    lm=_landmarks(of.data,_world(af,mf)); solved=[]
    lm['_disabled_parameters']={}
    lm['_p3_context_scene']=context.scene
    for mod in _modules().values():
        if hasattr(mod,'register'):mod.register(lm,records)
    from . import upper_crease
    upper_crease.register(lm,records)
    # Lower-chin cage receives calibrated geometric endpoint data. Refuse a
    # non-corresponding native face rather than silently using E-based weights.
    try:
        from .jaw_radius import bind_world
        from .jaw_radius_native import RAW_SIGNATURE, bind_native
        signature=_stable_toposig(of.data)
        if signature==RAW_SIGNATURE:jp,jn,jmeta=bind_native(_world(af,mf),signature,lm)
        else:jp,jn,jmeta=bind_world(_world(af,mf),signature)
        lm['_chin_radius_meta']=jmeta
    except (ValueError, FileNotFoundError) as e:
        jp=jn=None;lm['_disabled_parameters']['jaw.chinRadius']=str(e)
    except ModuleNotFoundError as e:
        if e.name!=__package__+'.jaw_radius':raise
        jp=jn=None;lm['_disabled_parameters']['jaw.chinRadius']='v0.2 下颏圆钝模块尚未合入'

    for o,role,a,m in records:
        q=_world(a,m);ds=_displacements(q,role,lm,_eye_backing(o.data,q) if role=='eye' else None)
        if role=='face' and jp is not None:
            ds['jaw.chinRadius']=jp;ds['_chinRadiusNegative']=jn
        if jp is None:ds['jaw.chinRadius']=np.zeros_like(q)
        from .p3_shell_sections import protect_fields
        protect_fields(q,role,lm,ds)
        inv=np.linalg.inv(m[:3,:3]).T
        local={k:d@inv for k,d in ds.items() if k!=_P7_AXIS}
        o.data.calc_loop_triangles()
        ti=np.array([tr.vertices[:] for tr in o.data.loop_triangles],dtype=np.int32)
        N=np.cross(q[ti[:,1]]-q[ti[:,0]],q[ti[:,2]]-q[ti[:,0]])
        # Ignore only vanishing original FBX triangles (<5e-12 m²); not newly collapsed ones.
        size=np.linalg.norm(N,axis=1);ok=size>1e-11
        local['_strain']=(ti[ok],N[ok],size[ok]);solved.append((o,role,a,m,local))
    # First calculate conservative per-part gate map. Only remove a source
    # part's specific gate if its actual persistent-rest binding succeeds.
    optional.bind_optional(context,lm,solved)
    parts=lm.get('_optional_attachment_gates',{});bound={}
    if 'DarkCircle' in parts:
        bound['DarkCircle']=bool(optional.bind_follow(context,lm,solved) and lm.get('_native_optional_follow'))
    if 'Fangs' in parts:
        bound['Fangs']=bool(optional.bind_fangs(context,lm,solved) and lm.get('_native_fangs_follow'))
    for part,det in parts.items():
        if bound.get(part):continue
        for k in det['blocked']:
            why=part+' 已启用但真实随动关系未登记；保持该部件原样并阻止有风险的扩展参数。'
            prev=lm['_disabled_parameters'].get(k)
            lm['_disabled_parameters'][k]=(prev+'；'+why if prev else why)
    lm['_optional_follow_bound']=bound
    # P7 is deliberately NOT part of legacy field generation/reach/optional
    # registration. It has its own source metadata after the exact old114
    # binding, and is applied only after the original selected OFF/ON result.
    try:
        from . import p7_mentolabial_projection
    except (ImportError,ModuleNotFoundError):
        lm['_disabled_parameters'][_P7_AXIS]='独立唇颏沟源模块尚未登记。'
    else:
        p7_mentolabial_projection.register(lm,records)
        if any(not bound.get(name,False) for name in parts):
            lm['_disabled_parameters'][_P7_AXIS]='可选面部件已启用，但真实原生接触/随动未登记；拒绝独立唇颏沟位移。'
    context.scene['face53_disabled_params_v2']=json.dumps(lm['_disabled_parameters'],ensure_ascii=False)
    bundle=(lm,solved);_CACHE=(key,bundle);return bundle
def bind(context):
    lm,items=_read_bind(context)
    return {'registered':{o.name:len(a) for o,r,a,m,d in items},'eye_rim_vertices':[len(e['points']) for e in lm['eyes']], 'neck_seam_vertices':len(lm['neck']), 'head_width_mm':round(float(lm['W']*1000),4),'disabled_parameters':lm.get('_disabled_parameters',{}),'chin_radius_calibration':lm.get('_chin_radius_meta'),'optional_parts_follow_bound':lm.get('_optional_follow_bound',{})}
def _validate_combined_trial(lm,items,proposals,values):
    # Fresh proposal arrays only; no blender coordinates/state are written.
    # Use the same validation chain as final commit, including post-smoothing
    # source brow/crease reconciliation and optional accessories.
    for mod in _modules().values():
        if hasattr(mod,'reconcile'):mod.reconcile(lm,proposals,values)
    from . import upper_crease, native_optional as optional, guard
    crease=upper_crease.reconcile(lm,proposals,values)
    outputs=[]
    for (o,role,a,m,ds),(po,pr,out,pm) in zip(items,proposals):
        if o!=po or role!=pr or out.shape!=a.shape:raise ValueError('Invalid combined reconciliation')
        out=np.ascontiguousarray(out,dtype=np.float32)
        if not np.isfinite(out).all():raise ValueError(o.name+': nonfinite combined proposal')
        t,nref,sz=ds['_strain'];q1=_world(out,m)
        n=np.cross(q1[t[:,1]]-q1[t[:,0]],q1[t[:,2]]-q1[t[:,0]])
        if np.any(np.linalg.norm(n,axis=1)<.05*sz) or np.any(np.einsum('ij,ij->i',n,nref)<=0):
            raise ValueError(o.name+': combined proposal fold or compression')
        outputs.append((o,out))
    aperture=guard.check(lm,items,outputs);dense=guard.check_dense(lm,items,outputs)
    od,rd=optional.propose_follow(lm,proposals,values);of,rf=optional.propose_fangs(lm,proposals,values)
    return dict(aperture_guard=aperture,dense_aperture_guard=dense,upper_crease=crease,optional_attachment_report={**rd,**rf})

_BRUSH_DEFAULT=object()
def apply_parameters(context, values, nose_height_method=common.DEFAULT_NOSE_METHOD, smooth_mode='OFF',semantic_brush_doc=_BRUSH_DEFAULT):
    method=common.checked_nose_method(nose_height_method);smooth_mode=common.checked_smooth_mode(smooth_mode)
    if not isinstance(values,dict): raise ValueError("Expected normalized control dictionary")
    bad=set(values)-set(PARAM_IDS)
    if bad: raise ValueError("Unknown face parameters: "+','.join(sorted(bad)))
    for k,v in values.items():
        if isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,float,np.number)) or not np.isfinite(v) or abs(v)>1:raise ValueError(k+": value must be finite in [-1,+1]")
    absent={k for name,ids in _EXT_FIELDS.items() if name not in _modules() for k in ids}
    if any(values.get(k) for k in absent):raise ValueError('Unimplemented dev controls requested: '+','.join(k for k in absent if values.get(k)))
    lm,items=_read_bind(context); outputs=[];proposals=[];report={}
    from . import semantic_brush
    brush_doc=semantic_brush.current(context) if semantic_brush_doc is _BRUSH_DEFAULT else semantic_brush_doc
    brush_report=brush_registry=None
    if brush_doc is not None:
        if smooth_mode!='OFF':raise ValueError('Semantic brush prototype is isolated from combined smoothing mode; no hidden mode switch.')
        items,brush_report,brush_registry=semantic_brush.masked_items(items,lm,brush_doc)
    for k,why in lm.get('_disabled_parameters',{}).items():
        if values.get(k):raise ValueError(why)

    # Compute the exact original114 operator first. The independent local
    # groove field is a post-stage, never added to the prior global p5 union.
    base_values={k:v for k,v in values.items() if k!=_P7_AXIS}
    p7_value=float(values.get(_P7_AXIS,0.))
    for o,role,a,m,ds in items:
        d=np.zeros_like(a,dtype=np.float64)
        for k,v in base_values.items():
            if not v:continue
            # One selector for the *same* slider. Never apply the A displacement
            # when B is selected; B works from the other freshly proposed fields.
            if k=='nose.vertical' and method=='B_RELIEF_RESAMPLE':continue
            if k=='orbit.tilt':
                angle=math.radians(10)*v
                d+=math.sin(angle)*ds[k]
                if '_tilt_radial' in ds:d+=(math.cos(angle)-1)*ds['_tilt_radial']
            elif k=='jaw.chinRadius' and v<0 and '_chinRadiusNegative' in ds:
                d+=abs(v)*ds['_chinRadiusNegative']
            elif k=='jaw.submandibularLift' and v<0:
                d+=.60*v*ds[k]  # explicit measured signed range at low neck-side free space
            elif k=='orbit.outerCanthusDepth' and v>0:
                d+=.85*v*ds[k]
            elif k=='rim.lower.75.depth' and v<0:
                d+=.75*v*ds[k]
            elif k=='lid.upperHeight' and v>0:
                # Positive opening range explicitly limited to avoid native
                # upper-orbit foldback on differently parameterized heads.
                d+=.70*v*ds[k]
            elif k=='nose.vertical' and v<0:
                # Explicitly calibrated asymmetric end range: downward movement
                # has less real free space above the closed mouth. Monotone smooth
                # endpoint response, never a hidden per-combination attenuation.
                d+=.59*math.tanh(v/.59)*ds[k]
            elif k=='nose.tipLift' and '_tipLift_radial' in ds:
                angle=math.radians(10)*v
                d+=math.sin(angle)*ds[k]+(math.cos(angle)-1)*ds['_tipLift_radial']
            else:d+=v*ds[k]
        out=np.ascontiguousarray((a+d).astype(np.float32))
        proposals.append((o,role,out,m))
    nose_report={"method":method,"value":float(values.get("nose.vertical",0)),"isolated_alternative":True}
    if method=="A_Z_WARP":
        face_row=next(row for row in items if row[1]=='face')
        features=lm.get('p0_features',{})
        if 'nose_tip_idx' in features:
            _,_,_,m,ds=face_row
            v=float(values.get("nose.vertical",0));effective=.59*math.tanh(v/.59) if v<0 else v
            displacement=(effective*ds['nose.vertical'][int(features['nose_tip_idx'])]@m[:3,:3].T)*1000
            nose_report.update(registered_tip_field_mm=displacement.tolist(),note="A isolated field at registered tip; other parameters may independently change actual nose crest")
    b_chart_indices=();actual_b_moved=();trial_validator=_validate_combined_trial
    if method=="B_RELIEF_RESAMPLE":
        from .nose_relief_b import evaluate_b
        b_value=float(values.get("nose.vertical",0))
        if p7_value and b_value:
            b_local_face=next(i for i,row in enumerate(items) if row[1]=="face")
            b_local_before=proposals[b_local_face][2].copy()
        # Preserve and revalidate the full actually registered B chart if the
        # independently selected combined correction is also enabled.
        if smooth_mode=='COMBINED_SMOOTH' and b_value:
            from .nose_relief_b import _mark_island
            face_i=next(i for i,row in enumerate(items) if row[1]=='face')
            ob,role,ar,mat,ds=items[face_i];preB=proposals[face_i][2].copy()
            rest=_world(ar,mat)*1000.;me=ob.data;me.calc_loop_triangles()
            t=np.asarray([tr.vertices[:] for tr in me.loop_triangles],int)
            mt=np.array([me.polygons[tr.polygon_index].material_index for tr in me.loop_triangles])
            g,mark,skin=_mark_island(me,t,mt,rest,lm)
            f=lm['p0_features'];c0=rest[int(f['nose_tip_idx'])];W=float(lm['W'])*1000.;L=float(lm['lower'])*1000.
            xy=rest[skin].mean(axis=1);z0=float(lm['mouthZ'])*1000.;ez=float(lm['eZ'])*1000.
            skin=skin[(abs(xy[:,0]-c0[0])<.25*W)&(xy[:,2]>z0-.05*L)&(xy[:,2]<ez+.25*L)]
            b_chart_indices=np.unique(np.r_[g,skin.ravel()])
        observed=evaluate_b(lm,items,proposals,b_value)
        if p7_value and b_value:
            actual_b_moved=np.flatnonzero(np.any(b_local_before!=proposals[b_local_face][2],axis=1))
        if len(b_chart_indices):
            postB=proposals[face_i][2].copy()
            b_chart_indices=np.union1d(b_chart_indices,np.flatnonzero(np.any(preB!=postB,axis=1)))
            def trial_validator(lm0,items0,pr,vals):
                # Rerun exact B relief and local overlap checks on the actual
                # combined-corrected upstream proposal. The chart is pinned,
                # hence B must produce identical coordinates in both routes.
                q=pr[face_i][2]
                upstream=preB.copy();moved=np.any(q!=postB,axis=1)
                if np.any(moved[b_chart_indices]):raise ValueError('Combined smoothing altered the protected B chart')
                upstream[moved]=q[moved]
                pr0=[(o,r,c.copy(),mt) for o,r,c,mt in pr]
                pr0[face_i]=(ob,role,upstream,mat)
                evaluate_b(lm0,items0,pr0,b_value)
                if not np.array_equal(pr0[face_i][2],q):raise ValueError('Combined deformation changes the actual B relief resampling')
                return _validate_combined_trial(lm0,items0,pr,vals)
        if isinstance(observed,dict):nose_report.update(observed)
        nose_report["method"]=method
    combined_bending_report=dict(selected_mode=smooth_mode,applied=False,status='off_exact')
    if smooth_mode=='COMBINED_SMOOTH':
        from . import p5_combined
        combined_bending_report=p5_combined.apply(lm,items,proposals,base_values,trial_validator,b_chart_indices)
        combined_bending_report['selected_mode']=smooth_mode
        combined_bending_report['retained_unregularized_proposal']=not combined_bending_report['applied']
        if not combined_bending_report['applied']:
            combined_bending_report['statement']='No smoothing correction was applied; retained the unregularized proposal, which must still pass all existing validations.'
    # Reconcile against all actual proposed geometry, including B if selected.
    for mod in _modules().values():
        if hasattr(mod,'reconcile'):mod.reconcile(lm,proposals,base_values)
    from . import upper_crease
    crease_report=upper_crease.reconcile(lm,proposals,base_values)
    p7_report=dict(status="neutral_exact_original114",value=0.)
    if p7_value:
        from .p7_stage import evaluate as evaluate_local_groove
        all_B=np.union1d(np.asarray(b_chart_indices,dtype=int),np.asarray(actual_b_moved,dtype=int))
        proposals,_,p7_report=evaluate_local_groove(lm,items,proposals,base_values,method,p7_value,extra_b_indices=all_B)
        p7_report["value"]=p7_value
        crease_report=p7_report["guard"]["upper_crease"]
        combined_bending_report["local_post_stage"]="独立唇颏沟源C2场在原114直接/联合算子后局部追加；不再次全局校正。所有最终几何守护仍生效。" 
    for (o,role,a,m,ds), (po,pr,out,pm) in zip(items,proposals):
        if o!=po or role!=pr or out.shape!=a.shape:raise ValueError('Invalid reconciliation')
        out=np.ascontiguousarray(out,dtype=np.float32)
        if not np.isfinite(out).all():raise ValueError(o.name+": nonfinite result")
        # Check each proposed edit before modifying ANY object. This protects untested
        # combinations; never silently weaken a user's chosen slider vector.
        t,nref,sz=ds['_strain'];q1=_world(out,m)
        n=np.cross(q1[t[:,1]]-q1[t[:,0]],q1[t[:,2]]-q1[t[:,0]])
        sz1=np.linalg.norm(n,axis=1)
        if np.any(sz1<.05*sz) or np.any(np.einsum('ij,ij->i',n,nref)<=0):
            raise ValueError(f'{o.name}: 参数组合造成局部折返或过度压缩；请减小叠加幅度。未写入。')
        mm=np.linalg.norm((out.astype(float)-a)@m[:3,:3].T,axis=1)*1000
        report[o.name]={'vertices':len(a),'moved':int(np.sum(mm>1e-5)), 'max_displacement_mm':round(float(mm.max()),5)}
        outputs.append((o,out))
    from . import guard
    aperture_guard=guard.check(lm,items,outputs)
    dense_aperture_guard=guard.check_dense(lm,items,outputs)
    # Optional rows are not iris apertures. Keep them outside legacy eye guard,
    # yet validate actual attachment triangle geometry before ANY commit.
    from . import native_optional as optional
    od,rd=optional.propose_follow(lm,proposals,values)
    of,rf=optional.propose_fangs(lm,proposals,values)
    optional_report={**rd,**rf}
    from . import skin_regularity
    if brush_report is not None:brush_report['physical_gate']=semantic_brush.validate_geometry(lm,items,outputs,brush_doc,brush_registry)
    regularity=skin_regularity.measure(lm,items,outputs)
    outputs.extend(od+of)
    for o,out in outputs:
        o.data.vertices.foreach_set('co',out.ravel()); o.data.update()
    global _LAST
    _LAST=report
    return {**({'semantic_brush_report':brush_report} if brush_report is not None else {}),'objects':report,'aperture_guard':aperture_guard,'dense_aperture_guard':dense_aperture_guard,'nose_height_method':method,'nose_method_report':nose_report,'optional_attachment_report':optional_report,'skin_regularity':regularity,'upper_crease':crease_report,'combined_bending_report':combined_bending_report,'mentolabial_projection_report':p7_report,'mode':'absolute from persisted indexed rest','controls':{k:float(v) for k,v in values.items() if v}}
def get_stats(context):
    return dict(binding=bind(context),last_application=dict(_LAST))
