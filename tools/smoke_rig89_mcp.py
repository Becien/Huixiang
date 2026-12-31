"""Real MCP same-recipe acceptance. Set BLENDER_BIN if needed.
python -B -s -X utf8 tools/smoke_rig89_mcp.py APP_ROOT NEW_OUTPUT
Creates only a new isolated output and work directory; never touches old jobs.
"""
from pathlib import Path
import subprocess,sys,os,json,time,threading,concurrent.futures
root=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=False)
class MCP:
    def __init__(self,profile):
        self.pname=profile
        work=out/profile;work.mkdir()
        env=os.environ.copy();env.update(WHOLE53_WORK=str(work/'work'),HUIXIANG_EXPORT_ROOT=str(work/'export'),OPENBLAS_NUM_THREADS='2',OMP_NUM_THREADS='2',PYTHONUTF8='1')
        if profile=='human53':env['HUIXIANG_RIG_PROFILE']='human53'
        else:env.pop('HUIXIANG_RIG_PROFILE',None)  # test real default 89
        self.log=(work/'stderr.txt').open('w',encoding='utf8')
        self.p=subprocess.Popen([sys.executable,'-B','-s','-X','utf8',str(root/'start.py'),'mcp'],cwd=str(root),env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,text=True,encoding='utf8')
        self.id=0
        self.call('initialize',{'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'rig89-regression','version':'1'}})
        self.notify('notifications/initialized',{})
        print(profile,'tools',len(self.call('tools/list',{})['tools']),flush=True)
    def notify(self,method,params):
        self.p.stdin.write(json.dumps(dict(jsonrpc='2.0',method=method,params=params))+'\n');self.p.stdin.flush()
    def call(self,method,params):
        self.id+=1;self.p.stdin.write(json.dumps(dict(jsonrpc='2.0',id=self.id,method=method,params=params),ensure_ascii=False)+'\n');self.p.stdin.flush()
        for line in self.p.stdout:
            try:r=json.loads(line)
            except ValueError:print('nonjson',line[:300],flush=True);continue
            if r.get('id')!=self.id:continue
            if 'error' in r:raise RuntimeError(r['error'])
            return r['result']
        raise RuntimeError(self.pname+' process ended')
    def tool(self,tool,args):
        t=time.time();r=self.call('tools/call',{'name':tool,'arguments':args})
        if r.get('isError'):raise RuntimeError((self.pname,tool,r))
        data=r.get('structuredContent')
        if data is None:data=json.loads(r['content'][0]['text'])
        if 'result' in data and len(data)==1:data=data['result']
        print(self.pname,tool,'sec',round(time.time()-t,1),'bones',data.get('bones',data.get('health',{}).get('bones')),'stamp',data.get('stamp'),flush=True)
        return data
    def close(self):
        self.p.stdin.close()
        try:self.p.wait(timeout=15)
        except subprocess.TimeoutExpired:self.p.terminate()
        self.log.close()
m53=MCP('human53')
try:
    # A real legacy Base recipe with NO new rig namespace. The Blender
    # verification script additionally exercises combined slider min/max.
    q=m53.tool('huixiang_start',{'source':'Base'})
    print('old recipe ready',flush=True)
    if '--chest' in sys.argv[3:]:
        cat=m53.tool('huixiang_catalog',{})
        assert len(cat['nativeControls'])==67 and not any(c['id'].startswith('ChestPose.') for c in cat['nativeControls'])
        try:m53.tool('huixiang_apply',{'stamp':q['stamp'],'values':{},'native':{'ChestPose.Angle':100}});raise AssertionError('53 accepted chest bone control')
        except RuntimeError as e:assert '旧53骨' in str(e)

    (out/'legacy_fixture.hx.json').write_text(json.dumps(q['recipe'],ensure_ascii=False,indent=2),encoding='utf8')
    def newer():
        m=MCP('human89')
        try:
            s=m.tool('huixiang_import',{'recipe':q['recipe']})
            assert s['health']['bones']==89
            assert s['recipe']==q['recipe']
            r=m.tool('huixiang_export',{'stamp':s['stamp'],'purpose':'exact','name':'Fixture'})
            assert r['bones']==89 and r['verified']
            (out/'human89_receipt.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
            print('PASS human89',r['folder'],flush=True)
            if '--chest' in sys.argv[3:]:
                axes={'ChestPose.Angle':77,'ChestPose.Spacing':83,'ChestPose.Horizontal':63,'ChestPose.Vertical':55}
                catalog=m.tool('huixiang_catalog',{});keys={c['id']:c for c in catalog['nativeControls']}
                assert all(k in keys for k in axes) and not any(k in keys for k in ('Bust.Height','Bust.Spacing','Bust.Upper','Bust.Breadth','CustomizeSuperBoobs','CustomizeHyperBoobs'))
                s=m.tool('huixiang_apply',{'stamp':s['stamp'],'values':{},'native':axes})
                assert all(s['native'][k]==v for k,v in axes.items())
                assert s['health']['chestPose']['gain']>0
                posed=m.tool('huixiang_export',{'stamp':s['stamp'],'purpose':'exact','name':'PoseFixture'})
                assert posed['bones']==89 and posed['verified']
                (out/'human89_chest_receipt.json').write_text(json.dumps(posed,ensure_ascii=False,indent=2),encoding='utf8')
                print('PASS human89 new pose',posed['folder'],flush=True)
                if '--weights' in sys.argv[3:]:
                    for volume,width in ((0,100),(150,100)):
                        # Restore neutral chest pose for exact source-shape and
                        # volume-weight tests, with new width enabled.
                        vals={k:50 for k in axes};vals.update(CustomizeBoobs=volume,**{'Bust.OuterWidth':width})
                        s=m.tool('huixiang_apply',{'stamp':s['stamp'],'values':{},'native':vals})
                        chk=s['health']['chestWeights'];assert chk['volume']==volume
                        name='Weight'+str(volume);res=m.tool('huixiang_export',{'stamp':s['stamp'],'purpose':'exact','name':name})
                        assert res['bones']==89 and res['verified']
                        (out/(name+'_receipt.json')).write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf8')
                        print('PASS human89 volume weight',volume,res['folder'],flush=True)

        finally:m.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        f=pool.submit(newer)
        r=m53.tool('huixiang_export',{'stamp':q['stamp'],'purpose':'exact','name':'Fixture'})
        assert r['bones']==53 and r['verified']
        (out/'human53_receipt.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
        print('PASS human53',r['folder'],flush=True)
        f.result()
finally:m53.close()
