import json,hashlib,pathlib,sqlite3,zipfile,shutil,subprocess,sys,os
P=pathlib.Path
audit=json.loads(P('STEP_3_3_ORIGINAL_ATLAS_AUDIT.json').read_text())
assert audit['file_signature']=='02e9b14248b53cf6f19402434c2ef4d2d56b5437c9dc248c0641805c0d895a14'
assert audit['cell_signature']=='51231f42184bc2fffee853c7b1736f713d55dca9efce1123ee02dcb3f8f3fcd2'
root=P('Windows test 한글 폴더');root.mkdir()
manifest=[];plan={};archive=P('atlas-test.zip')
with sqlite3.connect('v259.sqlite') as c,zipfile.ZipFile(archive,'w',zipfile.ZIP_STORED) as z:
 for path,w,h in c.execute('select png_path,width,height from image_atlases order by png_path'):
  data=(P('original')/path).read_bytes();digest=hashlib.sha256(data).hexdigest();rel='step26/atlas/'+digest+'.png'
  assert rel not in plan.values()
  plan[path]=rel;manifest.append({'asset_path':rel,'sha256':digest,'bytes':len(data),'width':w,'height':h})
  z.writestr('assets/'+rel,data)
assert len(manifest)==406 and sum(r['bytes'] for r in manifest)==370256419
for name,obj in [('STEP_2_6_ATLAS_PATHS.json',plan),('STEP_2_6_ASSET_MANIFEST.json',manifest)]:
 (root/name).write_text(json.dumps(obj),encoding='utf-8')
installer=P('scripts/pz_step26/install_step26_atlases.py').resolve()
def run(*args,ok=True):
 p=subprocess.run([sys.executable,str(installer),'--root',str(root.resolve()),*args],capture_output=True,text=True,encoding='utf-8',errors='replace',env={**os.environ,'PYTHONUTF8':'1'})
 print(p.stdout,p.stderr,flush=True);assert (p.returncode==0)==ok,p.returncode
run('--source-zip',str(archive.resolve()))
run('--verify-only')
run('--source-zip',str(archive.resolve()))
for r in manifest:
 p=root/'assets'/r['asset_path'];assert p.stat().st_size==r['bytes'] and hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==r['sha256']
bad=root/'assets'/manifest[0]['asset_path'];raw=bad.read_bytes();bad.write_bytes(b'bad');run('--verify-only',ok=False);run('--source-zip',str(archive.resolve()),ok=False);assert bad.read_bytes()==b'bad';bad.write_bytes(raw);run('--verify-only')
result={'status':'PASS','os':sys.platform,'original_atlas_audit':audit,'installed_and_verified':406,'unicode_space_path':True,'idempotent':True,'corrupt_asset_rejected':True,'existing_corrupt_file_preserved':True,'installer_sha256':hashlib.file_digest(installer.open('rb'),'sha256').hexdigest(),'private_db_or_visual_assets_used':False,'actual_viewer_windows_tested':False}
P('STEP_3_6_WINDOWS_ATLAS_REPORT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print('WIN36',json.dumps(result),flush=True)
