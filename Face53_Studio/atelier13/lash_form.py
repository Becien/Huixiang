"""Independent lash contours fitted to the 3D socket in mm.

A pair is built in temple-local coordinates. A smooth inner stroke is fitted
to the real opening. The 3D crest, wing, inner taper and the separate spikes
have persistent, editable vertex order. The same packets feed WebGL and Blender.
"""
import numpy as np

TOP=np.array([0,*range(25,15,-1)])
LOW=np.arange(15)
H_POINTS=np.array([.10,.25,.45,.65,.80])
L_POINTS=np.array([.25,.50,.75])
UP=np.arange(-3,31)/20.
DOWN=np.linspace(0.,1.,13)
EPS=1e-9

def interp(u,x,p):
    return np.stack([np.interp(u,x,a) for a in p.T],axis=-1)

def sample(u,p):
    return interp(u,np.linspace(0.,1.,len(p)),p)

def widths(u,nodes,data):
    """Shape-preserving cubic through the draggable widths."""
    x,y=np.asarray(nodes),np.asarray(data)
    h=np.diff(x);d=np.diff(y)/h
    valid=d[:-1]*d[1:]>0
    m=np.zeros_like(y,dtype=float)
    m[1:-1]=np.divide(2*d[:-1]*d[1:],d[:-1]+d[1:],out=np.zeros(len(d)-1),where=valid)
    m[0]=d[0];m[-1]=d[-1]
    i=np.clip(np.searchsorted(x,u)-1,0,len(x)-2)
    t=np.clip((u-x[i])/h[i],0.,1.)
    return y[i]+(y[i+1]-y[i])*t*t*(3.-2.*t)+h[i]*t*(1.-t)*((1.-t)*m[i]-t*m[i+1])

def nz(vec):
    return vec/np.maximum(EPS,np.linalg.norm(vec,axis=-1,keepdims=True))

def perp(v):
    return np.stack((-v[...,1],v[...,0]),axis=-1)

def cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]

def triangulate(polys):
    return np.asarray([(p[0],p[k],p[k+1]) for p in polys for k in range(1,len(p)-1)],dtype=int)

def connect(rows,loop=False,invert=False):
    """Quad landings, single-vertex blade tips. No collapsed faces or welded eyes."""
    faces=[]
    for a,b in zip(rows,rows[1:]):
        for j in range(len(a) if loop else len(a)-1):
            k=(j+1)%len(a)
            poly=tuple(dict.fromkeys([a[j],b[j],b[k],a[k]]))
            faces.append(poly[::-1] if invert else poly)
    return faces

def piece(label,xyz,polys,uv,rgb,groups):
    return dict(label=label,v=xyz,polys=polys,t=triangulate(polys),uv=uv,rgb=rgb,zones=groups)

def tangent_normal(line):
    tangent=nz(np.diff(line,axis=0))
    return perp(nz(np.vstack([tangent[0],tangent[:-1]+tangent[1:],tangent[-1]])))

def outwards(p,n):
    # Limit a rail only when neighbouring surface stations would cross.
    # The direction must be in both outside hemispheres at each corner.
    d=np.unwrap(np.arctan2(*np.diff(p,axis=0).T[::-1]))
    a=np.unwrap(np.arctan2(n[:,1],n[:,0]))
    a+=round((d[0]+np.pi/2-a[0])/(2*np.pi))*(2*np.pi)
    b=np.r_[d[0],d];c=np.r_[d,d[-1]]
    a=np.clip(a,np.maximum(b,c)+.055,np.minimum(b,c)+np.pi-.055)
    return np.stack((np.cos(a),np.sin(a)),1)

def stable_rail(line,ray,r,lower=False):
    # Keep a single consistent winding over concave eyelids. Limit width locally,
    # never move the actual rim. In the usual convex case the first pass is final.
    sign=-1 if lower else 1
    ray=outwards(line,ray*sign)*sign
    d=np.diff(line,axis=0)
    turn=sign*cross2(ray[:-1],ray[1:])
    bad=turn>EPS
    if np.any(bad):
        limit=np.full(len(line),np.inf)
        left=np.flatnonzero(bad)
        limit[left]=sign*cross2(d[bad],ray[1:][bad])/turn[bad]
        limit[left+1]=np.minimum(limit[left+1],sign*cross2(d[bad],ray[:-1][bad])/turn[bad])
        r=np.minimum(r,.94*limit)
    return ray,r

