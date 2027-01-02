"""Run from any cwd. No user workspace/recipes touched. --geometry uses installed Blender+SciPy, a temporary Base, memory-only field sweeps. No export."""
from pathlib import Path
import sys, os, argparse, re, shutil, tempfile, json, hashlib, ast
from types import SimpleNamespace
import reference as doc
import numpy as np
from atelier13 import schema,lower_core as L,lower_fields,rim_core,rim_design
from native53 import state as S,rig_profile as rig,chest_weights
from face53 import common

def require(ok,why):
    if not ok:raise RuntimeError(why)
def rejects(fn):
    try:fn()
    except ValueError:return
    raise RuntimeError('应拒绝的输入未被拒绝')
def static():
    refs=doc.HERE/'references'
    for name,data in [('native',doc.native()),('advanced',doc.advanced()),('ordinary-only',doc.hidden()),('lower',doc.lower())]:
        require((refs/f'{name}.md').read_text(encoding='utf8')=='\n'.join(data)+'\n',name+' 文档与实现不同')
    ids=schema.names()
    for k in ids:
        require(schema.checked({k:0},ids)=={} and schema.checked({k:-1},ids)[k]==-1 and schema.checked({k:1},ids)[k]==1,k)
        rejects(lambda:schema.checked({k:1.01},ids))
    for k in L.NAMES:
        require(L.check({k:0})=={} and L.check({k:1})[k]==1 and L.check({k:-1})[k]==-1,k)
        rejects(lambda:L.check({k:True}))
    from contour12.session import example
    from atelier13 import manual_recipe
    preset=S.default_preset(); fs=S.active_control_specs()
    for f in fs:
        k=f['id']; require(S._read(preset,k)==f['initial'],k)
        for v in (f['min'],f['max']):
            p=S.validate_preset(preset);S._set(p,k,bool(v) if f['toggle'] else v);require(S._read(S.validate_preset(p),k)==v,k)
        rejects(lambda:S._check_field(k,1.1 if f['toggle'] else f['max']+1))
    gates=set(S.disabled_fields(preset))
    require({'CustomizeSkinColorR','CustomizeSkinColorG','CustomizeSkinColorB','CustomizeEyeLeftPattern'}<=gates,'门控')
    for k in ('CustomizeAdjustHeight','CustomizeOddEye','CustomIsSkinColorFree'):S._set(preset,k,True)
    require({'CustomizeHead','CustomizeLoliFace','CustomizeSkinColor'}<=set(S.disabled_fields(preset)),'门控')
    require(np.allclose([chest_weights.multiplier(i) for i in (0,50,150)],[0,1,1.2]),'体积权重')
    require(len(rig.contract()['boneNames'])==89,'89骨');rejects(lambda:rig.selected('human53'))
    from native53 import open_head as opening,rig_names
    info=rig.contract()
    require(info['rigSchema']==rig_names.SCHEMA and info['boneNames'][6:9]==['Spine','Chest','UpperChest'],'Human89 主链')
    require(info['boneNames'][13:16]==['LeftLittle'+t for t in rig_names.PHALANGES] and
            info['boneNames'][27]=='LeftThumbDistal' and info['boneNames'][48]=='RightThumbDistal','手指方向')
    require(len(opening.SEAM)==28 and len(opening.KEEP)==1120 and len(opening.RETAIN)==2130,'开放头面')
    guide=(Path(__file__).resolve().parents[1]/'references/rig.md').read_text('utf8')
    require(all(key in guide for key in (rig_names.SCHEMA,'UpperChest','28','2130','1120','HX_Hairline')),'骨名或导出说明过期')
    b=schema.document(example('Base'),{},ids);en=manual_recipe.pack(b)
    require(b['rigProfile']==en['rigProfile']=='human89','未标记89')
    require(manual_recipe.unpack(en)==b,'封套还原')
    no={k:v for k,v in b.items() if k!='rigProfile'}
    rejects(lambda:schema.unpack(no));rejects(lambda:manual_recipe.unpack({**en,'rigProfile':'human53'}))
    require(manual_recipe.unpack({**en,'recipe':no})==b,'旧89封套')
    from atelier13 import lash_profiles as cuts
    require(set(schema.LASH_PARAMS)=={'weight','length','angle','fan','lower'} and
            set(schema.LASH_STYLES)=={'swept','split','fan','level'}|set(cuts.STYLES),'试戴注册')
    studio=rim_design.catalog()['lashes']['studio']
    require(set(studio['profiles'])==set(cuts.STYLES) and len(cuts.STYLES)==8,'可编辑睫片注册')
    interface=(refs/'interface.md').read_text(encoding='utf8')
    for style in schema.LASH_STYLES:
        require(style in interface,'缺少睫毛说明 '+style)
        g=schema.lash_guide({'style':style})
        require(g==schema.lash_guide(g) and ('eyes' in g)==(style in cuts.STYLES),'睫毛快照 '+style)
    for k in (*cuts.LIMITS,*cuts.TUFT,*cuts.SECTIONS):
        require(k in interface,'缺少控制点或副睫说明 '+k)
    js=(doc.ROOT/'Face53_Studio/atelier13/lower.js').read_text(encoding='utf8')
    groups=re.search(r'const groups=([^\n]+)',js).group(1)
    actual=re.findall("'([a-zA-Z]+)'",groups)
    require(len(actual)==len(set(actual)) and set(actual)==set(L.NAMES),'保眼UI组与实际16项不符')
    for side in ('left','right','both'):
        for k in ('top','inner','bottom','outer'):
            data=rim_design.pair({},side,k,{'length':.8})
            rim_core.paired(data)
            pair=rim_design.controls(data)
            require(all(abs(pair[s][k]['length']-(.8 if side in (s,'both') else 0))<1e-7 for s in ('left','right')),'四边/差值')
    rejects(lambda:rim_core.paired({'rim4.top.length':.7,'rim4diff.top.length':.4}))
    mcp=ast.parse((doc.ROOT/'Face53_Studio/atelier13/tools.py').read_text(encoding='utf8'))
    mcp_names={node.name for node in ast.walk(mcp) if isinstance(node,ast.FunctionDef) and node.name.startswith('huixiang_')}
    mcp_doc=(refs/'operation.md').read_text(encoding='utf8')
    require(len(mcp_names)==18 and all('`'+n+'`' in mcp_doc for n in mcp_names),'MCP路由变化')
    for r in re.findall(r'\]\((references/[^)]+)\)',(doc.HERE/'SKILL.md').read_text(encoding='utf8')):
        require((doc.HERE/r).is_file(),r+' 无效入口链接')
    print('PASS：71原生类型/范围/默认及联动、234高级、16保眼及UI分组、5试戴轴、8可编辑款与4经典款、四边独眼、89身份与文件边界。',flush=True)

