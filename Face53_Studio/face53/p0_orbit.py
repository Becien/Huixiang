"""Additional neutral anime-eye identity fields; preserved template indices, metres.

All functions derive geometry solely from the registered neutral Human53 source.
Registration records source iris-material regions and a frozen skin-facing ray
surface for preserving detached brow clearance. This is not a facial rig.
"""
import numpy as np,math
KEYS=('orbit.spacing','orbit.height','orbit.depth','lid.openBias','lid.upperFlat',
      'eyePart.irisScale','brow.clearance','brow.tilt')
def register(lm,records):
    from .morph import _world
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    f,_,a,m=next(r for r in records if r[1]=='face')
    coords=_world(a,m)
    # Native front surface; no topology modification. Use actual skin excluding eye
    # parts: source Face contains only geometry relevant to this ray attachment.
    lm['_p0_face_surface']=BVHTree.FromPolygons([Vector(p) for p in coords],
             [p.vertices[:] for p in f.data.polygons],all_triangles=False)
    iris={}; brow={}
    for o,role,a,m in records:
        if role not in ('eye','brow'):continue
        q=_world(a,m)
        for i,sg in enumerate((-1,1)):
            ids=np.flatnonzero(sg*q[:,0]>0)
            if not ids.size:continue
            if role=='eye':
                by_material=sorted({j for p in o.data.polygons if 'iris' in o.material_slots[p.material_index].name.lower() for j in p.vertices})
                if not by_material: raise ValueError("Expected original paint-bearing iris and optical islands.")
                p=q[by_material]; p=p[p[:,0]*sg>0]
                if not len(p):continue
                center=(p.min(0)+p.max(0))/2
                dxz=p[:,[0,2]]-center[[0,2]]
                y=p[:,1]-p[:,1].mean()
                slope=np.linalg.lstsq(dxz-dxz.mean(0),y,rcond=None)[0]
                iris[i]={'center':center,'slope_xz':slope.tolist(),'bounds_xz':np.ptp(p[:,[0,2]],axis=0)}
            else:
                pts=q[ids]; c=(pts.min(0)+pts.max(0))/2
                # A weighted eyebrow axis based on actual independent left/right pieces.
                brow[i]={'center':c,'span':np.ptp(pts[:,0]),'neutral':pts}
    if len(iris)!=2 or len(brow)!=2:raise ValueError("Expected paired iris and eyebrow registrations.")
    lm['_p0_iris']=iris;lm['_p0_brow']=brow
    ob,_,a,m=next(r for r in records if r[1]=='brow');q=_world(a,m)
    gap=np.array([_face_y(lm,p[0],p[2])-p[1] for p in q],dtype=np.float64)
    if not np.all(np.isfinite(gap)) or np.min(gap)<0.:raise ValueError("Original eyebrows are not a valid registered surface attachment.")
    lm['_p0_brow_gap']=gap;lm['_p0_brow_rest']=q
    lm['_p0_face_rest']=coords

def _face_y(lm,x,z):
    from mathutils import Vector
    tree=lm['_p0_face_surface']
    p,n,index,d=tree.ray_cast(Vector((float(x),-.5,float(z))),Vector((0,1,0)),1.)
    return None if p is None else p.y

def _brow_slope(lm,q,axis):
    # Local derivative is calculated over the source surface on both sides of
    # the same coordinates, not on separate nearest vertices.
    xyz=0 if axis==0 else 2;step=.00125; v=q.copy();out=[]
    for p in q:
        a=p.copy();b=p.copy();a[xyz]-=step;b[xyz]+=step
        ya,yb=_face_y(lm,a[0],a[2]),_face_y(lm,b[0],b[2])
        if ya is not None and yb is not None:out.append(float(np.clip((yb-ya)/(2*step),-2.3,2.3)))
        elif ya is not None:
            yc=_face_y(lm,p[0],p[2]);out.append(float(np.clip((yc-ya)/step,-2.3,2.3)) if yc is not None else 0.)
        elif yb is not None:
            yc=_face_y(lm,p[0],p[2]);out.append(float(np.clip((yb-yc)/step,-2.3,2.3)) if yc is not None else 0.)
        else:out.append(0.)
    return np.asarray(out)

