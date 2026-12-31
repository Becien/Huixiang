"""Semantic bilateral upper/lower rim cage; three interior stations per real arc.

At the ends, existing shared canthal controls govern both arcs. Interior
station values are continuous compact spline influence, not individual source
vertices; positions from registered orbit and current native rest, no target
mesh dependence. Face, lashes and white backing receive identical warp; iris
and highlights remain rigid under these local controls.
"""
import numpy as np
STATIONS=(.25,.50,.75)
IDS=tuple(f'rim.{arc}.{i}.{axis}' for arc in ('upper','lower') for i in (25,50,75) for axis in ('lateral','vertical','depth'))
def _wendland(r):
    r=np.clip(r,0.,1.);return (1-r)**4*(4*r+1)
def extend(q,role,lm,deltas,backing=None):
    from .morph import ramp,_inter
    if role not in ('face','eye','lash'):return
    x,y,z=q.T;ax=abs(x)
    for sg,e in zip((-1,1),lm['eyes']):
        E,A,x0=e['E'],e['A'],e['x0'];t=(ax-x0)/E
        # Inner and outer canthi are topologically shared; lock end influence
        # exactly, smoothly reach full strength in each independent arc.
        end=ramp(t,0,.14)*ramp(t,1,.86)*(sg*x>=0)
        for name in ('upper','lower'):
            arc=e[name];z0=_inter(ax,arc,2);y0=_inter(ax,arc,1)
            # Radiates around the actual curved arc into face and attachment;
            # does not move unrelated cheek/forehead or opposite lid wholesale.
            normal=np.sqrt(((z-z0)/(.90*A))**2+((y-y0)/(.65*E))**2)
            vol=_wendland(normal)*end
            if role=='eye':vol*=backing
            for u in STATIONS:
                w=_wendland(abs(t-u)/.42)*vol;i=int(round(u*100))
                dx=.11*E*w;dy=.12*E*w
                # Explicit conservative vertical station ranges based on the
                # source endpoint QA. Outer lower lid has a narrow fold-prone
                # lining; inner upper lash station similarly receives smaller range.
                vertical_gain=.12 if name=='lower' and i==75 else .15 if name=='upper' and i==25 else .28
                dz=vertical_gain*A*w
                d=deltas[f'rim.{name}.{i}.lateral'];d[:,0]+=sg*dx;d[:,1]+=dx*e['slope']
                deltas[f'rim.{name}.{i}.vertical'][:,2]+=dz
                deltas[f'rim.{name}.{i}.depth'][:,1]+=dy
