"""Temporary, untextured eye studies for the fixed Face53 1351-point head.
All vertices are in world mm. All colours are sRGB display values.
"""
import numpy as np

# Native index connectivity at the brow and temples. Only indices are retained.
# Positions on both sides always come from the current deformed face.
_SIDES = np.array([[
    318, 316, 317, 315, 313, 314, 312, 311, 42, 44, 43, 310, 309, 308, 450, 307, 451, 452, 453, 454,
    455, 456, 457, 458, 321, 320, 322, 325, 326, 331, 329, 330, 332, 333, 347, 338, 336, 334, 337, 335,
    339, 340, 341, 342, 343, 344, 345, 346, 459, 552, 553, 554, 555, 556, 557, 558, 559, 560, 614, 615,
    616, 617, 741, 619, 742, 743, 622, 744, 745, 747, 748, 749, 750, 751, 753, 752, 755, 756, 754, 746,
    758, 801, 760, 799, 804, 803, 806, 805, 802, 757, 808, 759, 809, 761, 811, 810, 807, 814, 812, 800,
    813, 817, 816, 815, 763, 818, 820, 822, 823, 792, 790, 824, 825, 826, 827, 828, 829, 831, 834, 837,
    841, 845, 764, 762, 765, 797, 796, 795, 798, 794, 789,
], [
    211, 212, 214, 215, 216, 217, 218, 219, 220, 221, 222, 223, 224, 225, 226, 227, 228, 229, 230, 231,
    232, 233, 234, 235, 236, 237, 238, 239, 240, 241, 242, 243, 244, 245, 252, 255, 258, 260, 261, 262,
    263, 264, 265, 266, 267, 268, 269, 270, 460, 561, 562, 563, 564, 565, 566, 567, 568, 569, 614, 615,
    616, 617, 618, 619, 620, 621, 622, 623, 624, 625, 626, 627, 628, 629, 630, 631, 632, 633, 634, 635,
    636, 637, 638, 639, 640, 641, 642, 643, 644, 645, 646, 647, 648, 649, 650, 651, 652, 653, 654, 655,
    656, 657, 658, 659, 660, 661, 662, 663, 667, 668, 669, 670, 671, 672, 673, 674, 675, 677, 680, 683,
    687, 691, 1061, 1063, 1064, 1068, 1069, 1071, 1072, 1073, 1075,
]])
_SKIN = _SIDES[:, np.array([
    2, 0, 1, 3, 2, 1, 1, 4, 3, 3, 4, 5, 6, 5, 4, 4, 7, 6, 7, 8,
    6, 7, 9, 8, 8, 9, 10, 9, 11, 10, 10, 11, 12, 13, 12, 11, 13, 11, 14, 15,
    12, 13, 13, 14, 16, 13, 17, 15, 17, 13, 16, 17, 18, 15, 19, 17, 16, 19, 18, 17,
    19, 16, 20, 21, 18, 19, 22, 19, 20, 22, 21, 19, 23, 21, 22, 2, 24, 25, 26, 25,
    24, 2, 25, 0, 25, 26, 27, 27, 26, 28, 29, 0, 25, 25, 27, 29, 28, 30, 27, 31,
    30, 28, 32, 27, 30, 27, 32, 29, 33, 30, 31, 33, 32, 30, 34, 32, 33, 35, 34, 33,
    33, 36, 35, 36, 33, 37, 33, 31, 37, 37, 38, 36, 37, 31, 39, 40, 38, 37, 37, 39,
    40, 39, 41, 40, 40, 41, 42, 40, 42, 43, 40, 44, 38, 44, 40, 43, 44, 43, 45, 44,
    45, 46, 47, 44, 46, 36, 38, 58, 38, 44, 59, 60, 59, 44, 47, 60, 44, 61, 60, 47,
    47, 62, 61, 63, 61, 62, 62, 47, 64, 47, 46, 64, 62, 65, 63, 66, 63, 65, 62, 64,
    67, 64, 46, 68, 68, 67, 64, 46, 69, 68, 46, 45, 69, 43, 69, 45, 43, 42, 49, 43,
    49, 69, 49, 48, 69, 69, 48, 70, 68, 69, 70, 48, 57, 70, 70, 57, 56, 68, 70, 71,
    67, 68, 71, 72, 70, 56, 71, 70, 72, 72, 56, 55, 67, 71, 73, 72, 55, 74, 74, 55,
    54, 71, 72, 75, 75, 72, 74, 73, 71, 75, 54, 76, 74, 76, 54, 53, 75, 74, 77, 77,
    74, 76, 73, 75, 78, 78, 75, 77, 79, 67, 73, 67, 79, 62, 79, 65, 62, 78, 80, 73,
    80, 79, 73, 77, 81, 78, 79, 80, 82, 78, 83, 80, 81, 83, 78, 82, 80, 83, 81, 77,
    84, 76, 84, 77, 84, 85, 81, 85, 83, 81, 86, 84, 76, 85, 84, 87, 87, 84, 86, 85,
    88, 83, 87, 88, 85, 76, 89, 86, 53, 89, 76, 87, 86, 90, 91, 89, 53, 53, 52, 91,
    92, 86, 89, 89, 91, 92, 92, 90, 86, 93, 91, 52, 52, 23, 93, 94, 92, 91, 91, 93,
    94, 90, 92, 95, 94, 95, 92, 96, 87, 90, 96, 90, 95, 88, 87, 96, 95, 94, 97, 95,
    98, 96, 97, 98, 95, 88, 96, 99, 97, 94, 100, 100, 94, 93, 96, 98, 101, 101, 99, 96,
    102, 98, 97, 101, 98, 102, 103, 97, 100, 103, 102, 97, 93, 104, 100, 103, 100, 104, 23, 104,
    93, 23, 22, 104, 104, 22, 20, 104, 20, 103, 103, 105, 102, 20, 106, 103, 103, 106, 105, 106,
    20, 107, 107, 20, 16, 109, 101, 102, 108, 107, 111, 16, 111, 107, 111, 112, 108, 111, 16, 14,
    113, 112, 111, 14, 113, 111, 113, 114, 112, 113, 14, 115, 114, 113, 116, 115, 116, 113, 14, 117,
    115, 14, 11, 117, 11, 9, 117, 117, 9, 7, 116, 115, 118, 118, 115, 117, 117, 119, 118, 117,
    7, 119, 118, 119, 120, 120, 119, 7, 120, 7, 4, 4, 121, 120, 1, 121, 4, 24, 2, 50,
    51, 50, 2, 2, 3, 51, 5, 51, 3, 65, 122, 66, 122, 65, 123, 79, 123, 65, 82, 123,
    79, 122, 123, 124, 124, 123, 82, 124, 82, 125, 83, 125, 82, 125, 126, 124, 126, 125, 127, 128,
    125, 83, 128, 127, 125, 83, 88, 128, 99, 128, 88, 129, 128, 99, 127, 128, 129, 129, 99, 101,
    101, 109, 129, 130, 129, 109, 109, 110, 130,
]).reshape(-1,3)]