def extend(q,role,lm,deltas,backing=None):
    from .morph import ramp,bell,_inter
    for name in KEYS:deltas.setdefault(name,np.zeros_like(q,dtype=np.float64))
    if role not in ('face','eye','lash','brow'):return deltas
    W,H=lm['W'],lm['H']; x,y,z=q.T;ax=abs(x)
    for i,sg in enumerate((-1,1)):
        e=lm['eyes'][i];E,A,x0=e['E'],e['A'],e['x0'];t=(ax-x0)/E
        sel=(sg*x>=0)
        # Transport zone includes brows, lash ends, the broad underlying white
        # support and periocular face shell. Attachments move with the same
        # field, while the complete rigid iris assembly gets exact translation.
        cx=x0+.5*E
        short=(ramp(ax,0.,x0-.23*E)*ramp(ax,.515*W,x0+1.24*E)*
               ramp(z,e['zmid']-3.1*A,e['zmid']-1.55*A)*ramp(z,e['zmid']+3.2*A,e['zmid']+1.43*A)*
               ramp(y,e['ymid']+1.8*E,e['ymid']+.45*E)*sel)
        if role=='eye':short=sel.astype(float)
        for k,axis,amount in (('orbit.spacing',0,sg*.025*W),('orbit.height',2,.030*H),('orbit.depth',1,.018*W)):
            deltas[k][:,axis]+=amount*short
        # Midline bias moves both eyelids at a given U together in Z, preserving
        # their aperture difference wherever the actual eyelid lies in plateau.
        top=_inter(ax,e['upper'],2); bot=_inter(ax,e['lower'],2);zc=(top+bot)/2
        yc=(_inter(ax,e['upper'],1)+_inter(ax,e['lower'],1))/2
        vol=(ramp(t,-.55,-.08)*ramp(t,1.55,1.08)*ramp(abs(z-zc),1.75*A,.60*A)*
             ramp(abs(y-yc),.73*E,.24*E)*sel)
        if role=='eye':vol=vol*backing
        if role in ('face','lash','eye'):
            tc=np.clip(t,0,1);h=.18*A*np.sin(np.pi*tc)**2
            deltas['lid.openBias'][:,2]+=h*vol
            # Flatten the central upper rim by sampling its own smoothed
            # profile nearer the true peak. The canthi and lower lid stay put.
            ar=np.maximum((top-bot)*.5,A*.14)
            alpha=ramp((z-zc)/ar,-.18,.9);tip=np.argmax(e['upper'][:,2]);pk=np.clip((abs(e['upper'][tip,0])-x0)/E,.30,.70)
            ds=np.where(tc<pk,.12*np.sin(np.pi*tc/pk),-.12*np.sin(np.pi*(tc-pk)/(1-pk)))
            # Compute symmetric finite difference rather than blindly scaling
            # z coordinates. Positive shoulders rise, negative shoulders drop.
            hup=(_inter(x0+np.clip(tc+ds,0,1)*E,e['upper'],2)-_inter(x0+np.clip(tc-ds,0,1)*E,e['upper'],2))*.5
            deltas['lid.upperFlat'][:,2]+=hup*alpha*vol
        if role=='eye':
            mask=(1-backing)*sel
            ic=lm['_p0_iris'][i];off=q[:,[0,2]]-ic['center'][[0,2]]
            # Painted disk and all optical islands share one center; texture
            # coordinates, support and per-layer ordering are unchanged.
            scale=.20*mask;d=off*scale[:,None]
            deltas['eyePart.irisScale'][:,0]+=d[:,0];deltas['eyePart.irisScale'][:,2]+=d[:,1]
            deltas['eyePart.irisScale'][:,1]+=d@np.asarray(ic['slope_xz'])
        if role=='brow':
            ii=np.flatnonzero(sel);p=q[ii];center=lm['_p0_brow'][i]['center']
            # Move eyebrow endpoints in its local frontal-plane axes; let each
            # vertex additionally follow the frozen adjacent skin tangent.
            sy=_brow_slope(lm,p,2);sx=_brow_slope(lm,p,0)
            dz=np.full(len(ii),.25*A)
            d=deltas['brow.clearance'];d[ii,2]+=dz;d[ii,1]+=dz*sy
            angle=math.radians(12)
            # Symmetric signed infinitesimal rotation; normalized first-order
            # effect (tan) gives exactly the requested slope for a level brow.
            dx=-sg*(p[:,2]-center[2])*math.tan(angle)
            dz=sg*(p[:,0]-center[0])*math.tan(angle)
            d=deltas['brow.tilt'];d[ii,0]+=dx;d[ii,2]+=dz;d[ii,1]+=dx*sx+dz*sy
    return deltas


def reconcile(lm,proposals,values):
    """Transport detached brows on the proposed skin, before any mesh is committed.

    Intersect front-facing brow's actual target X/Z with the deformed head,
    preserve its original per-vertex signed Y clearance. A tangent-only basis
    is insufficient at +/-5mm over the curved supraorbital face. Never snap
    random eyes/lashes to the face or engage at the exact neutral reset.
    """
    from .morph import _world
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    if not any(values.values()):return
    f,_,fc,fm=next(r for r in proposals if r[1]=='face')
    ib,rec=next((i,r) for i,r in enumerate(proposals) if r[1]=='brow')
    ob,role,c,m=rec
    fworld=_world(fc,fm);bworld=_world(c,m)
    # A static eye-only iris scale or body-only operation must not alter the
    # eyebrow coordinate bytes due to raycast floating point precision.
    if np.array_equal(fworld,lm['_p0_face_rest']) and np.array_equal(bworld,lm['_p0_brow_rest']):return
    bvh=BVHTree.FromPolygons([Vector(v) for v in fworld],[p.vertices[:] for p in f.data.polygons],all_triangles=False)
    local_delta=np.zeros_like(bworld)
    for i,v in enumerate(bworld):
        hit,n,ind,d=bvh.ray_cast(Vector((float(v[0]),-.5,float(v[2]))),Vector((0,1,0)),1.)
        if hit is None:raise ValueError("眉毛附着面不可达；所选组合使眉越出头壳，未写入。")
        # If ray would land on temples farther behind the eyebrow than a
        # healthy surface attachment, reject rather than jump across skull.
        goal=hit.y-lm['_p0_brow_gap'][i]
        dy=goal-v[1]
        if abs(dy)>.013:raise ValueError("眉毛附着深度变化异常；请调低极端组合，未写入。")
        if abs(dy)>4.e-7:local_delta[i,1]=dy
    if np.any(local_delta):
        delta=local_delta@np.linalg.inv(m[:3,:3].T)
        proposals[ib]=(ob,role,np.ascontiguousarray((c+delta).astype(np.float32)),m)
