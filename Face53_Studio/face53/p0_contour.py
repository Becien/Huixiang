"""Face53: skull, global anterior layout, jaw contour and nasal root.
All coordinates are metres in the canonical neutral E rest frame.
Independent displacement fields; additive composition and central strain/occlusion
validation are implemented in the main morph solver.
"""
import numpy as np

IDS = (
    "skull.height", "skull.backDepth", "skull.foreheadBulge",
    "face.breadth", "face.height", "jaw.angleHeight", "jaw.cornerRound",
    "jaw.chinWidth", "jaw.chinProjection", "nose.rootDepth",
)
# Existing v0.1 fields whose support is intentionally adjusted here.
OVERRIDES = ("cheek.zygWidth", "cheek.buccalWidth", "cheek.lowerSweep", "jaw.angleWidth", "jaw.chinRadius")


def extend(q, role, lm, deltas, backing=None):
    """Register the ten additional fields and four support refinements.
    Never modify the input q or meshes here; no rebinding or cumulative transforms.
    """
    from .morph import ramp, bell, sm
    q=np.asarray(q, dtype=np.float64)
    for name in IDS:
        deltas[name]=np.zeros_like(q)
    if role not in ("face","oral","eye","lash","brow"):
        return
    W,H,chin,eZ,L=(lm[k] for k in ("W","H","chin","eZ","lower"))
    mouthZ=lm["mouthZ"]; eY=np.mean([e["ymid"] for e in lm["eyes"]])
    x,y,z=q.T; ax=np.abs(x); sg=np.sign(x)
    v=(z-chin)/L; u=ax/W
    browZ=eZ+.265*L; crownZ=chin+H
    # Exact geometric neck anchor. This is a real imported ring, not a z-plane
    # proxy. Upper posterior of jaw and anterior underside blend back into neck.
    nd=np.min(np.linalg.norm(q[:,None,:]-lm["neck"][None,:,:],axis=2),axis=1)
    neck=ramp(nd,.019*W,.18*W)
    nr=np.concatenate([e["points"] for e in lm["eyes"]])
    ed=np.min(np.linalg.norm(q[:,None,:]-nr[None,:,:],axis=2),axis=1)
    eyeprotect=ramp(ed,.009*W,.12*W)
    mouthprotect=ramp(np.sqrt((ax/(.15*W))**2+((z-mouthZ)/(.17*L))**2),.92,1.58)
    lipslocked=ramp(z,mouthZ-.05*L,chin+.06*L)
    # Lateral head edge can remain attached to independent ears. The anterior
    # projection of the ear root is ~Y=-0.014 at eye height in the E template.
    # Lower face below ear insertion has posterior jaw support, not free expansion
    # of the neck. Smoothly increase its support before reaching mandibular corner.
    gate=(.013*W + .17*W*(1-ramp(v,.16,.91)))
    ante=ramp(y,gate,eY+.14*W)
    # Preserve the actual flush ear-root attachment domain (neutral E near points
    # span |X|=64--73mm, Y=-14..+13mm, Z=1535..1566mm). Smooth support falls
    # off well outside it; all unaffected ear meshes remain byte-identical.
    earLock=1-ramp(u,.26,.410)*ramp(y,eY+.035*W,eY+.229*W)*ramp(z,eZ-.79*L,eZ-.27*L)*ramp(z,eZ+.40*L,eZ+.10*L)
    frontMask=neck*ante*earLock
    # Broad face layout MUST carry the full iris/eye, scleral backing and all
    # geometrically attached lashes and brows together. It is distinct from the
    # rim-only orbit width or aperture controls.
    foreheadFade=ramp(z,browZ+.45*L,browZ+.02*L)
    if role in ("face","oral","eye","lash","brow"):
        deltas["face.breadth"][:,0]=.083333333333*x*frontMask*foreheadFade
        # Anchor on neutral brow line. Near chin the endpoint is a 12.6-mm
        # change on E; relative locations of the nose, eyes and mouth are
        # scaled continuously, and the pinned back of skull cannot be stretched.
        t=np.clip((browZ-z)/max(browZ-chin,.05),0,1)
        # Ease the first 15% (brow-to-forehead join) but retain linear mid/lower
        # proportion. No hard derivative at brow line.
        t=t*sm(t/.15)
        deltas["face.height"][:,2]=-.06*H*t*frontMask
    if role!="face":
        return
    # Cranial changes deliberately don't move visible eyebrows/ears/eyes.
    top=np.clip((z-browZ)/(crownZ-browZ),0,1)
    deltas["skull.height"][:,2]=.05*H*top*sm(top/.24)*neck
    deltas["skull.backDepth"][:,1]=.06*W*neck*ramp(y,.09*W,.43*W)*ramp(z,eZ-.41*L,eZ+.16*L)
    cspan=crownZ-browZ
    forehead=(ramp(y,eY+.52*W,eY-.02*W)*bell(z,browZ+.36*cspan,.36*cspan)*ramp(ax,.47*W,.10*W))
    deltas["skull.foreheadBulge"][:,1]=-.03*W*forehead
    # Buccal width should primarily change the external silhouette, including
    # the lateral third of the oral-level section; not just slide a frontal
    # patch of skin. Preserve socket, oral cavity, neck ring, chin and zygoma.
    side=ramp(ax,.09*W,.25*W)
    cheek=neck*eyeprotect*mouthprotect*side*ramp(y,eY+.40*W,eY+.20*W)
    # Hold several true outer orbital support rings, not merely the 26-point
    # opening loop: an oblique ray can otherwise hit a cheek's back-facing
    # temple triangle just before the eye-white surface at narrowed extrema.
    zygLock=ramp(ed,.043*W,.142*W)
    zygSupport=neck*earLock*mouthprotect*side*zygLock*ramp(y,eY+.40*W,eY+.12*W)
    deltas["cheek.zygWidth"][:,0]=sg*.0175*W*zygSupport*bell(v,.78,.34)*ramp(u,.16,.36)
    deltas["cheek.buccalWidth"][:,0]=sg*.0175*W*cheek*bell(z,mouthZ+.085*L,.34*L)*ramp(u,.12,.30)
    deltas["cheek.lowerSweep"][:,0]=sg*.0125*W*cheek*bell(v,.285,.24)*bell(u,.235,.19)*ramp(y,eY+.39*W,eY+.03*W)
    # Gonion is posterior to oral level; the neutral mesh shows no right-angle
    # hinge. A compact C2 volume about the lateral jaw transition affects both
    # its outer surface and the supporting loops, not an isolated hard vertex.
    w=neck*earLock*eyeprotect*mouthprotect*ramp(u,.14,.29)*bell(v,.445,.36)*bell((y-eY)/W,.26,.29)
    deltas["jaw.angleWidth"][:,0]=sg*.020*W*w
    deltas["jaw.angleHeight"][:,2]=.030*H*w
    # Narrower than the gonial size controls. Bevel the posterior/inferior corner
    # into existing adjacent skin by moving inward/up/anterior, leaving the
    # farther lateral and under-chin anchor patches fixed. Negative sharpens.
    fillet=neck*earLock*mouthprotect*ramp(u,.15,.29)*bell(u,.315,.15)*bell(v,.415,.24)*bell((y-eY)/W,.275,.20)
    deltas["jaw.cornerRound"][:,0]=-sg*.009*W*fillet
    deltas["jaw.cornerRound"][:,1]=-.009*W*fillet
    deltas["jaw.cornerRound"][:,2]=.015*W*fillet
    # Width expands the lower chin's lateral support, radius rounds only a
    # short strip near the true bottom without changing its lateral extent.
    chinBase=neck*lipslocked*mouthprotect*ramp(y,eY+.24*W,eY+.055*W)
    deltas["jaw.chinWidth"][:,0]=sg*.0125*W*neck*mouthprotect*ramp(y,eY+.33*W,eY+.095*W)*ramp(u,0,.105)*bell(u,.145,.21)*bell(v,.15,.20)
    deltas["jaw.chinRadius"][:,0]=sg*.009*W*chinBase*bell(u,.090,.105)*bell(v,.07,.115)*ramp(u,0,.05)
    deltas["jaw.chinProjection"][:,1]=-.03*W*chinBase*bell(u,0,.23)*bell(v,.025,.30)
    # Anime nasal root is a small anterior depth contour between inner corners,
    # not nostril generation or overall face projection. Use actual inter-eye
    # bounds; rolloff at orbital boundary guarantees no in-plane socket drift.
    rootz=eZ-.15*L
    root=eyeprotect*bell(z,rootz,.26*L)*bell(u,0,.137)*ramp(y,eY+.20*W,eY-.04*W)
    deltas["nose.rootDepth"][:,1]=-.017*W*root