def _smooth(a,b,x):
    u=np.clip((x-a)/(b-a),0,1)
    return u*u*(3-2*u)


def _mix(a,b,f):
    f=np.asarray(f)[...,None]
    return (1-f)*np.asarray(a)+f*np.asarray(b)


def _grid(n,m,closed=False):
    j=np.arange(n*m).reshape(n,m)
    k=np.roll(j,-1,axis=0)
    if not closed:
        j,k=j[:-1],k[:-1]
    return np.stack((j[:,:-1],k[:,:-1],k[:,1:],j[:,:-1],k[:,1:],j[:,1:]),axis=-1).reshape(-1,3)


def _join(parts):
    coords,colors,faces=[],[],[]
    start=0
    for v,t,c in parts:
        v=v.reshape(-1,3)
        coords.append(v)
        faces.append(t+start)
        colors.append(np.broadcast_to(np.asarray(c).reshape(-1,3),v.shape))
        start+=len(v)
    v=np.vstack(coords)
    t=np.vstack(faces)
    a,b,d=v[t].transpose(1,0,2)
    reverse=(b[:,0]-a[:,0])*(d[:,2]-a[:,2])<(d[:,0]-a[:,0])*(b[:,2]-a[:,2])
    t[reverse]=t[reverse,::-1]
    return dict(v=v,t=t,rgb=np.vstack(colors).clip(0,255))


