"""General local canthal controls and midface height, registered from source geometry only.

No target locations or meshes are used to define these fields. All are signed
C2 spatial fields over the true indexed head and attachment mesh, evaluated
absolutely from the persisted native rest. A prototype; independent public
parameter fitting and the standard triangle/eye coverage guard must pass.
"""
import numpy as np
IDS=('midface.eyeBandHeight','orbit.innerCanthusX','orbit.outerCanthusX','orbit.innerCanthusZ','orbit.outerCanthusZ','orbit.innerCanthusDepth','orbit.outerCanthusDepth','lid.upperHeight','lid.lowerHeight','lid.lowerPeakU','lid.upperDepth','lid.lowerDepth')
def extend(q,role,lm,deltas,backing=None):
    from .morph import ramp,bell,sm,_inter
    W,H,L=lm['W'],lm['H'],lm['lower'];x,y,z=q.T;ax=np.abs(x)
    if role not in ('face','eye','lash','brow'):return
    # Entire eye band + supraorbital attachments move together; central nose,
    # mouth, lower jaw and neck stay locked. C2 ramps to cheeks/temples/crown.
    e0,e1=lm['eyes'];bot=min(e['lower'][:,2].min() for e in lm['eyes']);top=max(e['upper'][:,2].max() for e in lm['eyes']);E=(e0['E']+e1['E'])/2
    brow_top=max(p['neutral'][:,2].max() for p in lm['_p0_brow'].values())
    eY=(e0['ymid']+e1['ymid'])/2; x0=min(e0['x0'],e1['x0'])
    if role=='face':
        band=ramp(ax,.18*x0,.92*x0)*ramp(z,lm['mouthZ']+.08*L,bot-.10*L)*ramp(z,lm['chin']+H-.035*L,brow_top+.10*L)*ramp(y,eY+.52*W,eY+.12*W)
    else:
        band=np.ones(len(q))
    deltas['midface.eyeBandHeight'][:,2]+=.055*H*band
    if role=='brow':return
    for side,e in zip((-1,1),lm['eyes']):
        E,A=e['E'],e['A'];p=e['points'];inner=p[np.argmin(abs(p[:,0]))];outer=p[np.argmax(abs(p[:,0]))]
        # Canthal field smoothly surrounds each actual endpoint. Scale support
        # with socket width and height, not vertex-index distance. Avoid moving
        # opposite canthus and preserve central detail at reduced weight.
        for tag,c in [('inner',inner),('outer',outer)]:
            rr=np.sqrt(((ax-abs(c[0]))/(.55*E))**2+((z-c[2])/(.95*A))**2+((y-c[1])/(.62*E))**2)
            w=(1-sm(rr))*(side*x>=0)
            if role=='eye':w*=backing
            deltas[f'orbit.{tag}CanthusX'][:,0]+=side*.18*E*w
            deltas[f'orbit.{tag}CanthusX'][:,1]+=.18*E*e['slope']*w
            deltas[f'orbit.{tag}CanthusZ'][:,2]+=.30*A*w
            deltas[f'orbit.{tag}CanthusDepth'][:,1]+=.14*E*w

        # Arc-specific height/shape controls; same mapped eyelid/lining/lash
        # fields, backing only (no painted iris deformation). Both endpoints
        # stay fixed, and each lid support decays away from its own curve.
        t=(ax-e['x0'])/E;tc=np.clip(t,0,1);up=_inter(ax,e['upper'],2);low=_inter(ax,e['lower'],2);yc=(_inter(ax,e['upper'],1)+_inter(ax,e['lower'],1))/2
        horizontal=np.sin(np.pi*tc)**2
        depth=ramp(abs(y-yc),.80*E,.20*E);sides=(side*x>=0)
        upper=horizontal*ramp(abs(z-up),.90*A,.08*A)*depth*sides
        lower=horizontal*ramp(abs(z-low),.90*A,.08*A)*depth*sides
        if role=='eye':upper*=backing;lower*=backing
        deltas['lid.upperHeight'][:,2]+=.50*A*upper
        deltas['lid.lowerHeight'][:,2]+=.50*A*lower
        dx=.18*E*lower;deltas['lid.lowerPeakU'][:,0]+=side*dx;deltas['lid.lowerPeakU'][:,1]+=dx*e['slope']
        deltas['lid.upperDepth'][:,1]+=.14*E*upper
        deltas['lid.lowerDepth'][:,1]+=.14*E*lower
