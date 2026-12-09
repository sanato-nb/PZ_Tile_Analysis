import sqlite3,json,hashlib,csv,pathlib,collections,shutil
P=pathlib.Path
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def j(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
src=P('v258.sqlite');assert sha(src)=='8c15b558f5477815efdac14bcfe10ec4ab1d9ca2d6e28c159e995c97e0a1dbe1'
c=sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
out=P('auxiliary_furniture');out.mkdir()
tables=['v258_furniture','v258_furniture_tile','v258_held','v258_storage_evidence']
report={'source_revision':'f1f8fdce9824d3634037486def88fa59943a324e','source_sqlite_sha256':sha(src),'tables':{},'files':{}}
with (out/'v258_furniture_rows.jsonl').open('w',encoding='utf-8') as f:
 for t in tables:
  rows=[dict(r) for r in c.execute('select * from '+t+' order by rowid')]
  ds=sorted(hashlib.sha256(j(r).encode()).digest() for r in rows)
  report['tables'][t]={'rows':len(rows),'row_multiset_sha256':hashlib.sha256(b''.join(ds)).hexdigest(),'columns':[x[1] for x in c.execute('pragma table_info('+t+')')]}
  for n,r in enumerate(rows,1):f.write(j({'table':t,'source_row':n,'row':r})+'\n')
assert [report['tables'][t]['rows'] for t in tables]==[2197,14106,34,1855]
for n in ['catalog.csv','held_34.csv','storage_tiles.csv','README.md']:
 p=P('aux_v258/analysis/furniture_b42/current')/n;shutil.copyfile(p,out/n);report['files'][n]={'sha256':sha(p),'bytes':p.stat().st_size}
report['files']['v258_furniture_rows.jsonl']={'sha256':sha(out/'v258_furniture_rows.jsonl')}
(out/'MANIFEST.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print('AUX31',j(report),flush=True)