class _Skin:
    """Orthographic intersections on the actual facial triangles, in temple-local X."""
    def __init__(self,tri):
        self.low=tri.min(axis=1)-1.e-5
        self.high=tri.max(axis=1)+1.e-5
        a=tri[:,0]
        b=tri[:,1]-a
        c=tri[:,2]-a
        det=b[:,0]*c[:,2]-b[:,2]*c[:,0]
        det[np.abs(det)<1.e-8]=1.e-8
        self.planes=np.stack((a[:,0],a[:,2],a[:,1],c[:,2]/det,-c[:,0]/det,
                              -b[:,2]/det,b[:,0]/det,b[:,1],c[:,1]),axis=1)

    def depth(self,x,z,fallback):
        # Sparse bounding-box pass prevents large arrays for dense lash ribbons.
        xx,zz=x.reshape(-1,1),z.reshape(-1,1)
        point,tri=np.nonzero((xx>=self.low[:,0]) & (xx<=self.high[:,0]) &
                             (zz>=self.low[:,2]) & (zz<=self.high[:,2]))
        x0,z0,y0,ux,uz,wx,wz,uy,wy=self.planes[tri].T
        dx=xx[point,0]-x0
        dz=zz[point,0]-z0
        u=ux*dx+uz*dz
        w=wx*dx+wz*dz
        valid=(u>=-1.e-6)&(w>=-1.e-6)&(u+w<=1.000001)
        d=np.full(x.size,np.inf)
        np.minimum.at(d,point[valid],(y0+u*uy+w*wy)[valid])
        d=d.reshape(x.shape)
        return np.where(np.isfinite(d),d,fallback)


def _paint(r,co,si,dx,dz,width,height):
    # Dark limbus and lid occlusion, clearer violet towards the lower lens.
    x,z=r*co,r*si
    light=_smooth(.45,-.95,z)
    iris=_mix([52,39,76],[174,140,220],light)
    glow=np.exp(-((x*.97)**2/.43+(z+.75)**2/.057))
    iris+=glow[:,None]*[67,78,49]
    iris+=np.exp(-((np.abs(x)-.72)**2/.019+(z+.22)**2/.13))[:,None]*[22,28,44]
    phase=np.arctan2(si,co)
    grain=(np.cos(17*phase)+.48*np.sin(33*phase)+.25*np.sin(9*phase))*6.8
    iris+=(_smooth(.32,.85,r)*_smooth(.98,.82,r)*light*grain)[:,None]
    iris=_mix(iris,_mix([41,26,49],[94,60,111],light),_smooth(.82,.995,r))
    p=np.hypot(1.09*x,.80*(z-.018))
    center=_mix([28,18,45],[61,40,89],_smooth(.18,-.42,z))
    center+=np.exp(-(x*x/.023+(z+.242)**2/.011))[:,None]*[77,65,81]
    iris=_mix(center,iris,_smooth(.29,.367,p))
    shadow=_smooth(.05,.52,dz/height)
    iris=_mix(iris,[34,22,46],shadow*.72)
    white=_mix([255,250,248],[149,127,162],_smooth(-.04,.51,dz/height))
    white=_mix(white,[206,167,168],_smooth(.31,.54,np.abs(dx)/width)*.49)
    return np.where((r>1.)[:,None],white,iris)


