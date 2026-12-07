#!/usr/bin/env python3
"""Restore and extract historical evidence; never modify a research DB."""
import base64, collections, gzip, hashlib, json, pathlib, sqlite3, subprocess, sys, tempfile
ROOT=pathlib.Path(__file__).resolve().parents[3]
OUT=ROOT/"encyclopedia/research/D02/v258"
OUT.mkdir(parents=True,exist_ok=True)
def write(name,data):
 (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def qi(s): return '"'+s.replace('"','""')+'"'
def convert(v):
 return {"sqlite_blob_base64":base64.b64encode(v).decode("ascii")} if isinstance(v,bytes) else v
def digest(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for chunk in iter(lambda:f.read(1048576),b""):h.update(chunk)
 return h.hexdigest()
def gzip_rows(name,rows,columns):
 path=OUT/name
 n=0
 with gzip.open(path,"wt",encoding="utf-8",newline="\n") as f:
  for row in rows:
   f.write(json.dumps({k:convert(v) for k,v in zip(columns,row)},ensure_ascii=False,separators=(",",":"))+"\n")
   n+=1
 return {"path":name,"rows":n,"sha256":digest(path),"bytes":path.stat().st_size}
manifest=json.loads((ROOT/"analysis/current/v258/MANIFEST.json").read_text())
with tempfile.TemporaryDirectory() as tmp:
 path=pathlib.Path(tmp)/"v258.sqlite"
 subprocess.run([sys.executable,str(ROOT/"scripts/restore_v258_master.py"),str(path)],check=True)
 assert path.stat().st_size==manifest["sqlite_bytes"] and digest(path)==manifest["sqlite_sha256"]
 db=sqlite3.connect(f"file:{path}?mode=ro",uri=True)
 db.execute("PRAGMA query_only=ON")
 assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
 assert not db.execute("PRAGMA foreign_key_check").fetchone()
 schemas=[]; exports=[]; skipped=[]; profiles={}
 tables=db.execute("SELECT name,type,sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
 # All historical table schemas and counts; export tile-evidence tables retaining original values, no deduplication.
 for name,kind,sql in tables:
  cols=[dict(zip(["cid","name","type","notnull","default","pk"],r)) for r in db.execute("PRAGMA table_info("+qi(name)+")")]
  names=[c["name"] for c in cols]; lower={n.lower():n for n in names}
  count=db.execute("SELECT count(*) FROM "+qi(name)).fetchone()[0]
  schemas.append({"name":name,"type":kind,"rows":count,"columns":cols,"sql":sql})
  if kind!="table" or name.startswith("v258_"):
   skipped.append({"table":name,"reason":"view or furniture-stage table"});continue
  direct=any(x in lower for x in ("source_key","tile_key","tile_id","tile_key_text","key"))
  pair=any(x in lower for x in ("tile_set_name","tileset","tileset_name","tile_set")) and any(x in lower for x in ("local_id","local_tile_id","tile_id"))
  # preserve explicitly identifiable tile records plus semantic/user evidence even if source key requires later join.
  semantic=[n for n in names if any(t in n.lower() for t in ("identity","candidate","material","facing","orientation","part_role","shape","verdict","visual","object_name","sprite_grid","source_key","tile_key"))]
  if not (direct or pair or semantic or name.startswith("v257_")):
   skipped.append({"table":name,"reason":"no recognized tile/semantic column; schema and count preserved"});continue
  nonempty=collections.Counter()
  outfile="table_"+name.encode("utf-8").hex()+".jsonl.gz"
  def rows():
   for row in db.execute("SELECT * FROM "+qi(name)):
    for k,v in zip(names,row):
     if v is not None and v!="":nonempty[k]+=1
    yield row
  rec=gzip_rows(outfile,rows(),names)
  assert rec["rows"]==count
  rec.update(table=name,columns=names,direct_key=direct,tileset_local_pair=pair,semantic_columns=semantic)
  exports.append(rec);profiles[name]=dict(nonempty)
  if len(exports)%25==0:print("EXPORTED",len(exports),name,flush=True)
 # explicit 10,042-key source-property candidate join; retain NULL vs empty values.
 table="v257_v255_join"
 columns=[r[1] for r in db.execute("PRAGMA table_info("+qi(table)+")")]
 joinrows=db.execute("SELECT * FROM "+qi(table)+" ORDER BY source_key").fetchall()
 assert len(joinrows)==10042 and len({r[columns.index("source_key")] for r in joinrows})==10042
 prop_counts={k:sum(r[i] is not None and r[i]!="" for r in joinrows) for i,k in enumerate(columns)}
 joinfile=gzip_rows("v257_key_property_join.jsonl.gz",joinrows,columns)
 status=collections.Counter(r[columns.index("match_status")] for r in joinrows)
 assert status=={"slot_found":10003,"not_found":39}
 checks={k:db.execute("SELECT count(*) FROM "+qi(k)).fetchone()[0] for k in ["v255_latest_preferred_10042","v255_latest_held439","v255_user68_manual_verdict","v240_active_tile_master","v240_excluded_archive_455","v257_source_slot","v257_source_property","v258_furniture","v258_storage_evidence","v258_held"]}
 assert list(checks.values())==[10042,439,68,9587,455,103486,180083,2197,1855,34]
 summary={"unit":"D02","status":"HISTORICAL_DB_EXTRACTED","source_ref":"f1f8fdce9824d3634037486def88fa59943a324e","database_sha256":digest(path),"database_bytes":path.stat().st_size,"integrity":"ok","foreign_key_violations":0,"source_scope":manifest["parent_source_status"],"schema_objects":len(schemas),"physical_tables":sum(s["type"]=="table" for s in schemas),"exported_tables":len(exports),"exported_rows":sum(x["rows"] for x in exports),"skipped_objects":len(skipped),"checks":checks,"join_status":dict(status),"join_nonempty_columns":prop_counts,"join_file":joinfile,"limits":"Original historical rows, repeated snapshots overlap; counts not unique identities. v257 properties come from two Tiles definitions only, not seven B42 definitions. No new visual interpretation, official certification, or engine precedence validation. v258 furniture tables inventoried for E only. Unselected tables require later targeted joins if relevant."}
 write("TABLE_INVENTORY.json",schemas)
 write("EXPORT_INDEX.json",exports)
 write("COLUMN_COVERAGE.json",profiles)
 write("SKIPPED.json",skipped)
 write("SUMMARY.json",summary)
 print("D02 SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
 db.close()
