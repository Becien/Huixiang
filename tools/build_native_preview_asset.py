"""Build the lightweight CPU preview cache from the authorized exact original FBX.
Run: blender -b --factory-startup -t 2 --python-exit-code 3 -P tools/build_native_preview_asset.py -- OUT.npz
No original assets, scene, or workspace are modified.
"""
from pathlib import Path
import sys, json, runpy
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio'
runpy.run_path(str(ROOT/'runtime_source_bootstrap.py'))['install'](ROOT)
sys.path.insert(0,str(ROOT))
import numpy as np
from native53.geometry import load_source
def main():
    s=load_source(surface_revision='legacy')
    arrays={k:s[k] for k in ('bind_world','bind_local','bind_inv','parent_indices')}
    arrays.update(rig_data_sha=np.asarray(s['rig_data_sha256']),bone_lengths=np.asarray(s['bone_lengths']),bone_deform=np.asarray(s['bone_deform']))
    arrays['bone_names']=np.asarray(s['bone_names'])
    arrays['source_sha']=np.asarray(s['source_sha256'])
    arrays['profile_sha']=np.asarray(s['source_profile_sha256'])
    for n,m in s['meshes'].items():
        for k in ('rest','triangles','triangle_material','bone_indices','bone_weights','object_matrix'):
            arrays[n+'__'+k]=m[k]
        arrays[n+'__materials']=np.asarray(m['materials'])
        for k,d in m['deltas'].items():arrays[n+'__'+k]=d
    p=Path(sys.argv[sys.argv.index('--')+1]);p.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(p,**arrays)
    print('preview cache',p,p.stat().st_size)
if __name__=='__main__':main()