def _eye(q,sign):
    # Elliptic iris clipped against the real aperture. Keep the 26 corners and
    # subdivide straight rim segments in 3D, so even oblique views share a seam.
    width=q[14,0]-q[0,0]
    cx=q[0,0]+.464*width
    upper=q[np.r_[0,25:13:-1]]
    lower=q[:15]
    top=np.interp(cx,upper[:,0],upper[:,2])
    low=np.interp(cx,lower[:,0],lower[:,2])
    height=max(3.,top-low)
    rx=np.clip(max(.156*width+.18*height,.443*height),.19*width,.307*width)
    rz=np.clip(max(.18*width+.177*height,.546*height),.205*width,.37*width)
    cz=low+min(rz*.99,height*.58)
    axes=np.array([rx,rz])
    f=np.arange(3)/3.
    rim=_mix(q[:,None],np.roll(q,-1,axis=0)[:,None],f).reshape(-1,3)
    ray=rim[:,(0,2)]-[cx,cz]
    edge=np.linalg.norm(ray/axes,axis=1)
    unit=ray/axes/edge[:,None]
    # Bowl depth and both tilt components come from this side's rim.
    D=np.column_stack((np.ones(len(rim)),ray))
    y0,sx,sz=np.linalg.solve(D.T@D,D.T@rim[:,1])
    y0-=min(.047*width,.081*height)
    lin=ray@[sx,sz]
    sag=rim[:,1]-y0-lin
    # Material rings stay at constant iris radius up to the lid.
    bands=np.array([0.,.13,.22,.27,.30,.335,.37,.408,.48,.58,.67,.75,.81,.88,.925,.97,.997,1.007,1.05])
    e=edge[:,None]
    r=np.minimum(e,bands)
    r=np.column_stack((r,r[:, -1:]+(e-r[:, -1:])*np.array([.22,.48,.74,1.])))
    keep=np.diff(r,axis=1,prepend=0.)>1.e-7
    keep[0,0]=True
    lookup=np.where(keep,np.cumsum(keep).reshape(r.shape)-1,-1)
    lookup[:,0]=0
    lookup=np.maximum.accumulate(lookup,axis=1)
    t=lookup.ravel()[_grid(*r.shape,closed=True)]
    t=t[(t[:,0]!=t[:,1])&(t[:,1]!=t[:,2])&(t[:,2]!=t[:,0])]
    i=np.nonzero(keep)[0]
    rr=r[keep]
    ratio=rr/edge[i]
    dx,dz=(ratio[:,None]*ray[i]).T
    # Keep the iris nearly upright. Transfer the residual slope to the
    # scleral shoulder, then join the exact rim, including the lower ledge.
    tilt=np.clip(sz*.58,-.25,.25)
    bend=(sz-tilt)*dz*(1.-ratio**2)
    depth=y0+lin[i]*ratio+sag[i]*ratio**2-bend
    mesh=np.column_stack((cx+dx,depth,cz+dz))
    paint=_paint(rr,*unit[i].T,dx,dz,width,height)
    # Specular glints use the same curved surface, always lit from screen left.
    a=np.arctan2(unit[:,1],unit[:,0])
    order=np.argsort(a)
    def lens(x,z):
        u=(x-cx)/rx
        v=(z-cz)/rz
        angle=np.arctan2(v,u)
        k=np.interp(angle,a[order],(sag/edge**2)[order],period=2*np.pi)
        h=np.interp(angle,a[order],edge[order],period=2*np.pi)
        r2=u*u+v*v
        bend=(sz-tilt)*(z-cz)*(1.-r2/h**2)
        return y0+sx*(x-cx)+sz*(z-cz)+k*r2-bend,np.sqrt(r2)-h
    parts=[(mesh,t,paint)]
    theta=np.arange(32)*np.pi/16
    circ=np.stack((np.cos(theta),np.sin(theta)),axis=-1)
    for u,v,ru,rv,slant,rgb in (
        (-.455,.205,.137,.126,.23,[255,254,255]),
        (-.272,.333,.046,.046,0.,[252,246,255]),
        (.515,-.318,.064,.070,.05,[249,236,255]),
        (.665,-.208,.025,.031,0.,[255,248,255]),
        (-.575,-.343,.024,.083,.56,[239,223,255]),
        (.358,-.665,.025,.106,-.93,[255,244,255])):
        pts=circ*[ru,rv]
        sn,cs=np.sin(slant),np.cos(slant)
        uv=pts@np.array([[cs,sn],[-sn,cs]])+[u,v]
        uv[:,0]*=sign
        pos=uv*axes
        y,limit=lens(cx+pos[:,0],cz+pos[:,1])
        if np.any(limit>-.03):
            continue
        y-=.071
        j=np.arange(1,len(pos)-1)
        parts.append((np.column_stack((cx+pos[:,0],y,cz+pos[:,1])),np.column_stack((j*0,j,j+1)),rgb))
    return parts,lens


