#!/usr/bin/env python3
"""E01: preserve furniture source rows, exact links and historical ZIP inventory; no identity merges."""
import collections as C,csv,gzip,hashlib,io,json,pathlib,sqlite3,subprocess,sys,tempfile,zipfile
from PIL import Image
ROOT=pathlib.Path(__file__).resolve().parents[3]; D=ROOT/"encyclopedia/research"; OUT=D/"E01/results"; OUT.mkdir(parents=True,exist_ok=True)
SOURCE="f1f8fdce9824d3634037486def88fa59943a324e"
RWREF="774df7a358e4ae4660ce319e50af4025ee87430f"
RWPATH="rosewood_furniture/2026-11-03/rosewood_original_430.zip"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def gitsha(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def write(name,v):(OUT/name).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def gz(name,rows):
 p=OUT/name;n=0
 with gzip.open(p,"wt",encoding="utf-8",newline="\n") as f:
  for r in rows:f.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n");n+=1
 return {"file":name,"rows":n,"bytes":p.stat().st_size,"sha256":sha(p.read_bytes())}
sources=[]
def csvfile(path,expected,blob):
 raw=(ROOT/path).read_bytes();assert gitsha(raw)==blob
 reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""));a=list(reader)
 assert len(a)==expected and all(None not in r and all(v is not None for v in r.values()) for r in a)
 sources.append({"path":path,"git_blob_sha":blob,"sha256":sha(raw),"rows":len(a),"columns":reader.fieldnames})
 return a
def unique(rows,key):
 d={r[key]:r for r in rows};assert len(d)==len(rows);return d
def tilekeys(s):return [x.strip() for x in s.split("|") if x.strip()]
catalog=csvfile("analysis/furniture_b42/current/catalog.csv",2197,"299248c528a8e1f0fdefda80def10879814d8de3")
storage=csvfile("analysis/furniture_b42/current/storage_tiles.csv",1855,"f6c16faa9b4eb52bd0b5ddaa690cde76964d73cb")
held=csvfile("analysis/furniture_b42/current/held_34.csv",34,"6333830fb92457c1cec3e449a58a1460cfd56776")
wiki=csvfile("pzwiki_furniture/2026-11-03/furniture_1268.csv",1268,"05778f703a3d1fa2efb6d58df14fbf9f43bcdca9")
cross=csvfile("rosewood_furniture/2026-11-03/pzwiki_tmx_8cells_crosscheck.csv",1268,"bedd8a1d5668c4a530add8f7b016ca6f3997f891")
rw=csvfile("rosewood_furniture/2026-11-03/rosewood_furniture_candidates_785.csv",785,"c85985a547400d586237a739983dd6de9f032e6f")
cat=unique(catalog,"후보_ID"); heldmap=unique(held,"후보_ID"); wikiidx=unique(wiki,"목록ID"); crossidx=unique(cross,"목록ID"); rwidx=unique(rw,"목록ID")
assert not set(cat)&set(heldmap) and set(wikiidx)==set(crossidx) and set(rwidx)<=set(wikiidx)
assert all(all(v==crossidx[k][c] for c,v in r.items()) for k,r in wikiidx.items())
assert all(all(v==crossidx[k][c] for c,v in r.items()) for k,r in rwidx.items())
assert set(rwidx)=={r["목록ID"] for r in cross if int(r["발견타일_수"])>0}
index={};manifest=json.loads((ROOT/"analysis/current/v258/MANIFEST.json").read_text())
with tempfile.TemporaryDirectory() as tmp:
 dbpath=pathlib.Path(tmp)/"v258.sqlite"
 subprocess.run([sys.executable,str(ROOT/"scripts/restore_v258_master.py"),str(dbpath)],check=True)
 assert dbpath.stat().st_size==manifest["sqlite_bytes"] and sha(dbpath.read_bytes())==manifest["sqlite_sha256"]
 db=sqlite3.connect(f"file:{dbpath}?mode=ro",uri=True);db.row_factory=sqlite3.Row;db.execute("PRAGMA query_only=ON")
 assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
 for table,count in [("v258_furniture",2197),("v258_furniture_tile",14106),("v258_held",34),("v258_storage_evidence",1855),("v258_tile_furniture",8039)]:
  a=[dict(r) for r in db.execute("SELECT * FROM "+table+" ORDER BY "+("candidate_id" if table not in ("v258_tile_furniture",) else "source_key,candidate_id"))];assert len(a)==count;index[table]=a
 db.close()
