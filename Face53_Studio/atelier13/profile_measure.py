# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only orthographic silhouette guides from a committed portrait. Not circumferences, not canonical body sizes."""
import numpy as np
import hashlib

def sample(b,tri,f):
    b=np.asarray(b,dtype=np.float64)
    zmin=float(b[:,2].min());chin=float(f[:,2].min());top=float(f[:,2].max())
    length=chin-zmin
    if not 400.<length<2800. or top-chin<=1:raise ValueError('unexpected model scale')
    v=b[tri]
    # Intersect the actual edges with a horizontal plane. Use both crossings of every straddling triangle.
    lo=v[:,:,2].min(1);hi=v[:,:,2].max(1)
    def cross(frac):
        z=frac*length+zmin
        rows=v[(lo<z)&(hi>=z)]
        if len(rows)<4:return None
        pair=np.roll(rows,1,axis=1)
        take=(rows[:,:,2]<z)!=(pair[:,:,2]<z)
        a=rows[take];d=pair[take]-a
        xy=a[:,:2]+d[:,:2]*((z-a[:,2])/d[:,2])[:,None]
        if not len(xy):return None
        # Whole horizontal spans with extended arms are not valid chest rows.
        if abs(xy[:,0]).max()>.185*length:return None
        return dict(fraction=round(float(frac),5),heightMM=round(float(z-zmin),3),
                    widthMM=round(float(np.ptp(xy[:,0])),3),depthMM=round(float(np.ptp(xy[:,1])),3),
                    frontMM=round(-float(xy[:,1].min()),3),backMM=round(float(xy[:,1].max()),3))
    def scan(a,z,key,sign):
        r=[q for x in np.linspace(a,z,43) if (q:=cross(x))is not None]
        if len(r)<5:raise ValueError('a reliable torso section could not be identified')
        i=max(range(len(r)),key=lambda i:sign*r[i][key])
        return {**r[i],'nearSearchLimit':i in (0,len(r)-1)}
    waist=scan(.705,.816,'widthMM',-1)
    bust=scan(max(.813,waist['fraction']+.018),.925,'frontMM',1)
    hip=scan(.55,.68,'widthMM',1)
    height=top-zmin
    return dict(unit='mm',method='Front X span and side Y span at anatomical search bands. T pose only. Not a circumference.',
            heightMM=round(height,3),headMM=round(top-chin,3),heads=round(height/(top-chin),3),
            bust=bust,waist=waist,hip=hip,
            ratios={k:round(v,4)for k,v in dict(bustToWaist=bust['widthMM']/waist['widthMM'],
                sideDepth=bust['depthMM']/waist['depthMM'],hipToWaist=hip['widthMM']/waist['widthMM'],
                frontProjectionHead=(bust['frontMM']-waist['frontMM'])/(top-chin)).items()},
            frontProjectionMM=round(bust['frontMM']-waist['frontMM'],3),
            guidance='参考 02 的前、侧投影。去掉鞋帽、头发、手臂和衣物。范围端点、极端姿态或肩臂遮挡时，必须回到实际同机位图核对。')
def inspect(portrait,stamp):
    with portrait.lock:
        current=portrait._live(stamp)
        stage=current['stage']
        portrait._check(stage)
        points=stage['path']/'points.npz'
        with points.open('rb')as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=stage['report']['mesh_sha']:raise ValueError('已提交点位与本次报告不匹配。')
        with np.load(points,allow_pickle=False) as raw:
            q=sample(raw['Body'],raw['t_Body'],raw['Face'])
        return dict(stamp=stamp,measurements=q)