def _path(points,n):
    # Smooth the sampled path while keeping the aperture itself unchanged.
    d=np.diff(points,axis=0)
    dist=np.r_[0.,np.cumsum(np.linalg.norm(d,axis=1))]
    sample=np.linspace(0.,dist[-1],n)
    p=np.column_stack([np.interp(sample,dist,v) for v in points.T])
    m=max(2,n//15)
    # Extend with endpoint tangents to avoid rounding the canthi.
    a=np.arange(m)[:,None]+1
    line=np.vstack((p[0]-a[::-1]*(p[1]-p[0]),p,p[-1]+a*(p[-1]-p[-2])))
    weights=np.exp(-.5*(np.arange(-m,m+1)/(.64*m))**2)
    weights/=weights.sum()
    return np.column_stack([np.convolve(v,weights,'valid') for v in line.T])


def _strip(path,offsets,colors,skin,push,direction=1):
    dp=np.gradient(path[:,[0,2]],axis=0)
    tangent=dp/np.maximum(.00001,np.linalg.norm(dp,axis=1)[:,None])
    x=path[:,0:1]-direction*tangent[:,1:2]*offsets
    z=path[:,2:3]+direction*tangent[:,0:1]*offsets
    y=skin.depth(x,z,path[:,1:2])-push
    return np.stack((x,y,z),axis=-1),_grid(*x.shape),colors


def _silk(base,control,tip,width,skin,relief,color):
    # A curved pointed tuft with a narrow root welded visually into the ribbon.
    u=np.linspace(0.,1.,10)[:,None]
    path=(1-u)**2*base+2*u*(1-u)*control+u*u*tip
    offsets=width*(1-u)**1.45*np.array([-.5,.5])
    v,t,c=_strip(path,offsets,color,skin,relief*(1.+.46*u))
    return v.reshape(-1,3)[:-1],np.vstack((t[:-2],[[16,18,17]])),c


def _lashes(q,skin,s,eye_surface):
    # A single uninterrupted ribbon from the inner canthus, round the temple
    # and back. Smooth the outer border but overlap the physical cut edge.
    count=72
    pathparts=[]
    for arc in (q[np.r_[0,25:13:-1]],q[14::-1]):
        d=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(arc,axis=0),axis=1))]
        pathparts.append(np.stack([np.interp(np.linspace(0.,d[-1],count+1),d,v) for v in arc.T],axis=1))
    raw=np.vstack((pathparts[0],pathparts[1][1:]))
    j=np.arange(-6,7)
    f=np.exp(-.5*(j/3.12)**2)
    f/=f.sum()
    ext=np.pad(raw,((6,6),(0,0)),mode="reflect",reflect_type="odd")
    path=np.column_stack([np.convolve(v,f,'valid') for v in ext.T])
    u=np.linspace(0.,2.,len(path))
    dp=np.gradient(path[:,[0,2]],axis=0)
    n=np.column_stack((-dp[:,1],dp[:,0]))/np.maximum(.0001,np.linalg.norm(dp,axis=1)[:,None])
    contact=np.sum(n*(raw-path)[:,(0,2)],axis=1)
    pressure=_smooth(0.,.50,u)**.56*(1.-.69*_smooth(.765,1.045,u))
    w=(.030+3.47*pressure)*s
    tail=_smooth(1.21,1.055,u)
    center=np.exp(-((u-1.53)/.205)**2)
    blend=_smooth(.925,1.05,u)
    lower=(.08+.415*center+.995*tail+.24*_smooth(1.65,1.88,u))*s
    w=w*(1.-blend)+lower*blend
    w*=_smooth(2.01,1.94,u)**.5
    # Roll through the inner lower corner instead of outlining the polygon.
    soft=np.exp(-((u-1.89)/.092)**2)
    outward=np.maximum(w*(.73-.14*blend)+.209*s*soft,contact+.046*s)
    inward=np.minimum(-w*(.27+.14*blend),contact-.042*s)
    # A smooth upper envelope preserves coverage without serrated edges.
    def soften(v):
        excess=np.maximum(np.max(np.lib.stride_tricks.sliding_window_view(
            np.pad(v,(2,2),mode='edge'),5),axis=1)-v,0.)
        return np.maximum(v,np.convolve(np.pad(v+.55*excess,(3,3),mode='edge'),
                                         np.array([1,3,5,6,5,3,1])/24,'valid'))
    outward=soften(outward)
    inward=-soften(-inward)
    amount=np.array([0.,.26,.81,1.])
    dist=inward[:,None]+(outward-inward)[:,None]*amount
    x=path[:,0:1]+n[:,0:1]*dist
    z=path[:,2:3]+n[:,1:2]*dist
    # Turn the outward rows into a sweeping point without a separate base cap.
    wing=np.maximum(0.,1.-np.abs(u*count-(count-4))/6.)**2.2
    x+=s*5.95*wing[:,None]*amount
    z+=s*1.79*wing[:,None]**1.35*amount
    lift=(.16+(.14+.86*pressure[:,None])*np.array([1.14,1.48,1.,.38]))
    lift=lift*(1.-blend[:,None])+blend[:,None]*(.16+.54*tail[:,None])
    surface=skin.depth(x,z,path[:,1:2])
    lens,distance=eye_surface(x,z)
    surface=np.minimum(surface,np.where(distance<.024,lens,np.inf))
    y=surface-s*(lift+1.17*wing[:,None]*amount)
    base=_mix([95,55,60],[34,20,42],_smooth(0.,.37,u))
    base+=np.exp(-((u-.64)/.155)**2)[:,None]*[12,8,11]
    paint=_mix([241,185,169],[154,81,84],center)
    base=_mix(base,paint,_smooth(1.07,1.245,u))
    colors=base[:,None]+np.array([[-6,-3,-2],[0,0,0],[12,7,9],[27,14,11]])*(1.-.66*blend[:,None,None])
    yield np.stack((x,y,z),axis=-1),_grid(*x.shape),colors
    for i,control,tip,width in ((54,[4.4,1.,1.3],[7.1,3.3,4.25],1.57),
                                (47,[3.15,.8,1.92],[5.48,2.1,4.65],1.06)):
        root=path[i]
        yield _silk(root+s*np.array([.25,0.,1.53]),root+s*np.array(control),root+s*np.array(tip),
                    s*width,skin,1.16*s,[46,26,47])
    for index,length in ((27,.94),(22,1.37),(18,1.70)):
        root=path[count+index]
        yield _silk(root,root+[.54*s,0.,-.47*s],root+s*length*np.array([.57,.31,-1.]),
                    s*.365,skin,s*.29,[135,77,83])