exports=[gz(t+".jsonl.gz",a) for t,a in index.items()]
fm=unique(index["v258_furniture"],"candidate_id");hm=unique(index["v258_held"],"candidate_id")
assert set(fm)==set(cat) and set(hm)==set(heldmap)
pairs={(r["candidate_id"],r["tile_id"]):r for r in index["v258_furniture_tile"]}
assert len(pairs)==14106 and set(pairs)=={(k,t) for k,r in cat.items() for t in tilekeys(r["타일_ID"])}
sm={(r["candidate_id"],r["tile_id"]):r for r in index["v258_storage_evidence"]}
assert len(sm)==1855 and set(sm)=={(r["후보_ID"],r["타일_ID"]) for r in storage}
def equiv(a,b):return ("" if a is None else str(a))==b
diff=[]
def compare(kind,k,r,s,mapping):
 for a,b in mapping.items():
  if not equiv(s[a],r[b]):diff.append({"type":kind,"key":k,"db_column":a,"db_value":s[a],"csv_column":b,"csv_value":r[b]})
for k,r in cat.items():compare("catalog",k,r,fm[k],{"category":"분류","display_name":"표시명","registered_name":"등록명","evidence":"확인근거","name_status":"이름상태","storage_status":"저장소판정","direct_types":"직접_유형","direct_capacities":"직접_용량","wiki_capacity":"위키_수납량","review_note":"이미지검수메모"})
for k,r in heldmap.items():compare("held",k,r,hm[k],{"gallery_number":"갤러리번호","registered_name":"등록명","tile_ids":"타일_ID","status":"상태"})
for r in storage:
 k=(r["후보_ID"],r["타일_ID"]);compare("storage",list(k),r,sm[k],{"link_evidence":"연결근거","container_type":"저장소유형","raw_capacity":"원본용량"})
