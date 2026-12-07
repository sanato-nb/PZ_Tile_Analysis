#!/usr/bin/env python3
"""D04: auditable gap inventory, not semantic completion or game asset certification."""
import base64,collections as C,csv,gzip,hashlib,io,json,pathlib,zlib
from PIL import Image
ROOT=pathlib.Path(__file__).resolve().parents[3]; D=ROOT/"encyclopedia/research"; OUT=D/"D04/results"; OUT.mkdir(parents=True,exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding="utf-8"))
def write(name,v):(OUT/name).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
inv=load(D/"D01/source_inventory.json"); idx=load(D/"D03/results/SHARDS.json"); sc=load(D/"D04/v31_scope_index.json")
keys=sorted(f"{n}/{i}" for n,ids in load(D/"D01/v31_key_crosswalk.json")["keys_by_tileset"].items() for i in ids)
assert len(keys)==len(set(keys))==33600
assert hashlib.sha256("".join(k+"\n" for k in keys).encode()).hexdigest()==sc["key_sha256"]
codes=zlib.decompress(base64.b64decode(sc["data"]));assert len(codes)==len(keys)
assert [codes.count(i) for i in range(len(sc["scopes"]))]==sc["counts"]
v31=dict(zip(keys,(sc["scopes"][i] for i in codes)))
# Source PNG hash and alpha scan; only normal 2x 128x256 crops with matching recorded columns.
byname=C.defaultdict(list); grids=C.defaultdict(set); png_audit=[]; pixel={}
for f in inv["sources"]:
 for s in f["sets"]:grids[s["name"]].add((s["w"],s["h"]))