def geom(blender, report):
    from atelier13 import native_preview as N
    from atelier13.session import Portrait
    from native53 import materials
    frozen=json.loads((doc.HERE/'references/base-probes.json').read_text(encoding='utf8'))
    out={'units':'mm; raw field, not endpoint commit','native':{},'advanced':{},'lower':{},'lashes':{}}
    # Two fixtures make toggles and gated colors observable even when Base left/right or hues match.
    for f in S.active_control_specs():
        k=f['id'];p=S.default_preset()
        if k=='CustomizeAdjustHeight':S._set(p,'CustomizeHeight',140)  # Base=160 gives identical linked/unlinked face/head.
        if k=='CustomizeEyeLeftPattern' or k=='CustomizeOddEye':S._set(p,'CustomizeOddEye',True);S._set(p,'CustomizeEyeLeftPattern',9)
        if k.startswith('CustomizeSkinColor') and len(k)>len('CustomizeSkinColor') or k=='CustomIsSkinColorFree':
            S._set(p,'CustomIsSkinColorFree',True);S._set(p,'CustomizeSkinColorR',125)
        def at(v):
            q=S.validate_preset(p);S._set(q,k,bool(v) if f['toggle'] else v)
            coords,_=N.evaluate(q);m=materials.material_plan(q)
            # Compare actual appearance inputs, not recorded IDs, source root or hidden values.
            selected=('texture','emission','tint_srgb','shade_srgb','fold_mix')
            signature=(tuple(m['visible']),tuple((name,tuple(str(r[a]) for a in selected)) for name,r in m['materials'].items()))
            return coords,signature
        a,ma=at(f['min']);b,mb=at(f['max'])
        delta=max(float(np.linalg.norm(a[n]-b[n],axis=1).max()) for n in a)
        require(delta>1e-6 or ma!=mb,k+' 没有可观测响应')
        mag,appearance=frozen['native'][k]
        require(abs(delta-mag)<max(.005,mag*.002) and (ma!=mb)==appearance,k+' 原生可观察类型/幅度漂移')
        out['native'][k]={'meshSpanMaxMm':round(delta,5),'appearanceChanges':ma!=mb}
    print('PASS：71/71 原生端点有真实顶点或材质/可见性变化。',flush=True)
    with tempfile.TemporaryDirectory(prefix='hx89-field-probe-') as w:
        sess=Portrait(SimpleNamespace(work=w,blender=blender));v=sess.start('Base');rec=sess._live(v['stamp']);s=rec['seed']
        require(s['report']['cold_read'] and s['report']['bones']==89 and set(s['keys'])==set(schema.names()),'Base实绑与目录不符')
        out['base']={'bones':89,'coldRead':True,'basisSha':s['report']['basis_sha'],'faceSha':s['report']['all_positions_sha']['Face']}
        keys=s['keys'];zero=np.zeros(len(keys));base,_=s['evaluate'](zero)
        for j,k in enumerate(keys):
            values=[]
            for sign in (-1,1):
                x=zero.copy();x[j]=sign*.5;q,_=s['evaluate'](x);delta=q-base
                peak=int(np.argmax(np.linalg.norm(delta,axis=1)));dp=delta[peak]
                require(np.all(np.isfinite(delta)) and np.linalg.norm(dp)>1e-7,k+' 缺失或空场')
                ref=frozen['advanced'][k][(sign+1)//2]
                require(np.allclose(delta[ref[0]],ref[1:],atol=.005,rtol=.01),k+' 高级场的有符号XYZ漂移')
                values.append({'vertex':peak,'dxyzMm':np.round(dp,5).tolist()})
            out['advanced'][k]=values
        # Derive locked rows and lower-face basis on the exact same verified Base.
        field=L.fit_field(rec);lf,lt=field.predict({})
        for k in L.NAMES:
            values=[]
            for sign in (-1,1):
                q,t=field.predict({k:.5*sign});delta=q-lf;d=np.linalg.norm(delta,axis=1)
                require(d.max()>1e-6 and np.array_equal(q[field.lock],lf[field.lock]),k+' 空场或保护点被动')
                ref=frozen['lower'][k][(sign+1)//2]
                require(np.allclose(delta[ref[0]],ref[1:],atol=.005,rtol=.01),k+' 保眼场的有符号XYZ漂移')
                j=int(d.argmax());values.append({'vertex':j,'dxyzMm':np.round(delta[j],5).tolist(),'fangPeakMm':round(float(np.linalg.norm(t-lt,axis=1).max()),5)})
            out['lower'][k]=values
        # Build actual trial geometry, not just catalog presence.
        from atelier13 import trial_bridge
        for k in schema.LASH_PARAMS:
            sets=[]
            for value in (-.5,.5):
                cfg=schema.lash_guide({'style':'split',k:value})
                sets.append(trial_bridge.fitting(s['mesh']['Face'],cfg))
            a,b=sets
            p=a['Study_Lashes'][0];q=b['Study_Lashes'][0]
            require(p.shape==q.shape,k+' 试戴拓扑不同')
            peak=float(np.linalg.norm(p-q,axis=1).max())
            require(abs(peak-frozen['splitLash'][k])<.02 and peak>1e-6,k+' 试戴场幅度漂移')
            for part in ('Study_Eyes','Study_Brows','Study_Crease'):
                require(np.array_equal(a[part][0],b[part][0]),k+' 越过试戴睫片')
            out['lashes'][k]={'splitPeakDiffMm':round(peak,5)}
        print('PASS：新建89骨 Base 并复开；234/234 高级、16/16 保眼逐项正负0.5有非零位移，保眼锁区零漂移；5/5试戴轴只改试戴睫片。',flush=True)
    if report:
        path=Path(report)
        with path.open('x',encoding='utf8') as h:json.dump(out,h,ensure_ascii=False,indent=2)
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--geometry',action='store_true');a.add_argument('--blender',default=os.getenv('BLENDER_BIN') or shutil.which('blender'));a.add_argument('--report',help='可选，写到尚不存在的工作区外文件')
    opt=a.parse_args();static()
    if opt.geometry:
        require(opt.blender and Path(opt.blender).is_file(),'需要Blender')
        geom(opt.blender,opt.report)
if __name__=='__main__':main()