write("CSV_DB_VALUE_DIFFERENCES.json",diff)
# D01 full map comparison by exact key, not physical furniture count.
with (D/"D01/full_scan/target_keys.csv").open(encoding="utf-8",newline="") as f:targets=unique(list(csv.DictReader(f)),"tile_key")
assert len(targets)==62189
with (D/"D04/results/F01_F03_priority_queue.csv").open(encoding="utf-8",newline="") as f:gap=unique(list(csv.DictReader(f)),"source_key")
assert set(gap)==set(targets)
linkstats=C.Counter();oldmatch=C.Counter();mapmatch=C.Counter();defmatch=C.Counter();wmatch=C.Counter();examples={}
def status(n,total):return "ALL" if total and n==total else "PARTIAL" if n else "NONE"
def record(k,r,isheld):
 ts=tilekeys(r["타일_ID"]);links=[];wid=k.removeprefix("WIKI:") if k.startswith("WIKI:") else None
 for t in ts:
  d=targets.get(t);g=gap.get(t);db=pairs.get((k,t));s=sm.get((k,t))
  links.append({"tile_key":t,"v258_link":db,"storage_evidence":s,"D01_exact_key":d is not None,"D01_map_status":d["map_status"] if d else None,"D01_placement_count":int(d["placement_count"]) if d else None,"D01_b42_definition":d["b42_definition"]=="1" if d else None,"D04_png_status":g["png_status"] if g else None,"D04_priority":g["primary_route"] if g else None})
  if not isheld:linkstats["total"]+=1;linkstats["in_d01"]+=d is not None;linkstats["map_found"]+=bool(d and d["map_status"]=="FOUND");linkstats["b42_definition"]+=bool(d and d["b42_definition"]=="1")
 out={"candidate_id":k,"candidate_state":"HISTORICAL_HELD" if isheld else "HISTORICAL_CANDIDATE","catalog_raw":r,"db_raw":hm[k] if isheld else fm[k],"tile_links":links,"wiki_exact_id":wid if wid in wikiidx else None,"wiki_raw":wikiidx.get(wid),"rosewood_8cell_raw":crossidx.get(wid),"rosewood_candidate_785":wid in rwidx,"limits":"Exact original identifier or key links only. Not identity certification, variant/assembly validation, runtime storage test, or furniture count."}
 if not isheld:
  oldmatch[status(sum(bool(x["v258_link"] and x["v258_link"]["source_key"]) for x in links),len(links))]+=1
  mapmatch[status(sum(x["D01_map_status"]=="FOUND" for x in links),len(links))]+=1
  defmatch[status(sum(x["D01_b42_definition"] is True for x in links),len(links))]+=1
  wmatch["exact_wiki_id" if wid in wikiidx else "no_exact_wiki_id"]+=1
 if k in ("WIKI:PZW-0118","WIKI:PZW-0150","WIKI:PZW-0062","WIKI:PZW-0103","WIKI:PZW-0231","WIKI:PZW-0474","WIKI:PZW-0074","WIKI:PZW-0075"):examples[k]=out
 return out
exports.append(gz("furniture_candidate_sources.jsonl.gz",(record(k,r,False) for k,r in sorted(cat.items()))))
exports.append(gz("held_candidate_sources.jsonl.gz",(record(k,r,True) for k,r in sorted(heldmap.items()))))
exports.append(gz("wiki_and_rosewood_8cell_sources.jsonl.gz",({"wiki":r,"rosewood_crosscheck":crossidx[k],"rosewood_candidate":rwidx.get(k)} for k,r in sorted(wikiidx.items()))))
write("EXAMPLES.json",examples)
# Historical archive is immutable and verified by Git blob ID before opening.
archive_status={"status":"NOT_READ"};rwexports=[]
try:
 subprocess.run(["git","fetch","--depth=1","--filter=blob:none","origin",RWREF],cwd=ROOT,check=True)
 raw=subprocess.check_output(["git","show",RWREF+":"+RWPATH],cwd=ROOT)
 assert len(raw)==31378862 and gitsha(raw)=="b8b67906c0a53856d2449e2637b84bc1895c05be"
 entries=[];textfiles=[];csvs=[];jsons=[];png_errors=[];png_count=0;png_sizes=C.Counter()
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
  assert z.testzip() is None
  names=z.namelist();assert len(names)==len(set(names))
  for info in z.infolist():
   if info.is_dir():continue
   name=info.filename;data=z.read(info);e={"path":name,"bytes":len(data),"sha256":sha(data),"crc32":f"{info.CRC:08x}"};entries.append(e)
   if name.lower().endswith(".png"):
    png_count+=1
    try:
     with Image.open(io.BytesIO(data)) as im:e.update(width=im.width,height=im.height,mode=im.mode);png_sizes[f"{im.width}x{im.height}"]+=1;im.verify()
    except Exception as exc:png_errors.append({"path":name,"error":str(exc)})
   elif pathlib.PurePosixPath(name).suffix.lower() in {".csv",".json",".jsonl",".md",".txt",".html",".htm",".tsv"}:
    try:s=data.decode("utf-8-sig")
    except UnicodeDecodeError:e["text_decode"]="UNSUPPORTED_UTF8";continue
    textfiles.append({"path":name,"text":s})
    if name.lower().endswith(".csv"):
     reader=csv.DictReader(io.StringIO(s,newline=""));a=list(reader);csvs.append({"path":name,"rows":len(a),"columns":reader.fieldnames,"width_errors":sum(None in r or any(v is None for v in r.values()) for r in a),"examples":a[:2]})
    elif name.lower().endswith(".json"):
     try:
      a=json.loads(s);jsons.append({"path":name,"type":type(a).__name__,"length":len(a) if isinstance(a,(dict,list)) else None,"keys":list(a)[:25] if isinstance(a,dict) else None,"sample":a[:1] if isinstance(a,list) else None})
     except Exception as exc:jsons.append({"path":name,"error":str(exc)})
  rwexports.append(gz("rosewood_archive_member_inventory.jsonl.gz",entries))
  rwexports.append(gz("rosewood_archive_text_sources.jsonl.gz",textfiles))
  write("ROSEWOOD_ARCHIVE_TABLES.json",{"csv":csvs,"json":jsons})
  archive_status={"status":"READ_AND_INVENTORIED","commit":RWREF,"path":RWPATH,"git_blob_sha":gitsha(raw),"sha256":sha(raw),"bytes":len(raw),"crc":"PASS","members":len(entries),"png_files":png_count,"png_verification_errors":png_errors,"text_files":len(textfiles),"csv_tables":[{k:v for k,v in c.items() if k!="examples"} for c in csvs],"png_dimensions":dict(png_sizes),"limits":"Archive bytes and PNG file structure inspected; no new visual interpretation or automatic RW identity merge. Member names retained; PNG bytes not duplicated."}