def _brow(q,skin,s):
    x0,x1=q[0,0],q[14,0]
    peak=np.max(q[:,2])
    u=np.linspace(0.,1.,49)
    x=x0+(x1-x0)*(-.138+1.107*u)
    arch=(1-u)*u
    z=peak+s*(6.86+arch*(17.35+4.8*u)+.18*u)
    y=np.interp(x,[x0,x1],[q[0,1],q[14,1]])
    width=s*(.025+2.12*(4*arch)**.80*(1.53-1.14*u))
    colors=_mix([180,131,125],[89,60,74],_smooth(0.,.64,u))
    return _strip(np.column_stack((x,y,z)),width[:,None]*np.array([-.5,.025,.5]),
                  colors[:,None]+np.array([[3,0,0],[9,6,7],[43,33,32]]),skin,.168*s)


def _crease(q,skin,s):
    upper=_path(q[np.r_[0,25:13:-1]],61)[8:48]
    u=np.linspace(0.,1.,len(upper))
    arch=4*u*(1-u)
    offset=(2.86+2.24*arch+1.03*u)*s
    width=(.018+.392*arch**.9)*s
    colors=_mix([237,175,155],[146,78,75],arch)
    return _strip(upper,offset[:,None]+width[:,None]*[-.5,.5],np.repeat(colors,2,axis=0),skin,.134*s)


# Silhouette at the inner corner, crown and shoulder. Length and rise at the
# point are measured relative to socket corner 16 in local eye units (mm at 42 mm).
_CUTS = {
    'swept': ((.03,.56,1.42,2.06,2.61,2.92,2.86,2.03,1.04,.41,.04), 10.30,6.25,.46),
    'split': ((.03,1.04,2.42,3.07,3.61,3.85,3.65,3.20,1.95,.68,.04), 8.85,1.70,.73),
    'fan':   ((.03,1.76,3.24,3.95,4.32,4.41,4.06,3.3,2.36,1.03,.04),6.13,1.48,.86),
    'level': ((.03,1.34,2.01,2.51,2.76,2.88,2.76,2.07,1.33,.51,.04), 11.54,1.52,.53),
}


def _curve(p0,p1,p2,p3,t):
    u=t[:,None]
    v=1.-u
    return v**3*p0+3.*v*v*u*p1+3.*v*u*u*p2+u**3*p3


def _locks(mesh,strokes,skin,s,down=False):
    # A lock starts on several successive segments of the actual ribbon edge.
    # Retain a microscopic width at its last cross-section to keep real quads.
    for i,j,dx,dz in strokes:
        anchor=mesh[i:j+1,-1]
        axis=anchor[-1,[0,2]]-anchor[0,[0,2]]
        axis/=np.linalg.norm(axis)
        normal=axis[::-1]*[-1.,1.] * (-1. if down else 1.)
        base=anchor[:,[0,2]]
        middle=.5*(base[0]+base[-1])
        length=s*np.array([dx,dz]) @ axis
        # Every section must lie strictly outside *each* supporting line at
        # the root. This prevents creases when a bowed lid meets a flat lock.
        edge=np.diff(base,axis=0)
        gradient=(edge @ normal)/np.maximum(.002,edge @ axis)
        a=base[:-1]-middle
        floor=np.max(a @ normal+(length-a @ axis)*gradient)+.014*s
        lift=max(s*.18,s*np.array([dx,dz]) @ normal,floor+.12*s)
        initial=max(floor,.23*lift)
        t=np.linspace(.0,.995,8)[:,None,None]
        sweep=(1.-t)*base+t*(middle+length*axis)
        height=initial*t+(lift-initial)*t**2
        x,z=(sweep+height*normal).transpose(2,0,1)
        y=skin.depth(x,z,anchor[:,1])
        y-=s*((.34+.17*t[:,:,0]) if down else (.72+1.4*t[:,:,0]))
        coords=np.stack((x,y,z),axis=-1)
        color=_mix([65,34,52] if down else [39,22,43],
                   [52,29,48] if down else [45,24,43],t[:,:,0])
        color=np.broadcast_to(color,coords.shape)
        yield i,j,coords,color