def cubic(a,b,c,d,t):
    u=t[:,None];v=1.-u
    return v**3*a+3*u*v*v*b+3*v*u*u*c+u**3*d

def fair_edge(line,w,span):
    """Smooth by distance, not vertex index. Use reflected end samples so
    fingertips and short hooks do not contract toward the centre.
    """
    arc=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(line,axis=0),axis=1))]
    s=np.r_[-arc[:0:-1],arc,2*arc[-1]-arc[-2::-1]]
    x=np.vstack([2*line[0]-line[:0:-1],line,2*line[-1]-line[-2::-1]])
    grid=arc[:,None]+w*span*np.linspace(-1.,1.,13)
    kernel=np.exp(-.5*(np.arange(-6,7)/2.5)**2)
    return np.einsum('ijk,j->ik',interp(grid,s,x),kernel/kernel.sum())

def inner_stroke(line,w,profile,phase=0.):
    """Make a separate ink line through the upper aperture's broad bends.
    Seat is measured inward along the local normal. Arch is a crown-height
    correction in the front plane. Both release as the eyelid makes contact.
    """
    u=UP
    q=fair_edge(line,w,.145)
    n=tangent_normal(q)
    bell=np.sin(np.pi*np.clip((u+.15)/1.22,0.,1.))**2
    fade=np.clip((u+.15)/.30,0.,1.)*np.clip((1.25-u)/.35,0.,1.)
    fade=fade*fade*(3.-2.*fade)
    q-=n*(w*(.005+profile['seat'])*(1.-phase)*fade)[:,None]
    q[:,1]+=w*profile['arch']*(1.-phase)*bell
    # A single cubic lead-in replaces the canthus kink. Align to the
    # interior tangent and keep the onset on the same side of the chord.
    end=8
    a,b=q[0],q[end]
    tangent=nz(q[end+1]-q[end-1])
    direction=nz(b-a)
    sweep=np.arctan2(cross2(tangent,direction),direction@tangent)
    angle=np.arctan2(*direction[::-1])+np.clip(sweep*.82,-.32,.47)
    angle=np.clip(angle,-.58,1.42)
    lead=np.array([np.cos(angle),np.sin(angle)])
    reach=np.linalg.norm(b-a)
    q[:end+1]=cubic(a,a+lead*reach*.35,b-tangent*reach*.34,b,np.linspace(0.,1.,end+1))
    return q

def blade(root,outer,n,k,join,w,pivot):
    """Design the outline, then guard every quad against projected folding."""
    tip=outer[join].copy()
    shoulder=outer[k:join].copy()
    # Feather inward in one continuous stroke across the steep inner canthus.
    end=7
    p=outer[end]
    begin=outer[0]
    tangent=nz(outer[end+1]-outer[end-1])
    run=np.linalg.norm(p-begin)
    outward=nz(root[1]-root[0])+.33*n[1]
    outer[:end+1]=cubic(begin,begin+run*.34*nz(outward),p-.37*run*tangent,p,np.linspace(0.,1.,end+1))
    # The top rail retains its rising tangent at the shoulder, contrary
    # to a linear wide flag. The returning edge turns back early.
    start=outer[k]
    dx=max(.04*w,tip[0]-start[0])
    steep=np.clip((tip[1]-root[join,1])/max(.06*w,tip[0]-root[join,0]),-.38,.92)
    slope=.61*steep-.075
    outgoing=nz(outer[k]-outer[k-2])
    lead=start+.36*dx*outgoing
    stop=tip-.4*dx*np.array([1.,slope])
    outer[k:join+1]=cubic(start,lead,stop,tip,np.linspace(0.,1.,join-k+1))
    heel=join+5
    p=outer[heel]
    dx=max(.04*w,tip[0]-p[0])
    control=tip-.61*dx*np.array([1.,slope+.265])
    control2=p-nz(outer[heel+1]-outer[heel-1])*.058*w
    outer[join:heel+1]=cubic(tip,control,control2,p,np.linspace(0.,1.,heel-join+1))
    for _ in range(2):
        v=.25*(outer[:-2]+2.*outer[1:-1]+outer[2:])
        v[join-1]=tip
        outer[1:-1]=v
    # Keep a rounded shoulder even on the lowest pivot. The tip is the
    # only intentionally sharp station. No one-point spur before the tip.
    outer[k:join]+=(shoulder-outer[k:join])*.34*pivot**2
    vec=outer-root
    size=np.linalg.norm(vec,axis=1)
    ray=nz(vec)
    ray[[0,-1]]=n[[0,-1]]
    ray,size=stable_rail(root,ray,size)
    return root+size[:,None]*ray,ray,size