for f in inv["png"]:byname[f["name"]].append(f)
for f in inv["png"]:
 p=ROOT/f["path"]; raw=p.read_bytes()
 assert len(raw)==f["bytes"] and hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==f["sha"]
 im=Image.open(io.BytesIO(raw));im.load(); w,h=im.size;n=f["name"];gs=grids[n]
 a={"path":f["path"],"blob_sha":f["sha"],"width":w,"height":h,"mode":im.mode,"grids":[list(x) for x in sorted(gs)],"alpha_scan":"NOT_APPLICABLE_TO_SAFE_NORMAL_GRID"}
 # Conservative: identical name, single source PNG, explicit alpha/transparency, normal exact 2x columns,
 # rows equal at least one definition grid (not guessed crop offsets), no jumbo names.
 if (len(byname[n])==1 and f["path"].startswith("Tiles/2x/") and "jumbo" not in n.lower() and w%128==0 and h%256==0 and (w//128,h//256) in gs and all(g[0]==w//128 for g in gs) and ("A" in im.getbands() or "transparency" in im.info)):
  alpha=im.convert("RGBA").getchannel("A"); cols=w//128; rs=h//256; statuses=[]
  for i in range(cols*rs):
   x=i%cols*128;y=i//cols*256
   statuses.append("NONEMPTY_ALPHA_CANDIDATE" if alpha.crop((x,y,x+128,y+256)).getbbox() else "TRANSPARENT_ALPHA_CANDIDATE")
  pixel[n]=(f["path"],cols,rs,statuses)
  a.update(alpha_scan="NORMAL_GRID_ALPHA_CHECK",slots=len(statuses),nonempty=statuses.count("NONEMPTY_ALPHA_CANDIDATE"),transparent=statuses.count("TRANSPARENT_ALPHA_CANDIDATE"))
 png_audit.append(a);im.close()
assert len(png_audit)==406
FIELDS=[f"T{i:02}" for i in range(1,18)]
names=["기본 정보","명칭 및 정체","분류","원본 이미지","외형","색상","재질","표면","방향","부품 역할","연결 관계","변형","원본 속성","배치","기능","관련 가구 및 식별 특징","근거 및 판정"]
# These are provisional group-level assessment codes, not final C04 conformance.
# P=partial evidence, N=not reviewed at needed specificity, U=checked limited source absent/indeterminate, A=answered within stated scope.
histmap={"T02":"T02_identity_candidate","T03":"T03_category_candidate","T05":"T05_visible_features","T06":"T06_color_description","T07":"T07_material_candidate","T08":"T08_surface_description","T09":"T09_orientation_candidate","T10":"T10_part_role_candidate","T11":"T11_relationship_candidate"}
rawmap={"T02":["CustomName","GroupName"],"T07":["Material","Material2","Material3","MaterialType","FloorMaterial","SeatMaterial"],"T09":["Facing","SlopedSurfaceDirection"],"T11":["SpriteGridPos","CornerNorthWall","CornerWestWall","DoubleDoor","GarageDoor"],"T12":["SnowTile","BurntTile","SmashedTileOffset","GlassRemovedOffset","OpenTileOffset","DamagedSprite","StackReplaceTileOffset"],"T15":["IsoType","container","ContainerCapacity","Surface","BedType","IsMoveAble","IsTable","GenericCraftingSurface","solid","solidtrans","BlocksPlacement","wall","WallN","WallW","WallSE","waterPiped","LightRadius","doorN","doorW"]}
stats={s:{g:C.Counter() for g in FIELDS} for s in ["all","map_used","not_found"]}; routes=C.Counter();matrix=C.Counter();scope_counts=C.Counter();seen=set();examples={};reason_counts=C.Counter(); review_flags=C.Counter(); map_counts=C.Counter()
def process(r,shard,lineno):
 k=r["source_key"];assert k not in seen;seen.add(k);name,id=k.rsplit("/",1);id=int(id);slots=r["raw_definition_slots"];canonical=[x for x in slots if x["source"].startswith("tiledef/")];props={p for x in canonical for p in x["properties"]}; nonempty={p for x in canonical for p,v in x["properties"].items() if v!=""}
 hist=r["historical_field_candidates"];scope=v31.get(k,"NO_V31_RECORD");scope_counts[scope]+=1
 mapstat=r["map_scope"]["status"];assert mapstat in ("FOUND","NOT_FOUND_IN_SCANNED_SCOPE");used=mapstat=="FOUND";map_counts[mapstat]+=1
 pstat="NO_NAMED_PNG" if not r["named_png"] else "NAMED_PNG_UNRESOLVED_GRID";locator=None
 if name in pixel:
  path,c,rs,st=pixel[name]
  if id<len(st):pstat=st[id];locator={"path":path,"crop_xywh":[id%c*128,id//c*256,128,256]}
  else:pstat="OUTSIDE_MATCHED_PNG_GRID"
 states={g:"N" for g in FIELDS};why={g:"No dedicated reviewed field in D03; applicability not established." for g in FIELDS}
 def setg(g,s,reason):states[g]=s;why[g]=reason
 setg("T01","P","Exact comparison key; build/namespace not resolved.")
 for g,h in histmap.items():
  if hist.get(h):setg(g,"P","Historical candidate text exists; quality and meaning not fully adjudicated.")
 for g,ps in rawmap.items():
  matches=sorted(props&set(ps))
  if matches:setg(g,"P",("Historical candidate and " if states[g]=="P" else "")+"B42 raw fields: "+",".join(matches)+"; not runtime, material or semantic confirmation.")
 setg("T04","P" if r["named_png"] or scope!="NO_V31_RECORD" or (r["latest_v255"] or {}).get("fields",{}).get("T04") else "U","PNG evidence scope: "+pstat+"; v31 scope: "+scope+"; no new semantic inspection.")
 setg("T13","P" if slots else "U","Source-specific slots and properties (including empty values) retained." if slots else "No matching definition in 9 inspected files.")
 setg("T14","A","Complete 4914 TMX tile-layer scope: "+mapstat+"; not whole game/TBX/object GIDs.")
 setg("T17","P","Provenance and unresolved limits retained; no final certification.")
 # Lack of explicit color/surface/identity-feature fields is not proof absent in free-text description.
 flags=[]
 if r["raw_disagreement_fields"]:flags.append("B42_EXPLICIT_PROPERTY_DISAGREEMENT")
 if r["all_sources_disagreement_fields"]:flags.append("ALL_SOURCE_EXPLICIT_PROPERTY_DISAGREEMENT")
 if r["multiple_historical_wordings"]:flags.append("HISTORICAL_WORDING_REVIEW")
 prior=(r["latest_v255"] or {}).get("fields",{}).get("T17",{})
 if prior.get("active_flag")=="0":flags.append("HISTORICAL_INACTIVE")
 if prior.get("latest_held_provisional_only")=="1" or prior.get("review_status")=="historical_held":flags.append("HISTORICAL_HELD")
 if k=="carpentry_02/4":flags.append("D03_REPRESENTATIVE_IDENTITY_CONFLICT")
 if pstat=="TRANSPARENT_ALPHA_CANDIDATE" and used:flags.append("MAP_USED_TRANSPARENT_CROP")
 if pstat=="OUTSIDE_MATCHED_PNG_GRID" and used:flags.append("MAP_USED_OUTSIDE_CROP_GRID")
 if not slots and used:flags.append("MAP_USED_NO_DEFINITION")
 for f in flags:review_flags[f]+=1
 # mutually exclusive primary route; never discard, separate priority from answer state.
 if used and ("HISTORICAL_HELD" in flags or "D03_REPRESENTATIVE_IDENTITY_CONFLICT" in flags or "MAP_USED_TRANSPARENT_CROP" in flags or "MAP_USED_OUTSIDE_CROP_GRID" in flags or "MAP_USED_NO_DEFINITION" in flags or "ALL_SOURCE_EXPLICIT_PROPERTY_DISAGREEMENT" in flags):route="P0_MAP_EVIDENCE_RECONCILIATION"
 elif used and (not hist.get("T02_identity_candidate") or not hist.get("T05_visible_features")):route="P1_MAP_IDENTITY_OR_SHAPE_GAP"
 elif used:route="P2_MAP_REUSE_AND_SEMANTIC_REVIEW"
 elif pstat=="NONEMPTY_ALPHA_CANDIDATE":route="P3_NONMAP_VISIBLE_CROP_REVIEW"
 elif pstat=="TRANSPARENT_ALPHA_CANDIDATE":route="P4_NONMAP_TRANSPARENT_CANDIDATE_RETAIN"
 else:route="P5_NONMAP_SOURCE_OR_SPECIAL_REVIEW"
 routes[route]+=1;matrix[(mapstat,pstat)]+=1
 for s in ["all","map_used" if used else "not_found"]:
  for g,c in states.items():stats[s][g][c]+=1
 for g,c in states.items():reason_counts[(g,c)]+=1
 rec={"source_key":k,"d03_locator":{"shard":shard,"line":lineno},"map_status":mapstat,"v31_scope":scope,"png_status":pstat,"crop_candidate":locator,"primary_route":route,"review_flags":flags,"field_states":states,"field_reasons":why,"applicability":"UNDETERMINED unless scoped evidence; no automatic N/A","new_certification":False}
 if k in {"carpentry_02/4","furniture_bedding_01/8","furniture_seating_indoor_01/56","walls_exterior_house_01/35","appliances_refrigeration_01/20"}:examples[k]=rec
 return rec
output=OUT/"tile_gap_inventory.jsonl.gz"
with gzip.open(output,"wt",encoding="utf-8") as f, (OUT/"F01_F03_priority_queue.csv").open("w",encoding="utf-8",newline="") as q:
 w=csv.writer(q);w.writerow(["source_key","primary_route","map_status","png_status","v31_scope","review_flags",*FIELDS,"d03_shard","line"])
 for s in idx:
  path=D/"D03/results"/s["file"];assert sha(path)==s["sha256"]
  n=0
  with gzip.open(path,"rt",encoding="utf-8") as r:
   for n,line in enumerate(r,1):
    d=process(json.loads(line),s["file"],n);f.write(json.dumps(d,ensure_ascii=False,separators=(",",":"))+"\n")
    w.writerow([d["source_key"],d["primary_route"],d["map_status"],d["png_status"],d["v31_scope"],"|".join(d["review_flags"]),*(d["field_states"][g] for g in FIELDS),s["file"],n])
  assert n==s["rows"]
assert len(seen)==62189 and map_counts=={"FOUND":26060,"NOT_FOUND_IN_SCANNED_SCOPE":36129}
assert sum(routes.values())==62189 and sum(matrix.values())==62189 and sum(scope_counts.values())==62189
assert all(sum(stats["all"][g].values())==62189 and sum(stats["map_used"][g].values())==26060 and sum(stats["not_found"][g].values())==36129 for g in FIELDS)
write("FIELD_COVERAGE.json",stats);write("PNG_AUDIT.json",png_audit);write("EXAMPLES.json",examples)
write("FIELD_RULES.json",{"field_names":dict(zip(FIELDS,names)),"states":{"A":"ANSWERED scoped only","P":"PARTIAL evidence, no completion claim","U":"UNKNOWN after bounded source lookup","N":"NOT_REVIEWED at field specificity"},"historical_columns":histmap,"raw_attribute_mapping":rawmap,"limits":"Conservative gap triage, not full C04 contract or semantic quality test. Color/surface may be embedded in historical free text; not dedicated field. No assumed N/A. T14 A only for complete exported tile layers."})
summary={"unit":"D04","status":"GAP_INVENTORY_COMPLETE_CONDITIONAL","source_ref":inv["source_ref"],"keys":len(seen),"map_counts":dict(map_counts),"field_state_counts":stats,"priority_routes":dict(routes),"review_flags":dict(review_flags),"v31_scope_counts":dict(scope_counts),"png_files_hash_verified":len(png_audit),"normal_grid_alpha_scanned_files":len(pixel),"png_map_matrix":[{"map_status":a,"png_status":b,"keys":n} for (a,b),n in sorted(matrix.items())],"new_certifications":0,"limits":"PNG alpha candidate only, not official Local ID or semantic verification; transparent/nonmap keys retained. Source coverage scope is D01. No pixel-level recognition or semantic reinspection; no C04 original template verification. v31 detailed source file remains local, compact scope index linked exactly. F priority route is provisional, all 62,189 keys retained."}
write("SUMMARY.json",summary)
print("D04 SUMMARY",json.dumps({k:v for k,v in summary.items() if k!="field_state_counts"},ensure_ascii=False),flush=True)
