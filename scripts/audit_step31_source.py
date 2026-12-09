import sqlite3,json,hashlib,base64,csv,zipfile,pathlib,collections,sys
P=pathlib.Path
def j(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sig(rows):
 a=sorted(hashlib.sha256(j(r).encode()).digest() for r in rows);return [len(a),hashlib.sha256(b''.join(a)).hexdigest()]
def dbzip(p,expected,dest):
 with zipfile.ZipFile(p) as z:
  n,=[n for n in z.namelist() if n.endswith('.sqlite')];dest.write_bytes(z.read(n))
 assert sha(dest)==expected
 return connect(dest)
def connect(p):
 c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c
def rows(c,t):
 for r in c.execute('select * from "'+t+'"'):
  yield {k:({'__sqlite_blob_base64__':base64.b64encode(v).decode('ascii')} if isinstance(v,bytes) else v) for k,v in dict(r).items()}
def tables(c):return [r[0] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
v=dbzip(P('analysis/current/v259/PZ_v259_full_SQLite.zip'),'dd3bbf980e92734369456aa0c7226825e940acc6d29156c8c5ab443a40e1408a',P('v259.sqlite'))
a={t:sig(rows(v,t)) for t in ['source_files','source_tilesets','source_slots','source_attributes','image_atlases']}
a['image_cells']=sig({k:v for k,v in r.items() if not k.startswith('v255_')} for r in rows(v,'image_cells'))
a['tile_keys']=sig({'source_key':r[0]+'/'+str(r[1])} for r in v.execute('select distinct name,local_id from source_slots'))
h=connect(P('v255.sqlite'));assert sha(P('v255.sqlite'))=='25df5bcd9ef1f332bc1178ae711ec09f43e070bbf8cc3c33b4e822a0a1766791'
b={t:sig(rows(h,t)) for t in tables(h) if t not in ('v10_placement','v46__placements')}
b['__deferred_placement_counts']={t:h.execute('select count(*) from '+t).fetchone()[0] for t in ('v10_placement','v46__placements')}
for t,p in [('__master_csv','review/v255_latest_integrated_10042_2026-10-30/MASTER_ALL_10042_LATEST_PREFERRED.csv'),('v238_modern_master_with_manual','review/v238_integrated_master_2026-10-29/MASTER_NEW_A_BC_ALL_4633_WITH_MANUAL.csv')]:
 with open(p,encoding='utf-8-sig',newline='') as f:b[t]=sig(csv.DictReader(f))
w=dbzip(P('furniture_v39/analysis/furniture_full_b42/2026-11-06/registry_map_v39/B42_FURNITURE_V39.zip'),'28c11048ea4d6b2c47dd0eb807b20aaac3fad4c856c2a5a640332b1faf5eaab7',P('v39.sqlite'))
d={t:sig(rows(w,t)) for t in tables(w)}
aux=connect(P('v258.sqlite'));assert sha(P('v258.sqlite'))=='8c15b558f5477815efdac14bcfe10ec4ab1d9ca2d6e28c159e995c97e0a1dbe1'
extra={t:[aux.execute('select count(*) from "'+t+'"').fetchone()[0],[r[1] for r in aux.execute('pragma table_info("'+t+'")')]] for t in tables(aux) if t not in tables(h)}
out={'v259':a,'v255':b,'v39':d,'v258_extra_inventory':extra}
P('source_audit31.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
for name,data in out.items():
 print('SOURCE31',name,j(data),flush=True)