def ribbon(root,outer,fore,rgb,zones,lower=False):
    n,m=fore.shape
    frac=np.linspace(0.,1.,m)
    p=root[:,None,:]*(1.-frac[None,:,None])+outer[:,None,:]*frac[None,:,None]
    xyz=np.stack([p[...,0],fore,p[...,1]],-1)
    rows=np.zeros((n,m),int)
    rows[1:-1]=np.arange((n-2)*m).reshape(-1,m)+1
    rows[-1]=rows[-2,-1]+1
    keep=np.r_[0,np.arange(m,(n-1)*m),m*(n-1)]
    uv=np.stack(np.meshgrid(np.linspace(0.,1.,n),frac,indexing='ij'),axis=2)
    uv[0,:,1]=uv[-1,:,1]=.5
    pick={'01 贴眼边':rows[:,0],'02 外轮廓':rows[:,-1]}
    if m>2:pick['03 脊线']=rows[1:-1,1]
    pick.update({name:np.unique(rows[ids].ravel()) for name,ids in zones.items()})
    return piece('下睫' if lower else '上睫',xyz.reshape(-1,3)[keep],
                 connect(rows.tolist(),invert=lower),uv.reshape(-1,2)[keep],rgb.reshape(-1,3)[keep],pick)

class Eye:
    def __init__(self,q,skin,lens,settings,side,closure=0.,*,driver=None):
        self.driver=driver
        self.closure=closure
        self.q=q
        self.skin=skin;self.lens=lens
        self.p=settings['eyes'][side];self.g=settings
        self.W=w=q[14,0]-q[0,0]
        if not 12.<w<90.:raise ValueError('眼孔宽度超出可贴合范围，请先检查四边眼眶。')
        self.orig=q[0,[0,2]]
        self.top=q[TOP]
        self.low=q[LOW]
        self.lx=(self.low[:,0]-q[0,0])/w
        if np.any(np.diff(self.lx)<.0005):
            f=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(self.low[:,[0,2]],axis=0),axis=1))]
            self.lx=f/f[-1]
        self.handles=[]
        self.lines=[]
        self.side=side
        self.rows=[]
        self.outlines=[]
        self.stations={}
        self.top_rails=None
        self.bottom_rails=None

    def norm(self,p):
        return ((np.asarray(p)-self.orig)/self.W).round(6).tolist()

    def plot(self,tag,rail,other):
        self.outlines.append(dict(id=tag,path=self.norm(np.vstack([rail,other[::-1]]))))

    def node(self,key,point,axis=None,**details):
        item=dict(id=key,pos=self.norm(point),**details)
        if axis is not None:item['axis']=np.asarray(axis).round(6).tolist()
        self.handles.append(item)

    def project(self,xz,fallback):
        x,z=xz[...,0],xz[...,1]
        plane=self.skin.depth(x,z,fallback)
        eye,edge=self.lens(x,z)
        return np.minimum(plane,np.where(edge<.024,eye,np.inf))

    def surface(self,root,outer,raw,relief,lower=False):
        m=2 if lower else 3
        frac=np.linspace(0.,1.,m)
        pos=root[:,None,:]*(1.-frac[None,:,None])+outer[:,None,:]*frac[None,:,None]
        fore=self.project(pos,raw[:,1,None])-relief*self.W
        # Clearance at the midpoints prevents a straight chord cutting into
        # the forehead or lens in the steeper outer quarter of the opening.
        for axis in (0,1):
            s=(slice(None,-1),slice(None)) if axis==0 else (slice(None),slice(None,-1))
            t=(slice(1,None),slice(None)) if axis==0 else (slice(None),slice(1,None))
            mid=(pos[s]+pos[t])*.5
            y=(fore[s]+fore[t])*.5
            lift=np.maximum(0.,y-self.project(mid,y+.5)+.06)
            diff=np.zeros_like(fore)
            diff[s]=lift;diff[t]=np.maximum(diff[t],lift)
            fore-=diff
        return fore

    def shut(self,u):
        # A common, shallow closed margin, pinned at the actual canthi.
        # X runs from medial to temporal corner in this eye's own space.
        u=np.asarray(u)
        edge=self.q[0]+(self.q[14]-self.q[0])*u[...,None]
        bow=min(.083*self.W,.135*np.ptp(self.q[:,2]))
        edge[...,2]-=bow*np.sin(np.pi*np.clip(u,0.,1.))
        return edge

    def close_top(self,root,outer,u,h,r,join):
        w,d,g=self.W,self.p,self.g
        # Redistribute the turning part of the hook along the last segment of
        # the shut lid. A simple global scale would collapse the blades.
        x=np.where(u<0.,d['toe']*u/.15,np.where(u<=1.,.875*u,.875+.125*h))
        closed=self.shut(x)[:,[0,2]]
        # Continue the closed tangent through the toe. Using a rising toe on
        # a now-descending contact line produces a new corner during blinking.
        closed[u<0.,1]+=x[u<0.]*w*((closed[4,1]-closed[3,1])/(closed[4,0]-closed[3,0])
                                    -(self.q[14,2]-self.q[0,2])/w)
        closed=inner_stroke(closed,w,d,1.)
        a=tangent_normal(closed)
        angle=np.arctan2(a[:,1],a[:,0])
        tip=np.clip(.49+g['angle']*.16+.74*d['wingZ'],.46,.74)
        at=17
        angle[at:join+1]=np.linspace(angle[at],tip,join-at+1)
        angle[join:]=tip+(.43-tip)*h[join:]
        ray=np.stack([np.cos(angle),np.sin(angle)],1)
        radius=r.copy()*.78
        radius[:5]=np.linspace(0.,max(.018*w,radius[4]),5)
        reach=w*(.105+d['wingX']*(1.+.32*g['length'])*.75)
        radius[at:join+1]=radius[at]+(reach-radius[at])*np.linspace(0.,1.,join-at+1)**2
        # The closing margin still advances on its last segment. A power
        # taper with zero final slope doubles back just before contact.
        radius[join:]=reach*(1.-h[join:])
        ray,radius=stable_rail(closed,ray,radius)
        t=self.closure
        moving=root+(closed-root)*t
        # Rotate the taper with its moving tangent at half closure. A linear
        # blend between a downward hook and a horizontal margin turns inside
        # out at the very end of the hook on a low-swept style.
        delta=outer-root
        a=np.arctan2(delta[:,1],delta[:,0])
        a[[0,-1]]=a[[1,-2]]
        b=np.arctan2(ray[:,1],ray[:,0])
        theta=a+np.arctan2(np.sin(b-a),np.cos(b-a))*t
        width=np.linalg.norm(delta,axis=1)*(1.-t)+radius*t
        vec,width=stable_rail(moving,np.stack([np.cos(theta),np.sin(theta)],1),width)
        return moving,moving+vec*width[:,None]

    def covers(self):
        """Test-only skin-coloured reference lids, separate from the face.
        The corners of both covers share a boundary throughout the motion.
        """
        result=[]
        for low in (False,True):
            seq=self.q[LOW] if low else self.q[np.r_[0,25:13:-1]]
            # Include every aperture vertex. Match sampling on the free borders.
            track=np.r_[np.linspace(0.,.875,11),.94,1.]
            a=self.lx if low else track
            u=np.union1d(np.linspace(0.,1.,33),np.union1d(self.lx,track))
            u=np.round(u,9);u=np.unique(u)
            start=interp(u,a,seq)
            end=self.shut(u)
            # Keep the whole cover in front of the lens, including early closure.
            r=np.linspace(0.,1.,6)
            t=self.closure*r
            pos=start[:,None,:]+(end-start)[:,None,:]*t[None,:,None]
            y=self.project(pos[:,:,[0,2]],pos[:,:,1])
            smooth=np.sin(np.pi*u)[:,None]
            y-=.19+.055*smooth+self.closure*.085
            pos[:,:,1]=y
            # Neutral starts as a short fold just outside the boundary.
            pos[:,:,2]+=(-1. if low else 1.)*(1.-self.closure)*r[None,:]*smooth*.055
            ids=np.zeros((len(u),len(r)),int)
            ids[1:-1]=np.arange(1,(len(u)-2)*len(r)+1).reshape(-1,len(r))
            ids[-1]=ids[-2,-1]+1
            keep=np.r_[0,np.arange(len(r),(len(u)-1)*len(r)),pos.size//3-1]
            uv=np.stack(np.meshgrid(u,r,indexing='ij'),-1)
            color=np.broadcast_to(np.array([255.,231.,218.]),pos.shape).copy()
            item=piece('下睑示意' if low else '上睑示意',pos.reshape(-1,3)[keep],
                       connect(ids.tolist(),invert=not low),uv.reshape(-1,2)[keep],
                       color.reshape(-1,3)[keep],{'贴眼边':ids[:,0],'活动边':ids[:,-1]})
            item['name']=item['label']+('.R' if self.side=='left' else '.L')
            item['eye']=self.side
            if self.side=='left':
                item['v'][:,0]*=-1.
                item['polys']=[(f[0],*f[:0:-1]) for f in item['polys']]
                item['t']=triangulate(item['polys'])
            result.append(item)
        return result

    def upper(self):
        d,g,w=self.p,self.g,self.W
        u=UP;h=np.clip((u-1.)*2.,0.,1.)
        raw=sample(u,self.top)
        ext=np.clip(-u/.15,0.,1.)
        raw[:,0]-=d['toe']*ext*w
        raw[:,2]-=w*(.047*ext+.12*d['toe']*ext**1.5)
        pivot=d['pivot']
        pivot_u=2.*pivot/5.
        reach=pivot_u+(1.-pivot_u)*d['hook']
        shift=(u>.80)&(u<=1.)
        raw[shift]=sample((u[shift]-.80)/.20*(.5+.5*pivot),self.q[18:13:-1])
        raw[u>1.]=sample(pivot_u+h[u>1.]*(reach-pivot_u),self.q[16:10:-1])
        root=inner_stroke(raw[:,[0,2]],w,d)
        n=tangent_normal(root)
        wt=1.+.36*g['weight']
        anchors=np.r_[-.15,0.,H_POINTS,1.,1.5]
        dim=np.r_[0.,min(.055,d['upper'][0]*.72),d['upper'],.079,0.]
        r=widths(u,anchors,dim)*wt
        a=d['wingX']*(1.+.32*g['length'])
        phi=np.arctan2(d['wingZ'],d['wingX'])+np.deg2rad(10.*g['angle'])
        phi=np.clip(phi,-.40-.46*pivot,.76)
        wing=np.array([a,a*np.tan(phi)])
        # Two different tapers meet at the exact wing tip. Keep the lower lip
        # near the outer canthus rather than leaving a straight triangular flag.
        k=int(np.argmin(abs(u-.8)));join=int(np.argmin(abs(u-1.)))
        lead=np.clip((u-.8)/.2,0.,1.)
        start=np.arctan2(n[k,1],n[k,0])
        take=(u>=.8)&(u<=1.)
        tail=u>1.
        p=start+(phi-start)*lead[take]**1.13
        n[take]=np.stack([np.cos(p),np.sin(p)],1)
        r[take]=r[k]+(np.linalg.norm(wing)-r[k])*lead[take]**1.72
        phi2=np.arctan2(n[-1,1],n[-1,0])
        p=phi+(min(-.26,phi2)-phi)*h[tail]**.72
        n[tail]=np.stack([np.cos(p),np.sin(p)],1)
        r[tail]=np.linalg.norm(wing)*(1.-h[tail])**4.15+(.058*wt)*np.sin(np.pi*h[tail])**1.18
        n,r=stable_rail(root,n,w*r)
        r[[0,-1]]=0
        outer,n,r=blade(root,root+n*r[:,None],n,k,join,w,pivot)
        if self.closure:root,outer=self.close_top(root,outer,u,h,r,join)
        if self.driver is not None:
            # Keep the same cross sections, but seat them on the actual
            # production lid margins, including their independent half poses.
            idx=np.maximum(u,0.)*10.
            idx[shift]=8.+(u[shift]-.80)/.20*(2.+2.*pivot)
            idx[tail]=10.+5.*(pivot_u+h[tail]*(reach-pivot_u))
            parameter=np.where(idx<=12.,idx/12.,1.+(idx-12.)/14.)
            closed=np.where(u<=1.,.875*u,.875+.125*h)
            seated,placed,raw=self.driver.upper(parameter,closed,root,outer,raw)
            # The production margin supplies the pose and thickness. Refit
            # the ink after seating so it cannot snap to its polygon edges.
            root=inner_stroke(seated,w,d,self.closure)
            delta=placed-seated
            ray=nz(delta)
            ray[[0,-1]]=ray[[1,-2]]
            ray,extent=stable_rail(root,ray,np.linalg.norm(delta,axis=1))
            outer=root+ray*extent[:,None]
        # Short, downturned hooks can lose the first returning sections
        # to the winding guard. Redirect a pinched return as one coherent
        # taper instead of allowing a second spike beside the wing.
        seg=np.diff(outer,axis=0)
        turn=np.diff(np.unwrap(np.arctan2(*seg.T[::-1])))
        if np.max(abs(turn[join:]))>.78 or abs(turn[join-2])>.78:
            delta=outer-root
            ray=nz(delta)
            ray[[0,-1]]=ray[[1,-2]]
            lengths=np.linalg.norm(delta,axis=1)
            back=join-2
            angle=np.arctan2(*ray[back][::-1])
            desired=np.arctan2(*ray[join][::-1])
            end=min(angle,desired)
            theta=np.linspace(angle,end,join-back+1)
            ray[back:join+1]=np.stack((np.cos(theta),np.sin(theta)),1)
            ray[join:]=ray[join]
            reach=max(lengths[join],lengths[back]*1.22)
            lengths[back:join+1]=np.linspace(lengths[back],reach,join-back+1)
            lengths[join:]=reach*(1.-h[join:])
            ray,extent=stable_rail(root,ray,lengths)
            outer=root+ray*extent[:,None]
        cover=np.clip(r/(w*.043),0.,1.)[:,None]
        ridge=(.006+cover*(.008+d['relief']*.03)*[.39,1.,.22])
        ridge+=np.exp(-((u-1.)/.116)**2)[:,None]*[0.,.009,.031]*(.55+d['relief'])
        y=self.surface(root,outer,raw,ridge)-.36*self.closure
        ink=np.array([[36.,22.,42.],[48.,28.,50.],[66.,42.,64.]])
        hue=ink[None]+(1.-cover[:,None])*[25.,11.,10.]+np.exp(-((u-.51)/.17)**2)[:,None,None]*[11.,7.,10.]
        self.rows.append(ribbon(root,outer,y,hue,{'04 眼头':u<=.15,'05 眼尾':u>=.80}))
        row=self.rows[-1]
        for i,at in enumerate(H_POINTS,1):
            j=int(np.argmin(abs(u-at)))
            row['zones'][f'06 上缘 {i}']=np.arange(1+(j-1)*3,1+j*3)
        row['zones']['07 翼尖']=np.array([join*3])
        self.top_rails=(u,root,outer,y)
        self.plot('upper',root,outer)
        for i,x in enumerate(H_POINTS):
            j=int(np.argmin(abs(u-x)))
            self.node('upper.'+str(i),outer[j],n[j]*wt)
        self.node('arch',root[13],[0.,1.])
        self.node('seat',root[18],-tangent_normal(root)[18])
        self.node('wing',outer[join],origin=self.norm(root[join]))
        self.node('toe',root[0],[-1.,-.12])
        self.node('hook',root[-1],line=self.norm(sample(np.linspace(pivot_u,1.,16),self.q[16:10:-1])[:,[0,2]]))
        self.stations['upper']=self.norm(root)

    def lower(self):
        d,g,w=self.p,self.g,self.W
        u=DOWN;stations=d['start']+(d['end']-d['start'])*u
        raw=interp(stations,self.lx,self.low);root=raw[:,[0,2]]
        if self.driver is not None:
            raw=self.driver.lower(stations,self.lx)
            root=raw[:,[0,2]]
        elif self.closure:root=root+(self.shut(stations)[:,[0,2]]-root)*self.closure
        root=fair_edge(root,w,.065)
        n=-tangent_normal(root);wt=(1.+g['lower']*.81)
        radius=w*wt*widths(u,np.r_[0.,L_POINTS,1.],np.r_[0.,d['lower'],0.])
        n,r=stable_rail(root,n,radius,True)
        r[[0,-1]]=0.
        outer=root+r[:,None]*n
        y=self.surface(root,outer,raw,np.ones((len(u),2))*[.007,.009],True)
        y-=.33*self.closure
        self.bottom_rails=(stations,root,outer,y)
        if not d['showLower']:return
        hue=np.array([[[60.,33.,56.],[84.,44.,65.]]])+(1.-np.sin(np.pi*u))[:,None,None]*[61.,40.,30.]
        self.rows.append(ribbon(root,outer,y,hue,{'04 眼中':(u>=.33)&(u<=.67)},True))
        for i,j in enumerate((3,6,9),1):
            self.rows[-1]['zones'][f'05 下缘 {i}']=np.array([2*j-1,2*j])
        self.plot('lower',root,outer)
        for i,j in enumerate((3,6,9)):self.node('lower.'+str(i),outer[j],n[j]*wt)
        self.node('start',root[0]);self.node('end',root[-1])
        self.stations['lower']=self.norm(root)

    def tuft(self,idx,d):
        if not d['enabled']:return
        low=d['kind']=='lower'
        under=d['kind']=='under'
        u=d['at'];w=self.W
        g=self.g
        stations,inner,outer,y=self.bottom_rails if low else self.top_rails
        if low:
            anchor=(self.driver.lower(u,self.lx) if self.driver is not None else interp(u,self.lx,self.low))
            pos=anchor[[0,2]]
            if self.closure and self.driver is None:pos=pos+(self.shut(u)[[0,2]]-pos)*self.closure
            if stations[0]<=u<=stations[-1] and self.p['showLower']:
                pos=interp(u,stations,inner*.52+outer*.48)
        else:
            anchor=sample(u,self.top)
            t=.125 if under else .63
            pos=interp(u,stations,inner*(1.-t)+outer*t)
        # Blades project independently from their own lid, even if the thin
        # lower line stops short of the outermost accent.
        area=('lower' if low else 'under' if under else 'upper')
        m={'sheet':2,'keel':3,'diamond':4}[d['section']]
        rows=4 if m in (2,4) else 6
        t=np.linspace(0.,1.,rows+1)
        gain=np.array([1.+.21*g['fan']+.10*g['length'],1.+.54*g['fan']])
        if low:gain*=1.+.28*g['lower']
        vec=np.array([d['dx'],d['dz']])*gain*w
        length=np.linalg.norm(vec)
        wide=min(w*d['width'],.72*length)
        shift=perp(vec)*(.64*d['bend'])
        path=pos+t[:,None]*vec+4*(t*(1.-t))[:,None]*shift
        normal=perp(nz(vec+4*(1.-2*t)[:,None]*shift))
        width=.5*wide*(1.-t)**1.12
        # Triangular section for protruding upper accents. The underside
        # returns to the root without a second coplanar sheet. Lower accents
        # are single tapered sheets with two rails.
        rail=np.array([-1.,0.,1.,0.]) if m==4 else np.linspace(-1.,1.,m)
        xyz=path[:,None,:]+normal[:,None,:]*width[:,None,None]*rail[None,:,None]
        y0=self.project(xyz,np.full((len(t),m),anchor[1]))
        if low:
            root_depth=float(self.project(pos[None,:],anchor[1])[0])-.011*w-.38*self.closure
            if self.p['showLower'] and stations[0]<=u<=stations[-1]:
                root_depth=interp(u,stations,y).mean()-.045
        else:
            local=interp(u,stations,y)
            root_depth=np.interp(.125 if under else .63,[0.,.5,1.],local)-.045
        # The projected base is seated into the host. The leading crest moves
        # in front of the skin, tapering to one genuine, shared tip vertex.
        surface=np.minimum(y0,root_depth+(y0-y0[0].mean()))
        fall=t[:,None]
        depth=surface-w*(.002+.013*d['lift']+d['lift']*.072*fall**1.55)
        depth[0]=root_depth+(depth[0]-depth[0].mean())*.26
        depth[1:]-=.23*self.closure
        if m>2:depth[:,1]-=np.minimum(.68,wide*.3)*(1.-t)
        if m==4:depth[:,3]=depth[:,1]+np.minimum(.96,wide*.54)*(1.-t)
        coords=np.stack([xyz[...,0],depth,xyz[...,1]],-1)
        ids=np.arange(len(t)*m).reshape(-1,m)
        ids[-1]=ids[-1,0]
        count=ids[-1,0]+1
        uv=np.stack(np.meshgrid(t,np.linspace(0.,1.,m),indexing='ij'),axis=-1)
        uv[-1,:,1]=.5
        hue=np.array([62.,33.,55.] if low else [45.,24.,44.])
        colors=np.broadcast_to(hue+(t[:,None,None]**1.6)*[27.,17.,18.],coords.shape).copy()
        if m>2:colors[:,1]+=[14.,9.,12.]
        groups={'01 根部':ids[0],'02 尖端':ids[-1,:1]}
        if m>2:groups['03 脊线']=ids[:-1,1]
        tag=('下副睫' if low else '内副睫' if under else '上副睫')+'.%02d'%(idx+1)
        self.rows.append(piece(tag,coords.reshape(-1,3)[:count],connect(ids.tolist(),m>2),
                               uv.reshape(-1,2)[:count],colors.reshape(-1,3)[:count],groups))
        self.rows[-1].update(section=m,kind=area,index=idx,anchor=u)
        key='tufts.'+str(idx)
        self.plot(key,xyz[:,0],xyz[:,2 if m==4 else -1])
        self.node(key+'.root',pos,kind=area)
        self.node(key+'.tip',path[-1],scale=gain.tolist(),origin=self.norm(pos))

    def build(self):
        if self.driver is not None:self.closure=self.driver.upper_phase
        self.upper()
        if self.driver is not None:self.closure=self.driver.lower_phase
        self.lower()
        for i,t in enumerate(self.p['tufts']):
            if self.driver is not None:
                self.closure=self.driver.lower_phase if t['kind']=='lower' else self.driver.upper_phase
            self.tuft(i,t)
        info=dict(rim=self.norm(self.q[:,[0,2]]),width=round(float(self.W),5),paths=self.outlines,
                  nodes=self.handles,rails=self.stations,lowerU=self.lx.round(6).tolist(),
                  upperRail=self.norm(self.top_rails[1][3:24]))
        sign=-1. if self.side=='left' else 1.
        for p in self.rows:
            p['eye']=self.side
            p['name']=p['label']+('.R' if sign<0 else '.L')
            if sign<0:
                p['v'][:,0]*=-1.
                p['t']=p['t'][:,[0,2,1]]
                p['polys']=[(face[0],*face[:0:-1]) for face in p['polys']]
        return self.rows,info

def joined(result):
    rows=[];charts={}
    for key,(items,info) in result.items():
        charts[key]=info
        rows.extend(items)
    offset=np.cumsum([0]+[len(p['v']) for p in rows[:-1]])
    return dict(v=np.vstack([p['v'] for p in rows]),t=np.vstack([p['t']+i for p,i in zip(rows,offset)]),
                rgb=np.vstack([p['rgb'] for p in rows]),pieces=rows,charts=charts)

def generate(face,rings,settings,closure=0.,covers=False):
    """Face is the caller's verified 1351 point surface (mm). No file I/O."""
    from . import trial_parts as study
    result={};lids=[]
    for i,side in enumerate(('left','right')):
        flip=np.array([-1. if i==0 else 1.,1.,1.])
        q=face[rings[i]]*flip
        skin=study._Skin(face[study._SKIN[i]]*flip)
        _,lens=study._eye(q,flip[0])
        eye=Eye(q,skin,lens,settings,side,closure)
        result[side]=eye.build()
        if covers:lids.extend(eye.covers())
    packet=joined(result)
    if covers:packet['covers']=lids
    return packet