except Exception as exc:
 archive_status={"status":"PARTIAL_OR_BLOCKED","error":str(exc),"commit":RWREF,"path":RWPATH}
write("ROSEWOOD_ARCHIVE_SUMMARY.json",archive_status)
summary={"unit":"E01","status":"PARTIAL" if archive_status["status"]!="READ_AND_INVENTORIED" else "SOURCE_EXTRACTION_COMPLETE_PENDING_ARCHIVE_SEMANTIC_JOIN","source_ref":SOURCE,"database_sha256":manifest["sqlite_sha256"],"database_integrity":"ok","source_files":sources,"candidate_rows":len(cat),"held_rows":len(heldmap),"categories":dict(C.Counter(r["분류"] for r in catalog)),"storage_status":dict(C.Counter(r["저장소판정"] for r in catalog)),"historical_evidence":dict(C.Counter(r["확인근거"] for r in catalog)),"storage_link_evidence":dict(C.Counter(r["연결근거"] for r in storage)),"db_csv_value_differences":len(diff),"candidate_tile_pairs":len(pairs),"candidate_distinct_tile_keys":len({t for _,t in pairs}),"matched_v255_links":sum(bool(r["source_key"]) for r in pairs.values()),"matched_v255_unique_keys":len({r["source_key"] for r in pairs.values() if r["source_key"]}),"candidate_v255_match":dict(oldmatch),"candidate_full_map_match":dict(mapmatch),"candidate_b42_definition_match":dict(defmatch),"candidate_exact_wiki_id":dict(wmatch),"link_counts":dict(linkstats),"wiki_rows":len(wikiidx),"rosewood_8cell_rows":len(crossidx),"rosewood_785_rows":len(rwidx),"rosewood_status_counts":dict(C.Counter(r["TMX대조상태"] for r in cross)),"rosewood_archive":archive_status,"exports":exports+rwexports,"new_identity_certifications":0,"limits":"Historical candidate units, not distinct furniture objects; exact ID/key links only. No semantic merges, no new image identity verification. Archive table-specific semantic links need explicit schema check."}
write("SUMMARY.json",summary)
print("E01 SUMMARY",json.dumps({k:v for k,v in summary.items() if k not in ("exports","source_files","categories","rosewood_archive")},ensure_ascii=False),flush=True)
print("ROSEWOOD ARCHIVE",json.dumps(archive_status,ensure_ascii=False),flush=True)
