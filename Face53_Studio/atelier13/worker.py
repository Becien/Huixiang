"""Background Blender entry point. Source, shape and output are local, immutable snapshots."""
import sys,runpy,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
runpy.run_path(str(ROOT/'runtime_source_bootstrap.py'))['install'](ROOT)
sys.path.insert(0,str(ROOT))
import bpy
from atelier13 import schema,engine
def main():
    cmd,file,out=sys.argv[sys.argv.index('--')+1:]
    request=json.loads(Path(file).read_text(encoding='utf8'))
    doc=request['recipe'];ordinary,settings=schema.unpack(doc)
    if schema.solver.sha(bpy.data.filepath)!=request['source_sha']:raise ValueError('来源文件指纹改变。')
    if cmd=='detail':
        from atelier13 import lower_worker
        lower_worker.prepare(doc,request.get('positions'),out)
        print('HUIXIANG_READY detail')
        return
    if cmd=='seed':
        if settings:raise ValueError('基座不能带有未提交参数。')
        engine.bind(ordinary)
    elif cmd=='shape':
        engine.verify_source(ordinary)
        src=bpy.context.scene.get('huixiang_recipe')
        if not src or schema.unpack(json.loads(src))!=(ordinary,{}):raise ValueError('定型需要原始提交基座。')
        if engine.digest(engine.w.obtain()[0])!=request.get('positions'):raise ValueError('基座坐标改变。')
    else:raise ValueError('未知操作。')
    head=engine.Head();report=head.apply(settings,legacy_rim=request.get('legacyRim',False))
    if cmd=='seed' and report['rimConstrained']:
        # The editable basis belongs to the same corrected seed used in shape.
        head=engine.Head()
    engine.save(head,doc,report,out,include_fields=cmd=='seed')
    print('HUIXIANG_READY',cmd)
if __name__=='__main__':main()