def _lace(ribbon,strokes,skin,s,down=False):
    # The first row of each lock reuses the edge vertex indices of its ribbon.
    mesh,tri,tint=ribbon
    points=[mesh.reshape(-1,3)]
    colors=[tint.reshape(-1,3)]
    faces=[tri.reshape(-1,6)[:,[0,1,2,5]]]
    offset=len(points[0])
    n=mesh.shape[1]
    for i,j,xyz,rgb in _locks(mesh,strokes,skin,s,down):
        tip=xyz[1:].reshape(-1,3)
        root=np.arange(i,j+1)*n+n-1
        idx=np.concatenate([root,offset+np.arange(len(tip))])
        quad=_grid(*xyz.shape[:2]).reshape(-1,6)[:,[0,5,2,1]]
        faces.append(idx[quad])
        points.append(tip)
        colors.append(rgb[1:].reshape(-1,3))
        offset+=len(tip)
    quad=np.vstack(faces)
    return np.vstack(points),quad[:,[0,3,2,1]] if down else quad,np.vstack(colors)


def _join_ink(items):
    points,faces,colors=zip(*items)
    start=np.cumsum([0]+[len(p) for p in points[:-1]])
    quad=np.vstack([f+k for f,k in zip(faces,start)])
    tri=quad[:,[0,1,2,0,2,3]].reshape(-1,3)
    return dict(v=np.vstack(points),t=tri,rgb=np.vstack(colors).clip(0,255),quads=quad)


def _ink(q,skin,s,lens,settings,*,rails=False):
    """Draw in the local XZ plane, drape every sample over this side's own skin."""
    style=settings['style']
    profile,length,rise,bottom=_CUTS[style]
    weight,stretch,curl,fan,low=np.clip([settings.get(k,0.) for k in
        ('weight','length','angle','fan','lower')],-1.,1.)
    phi=np.arctan2(rise,length)+np.deg2rad(10.*curl)
    length*=1.+.32*stretch
    rise=length*np.tan(phi)
    bottom*=1.+.81*low
    arc=q[np.r_[0,25:9:-1]]
    f=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(arc[:,[0,2]],axis=0),axis=1))]
    origin=f[1]*_smooth(.46,-.10,(q[25,0]-q[0,0])/s)
    corner=f[10]
    u=np.arange(61,dtype=float)
    u=np.where(u<44,u/44.,1.+(u-44)/22.)
    dist=np.where(u<=1.,origin+(corner-origin)*u,corner+(f[-1]-corner)*(u-1.))
    def along(a):
        return np.stack([np.interp(a,f,c) for c in arc.T],axis=-1)
    raw=along(dist)
    before,after=along(np.maximum(origin,dist-3.9*s)),along(dist+3.9*s)
    delta=(after-before)[:,[0,2]]
    n=delta[:,::-1]*[-1.,1.]/np.maximum(1.e-6,np.linalg.norm(delta,axis=1))[:,None]
    mid=raw[:,[0,2]]
    width=s*np.interp(u,[0.,.12,.27,.43,.59,.74,.88,1.,1.23,1.49,1.+16./22.],profile)*(1.+.36*weight)
    smoothing=(before[:,[0,2]]+after[:,[0,2]]-2.*mid)*.18
    smoothing*=(_smooth(0.,.21,u)*_smooth(1.58,1.13,u))[:,None]
    outside=mid+smoothing+.9*n*width[:,None]
    inside=mid+.42*smoothing-n*(.017*s+.10*width[:,None])

    # Both edges meet at a curved, drawn-out point. Its direction is referenced
    # to the physical upper / outer join rather than the horizontal extremum.
    start,stop=35,52
    origin=mid[44]
    tip=origin+s*np.array([length,rise])
    pivot=outside[start].copy()
    tangent=outside[start]-outside[start-2]
    ctrl=pivot+tangent*2.08
    slope=rise/length-.052
    run=length*.45
    upper=tip-s*np.array([run,run*slope])
    outside[start:45]=_curve(pivot,ctrl,upper,tip,np.linspace(0.,1.,45-start))
    lead=outside[stop].copy()
    lower=outside[47]+s*np.array([.45,-.18])
    heel=tip-s*np.array([run,run*(slope+.262)])
    outside[44:stop+1]=_curve(tip,heel,lower,lead,np.linspace(0.,1.,stop-43))
    # The old rounded corner may protrude past the lower cubic.
    clearance=np.sum((outside[45:stop]-mid[45:stop])*n[45:stop],axis=1)
    outside[45:stop,0]+=np.maximum(.73*width[45:stop]-clearance,0.)/np.maximum(.35,n[45:stop,0])
    a=np.array([0.,.53,1.])
    x,z=_mix(inside[:,None],outside[:,None],a).transpose(2,0,1)
    y=skin.depth(x,z,raw[:,1:2])
    depth,edge=lens(x,z)
    y=np.minimum(y,np.where(edge<.021,depth,np.inf))
    body=_smooth(.02,.38,u)*_smooth(1.61,1.06,u)
    sweep=np.maximum(0.,1.-np.abs(np.arange(len(u))-44)/8.)**1.44
    y-=s*(.32+body[:,None]*[.55,1.13,.33]+sweep[:,None]*a*2.06)
    tone=_mix([89,49,65],[35,21,41],_smooth(.0,.28,u))
    tone+=np.exp(-((u[:,None]-.49)/.149)**2)*[14,10,14]
    tint=tone[:,None]+np.array([[-5,-3,-4],[0,0,0],[22,14,18]])
    mesh=np.stack((x,y,z),axis=-1)
    upper=(mesh,_grid(*x.shape),tint)

    # Start and end stations of each root, local outward reach and lift.
    cuts={
        'swept': [(28,33,7.98,2.01)],
        'split': [(33,39,12.80,3.40),(23,27,5.25,2.44)],
        'fan':   [(35,40,9.86,2.15),(27,33,8.70,3.60),(21,24,5.33,2.18)],
        'level': [(29,32,6.14,1.29)],
    }
    strokes=[(i,j,dx*(1.+.21*fan+.10*stretch),dz*(1.+.54*fan)+.57*curl)
             for i,j,dx,dz in cuts[style]]
    if rails:
        # Column coordinates on the true high and low lid chains. The tail
        # turns around their common outer corner without changing topology.
        anchors=np.interp(dist,f,np.r_[np.arange(13)/12.,1.+np.arange(1,5)/14.])
        yield upper,strokes,anchors
    else:yield _lace(upper,strokes,skin,s)

    p=_path(q[4:13],29)
    t=np.linspace(0.,1.,len(p))
    a=bottom*s*(.032+.84*np.sin(np.pi*t)**1.69)
    tone=_mix([179,103,106],[66,38,62],(.81+.17*low)*np.sin(np.pi*t))
    ribbon=_strip(p,a[:,None]*[-.16,.84],np.repeat(tone,2,axis=0),skin,.31*s,-1)
    points={'swept':[(20,22,1.67)],'split':[(15,17,1.48),(20,22,2.20)],
            'fan':[(10,12,1.30),(15,17,1.64),(20,23,2.29)],'level':[(17,19,1.64)]}
    lower=[(i,j,1.14*h*(1.+.39*low),-.74*h*(1.+.73*low)) for i,j,h in points[style]]
    if rails:
        f=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(q[4:13],axis=0),axis=1))]
        yield ribbon,lower,np.interp(np.linspace(0.,f[-1],len(p)),f,np.arange(4,13)/14.)
    else:yield _lace(ribbon,lower,skin,s,True)


def generate(face,rings,lash=None,*,closure=0.):
    """Create a pair of removable eye studies without mutating either input."""
    face=np.asarray(face,dtype=float)
    studio=lash is not None and 'eyes' in lash
    if studio:from . import lash_form
    packet={};covers=[]
    result={'Eyes':[],'Lashes':[],'Brows':[],'Crease':[]}
    for side,sign in enumerate((-1.,1.)):
        flip=np.array([sign,1.,1.])
        q=face[rings[side]]*flip
        skin=_Skin(face[_SKIN[side]]*flip)
        s=np.clip((q[14,0]-q[0,0])/42.,.77,1.22)
        eye,lens=_eye(q,sign)
        if studio:
            key=('left','right')[side]
            editor=lash_form.Eye(q,skin,lens,lash,key,closure)
            packet[key]=editor.build()
            if closure>0.:covers.extend(editor.covers())
            strokes=()
        else:strokes=_lashes(q,skin,s,lens) if lash is None else _ink(q,skin,s,lens,lash)
        groups={'Eyes':eye,'Lashes':strokes,
                'Brows':[_brow(q,skin,s)],'Crease':[_crease(q,skin,s)]}
        for name,items in groups.items():
            for v,t,c in items:
                if name=='Lashes' and lash is not None:
                    result[name].append((v*flip,t if sign>0 else t[:,[0,3,2,1]],c))
                else:
                    result[name].append((v*flip,t if sign>0 else t[:,::-1],c))
    if covers:result['Lids']=[(m['v'],m['t'],m['rgb']) for m in covers]
    return {name:(lash_form.joined(packet) if studio and name=='Lashes' else
                  _join_ink(items) if name=='Lashes' and lash is not None else _join(items))
            for name,items in result.items()}

