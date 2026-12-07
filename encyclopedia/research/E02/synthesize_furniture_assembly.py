#!/usr/bin/env python3
"""E02: source-scoped identity candidates and grid assembly checks, not object certification."""
import collections as C,gzip,hashlib,json,pathlib,re,xml.etree.ElementTree as ET,warnings,bisect
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[3]; D=ROOT/"encyclopedia/research"; E=D/"E01/results"; O=D/"E02/results";O.mkdir(parents=True,exist_ok=True)
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def write(n,v):(O/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def readgz(p):
 with gzip.open(p,"rt",encoding="utf-8") as f:
  for l in f:yield json.loads(l)
def gz(n,rows):
 p=O/n;c=0
 with gzip.open(p,"wt",encoding="utf-8") as f:
  for r in rows:f.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n");c+=1
 return {"file":n,"rows":c,"bytes":p.stat().st_size,"sha256":sha(p)}
e=load(E/"SUMMARY.json")
for x in e["exports"]:assert sha(E/x["file"])==x["sha256"]
catalog=list(readgz(E/"furniture_candidate_sources.jsonl.gz"));held=list(readgz(E/"held_candidate_sources.jsonl.gz"));rw=list(readgz(E/"rosewood_430_sources.jsonl.gz"))
assert (len(catalog),len(held),len(rw))==(2197,34,430)
# Check RW joined rows against the exact archive catalog, not just the row count.
original=json.loads(next(readgz(E/"rosewood_archive_text_sources.jsonl.gz"))["text"])
assert {x["rw_id"]:x for x in original}=={x["rw_id"]:x["archive_raw"] for x in rw}
cs={x["candidate_id"]:x for x in catalog+held};ks={k:{t["tile_key"] for t in x["tile_links"]} for k,x in cs.items()}
assert len(cs)==2231
rwks={x["rw_id"]:set(x["archive_raw"]["tile_ids"]) for x in rw}
wanted=set().union(*ks.values(),*rwks.values())
# D03 complete source-scoped slot universe; do not create groups using only a candidate subset.
named=C.defaultdict(list); definitions={}; records=0;stats=C.Counter()
for s in load(D/"D03/results/SHARDS.json"):
 path=D/"D03/results"/s["file"];assert sha(path)==s["sha256"];n=0
 for r in readgz(path):
  n+=1;records+=1;k=r["source_key"]
  slots=[x for x in r["raw_definition_slots"] if x["source"].startswith("tiledef/")]
  if k in wanted:definitions[k]=slots
  for x in slots:
   p=x["properties"];custom=p.get("CustomName");group=p.get("GroupName","")
   if not custom or not custom.strip():continue
   name=k.rsplit("/",1)[0]; facing=p.get("Facing")
   ident=(x["source"],name,group,custom)
   named[ident].append({"key":k,"facing":facing,"grid_raw":p.get("SpriteGridPos"),"raw_state_fields":{a:p[a] for a in ("OpenTileOffset","SmashedTileOffset","BurntTile","SnowTile","GlassRemovedOffset","DamagedSprite","IsPaintable") if a in p}})
 assert n==s["rows"]
assert records==62189
def gid(v):return "DG-"+hashlib.sha256(json.dumps(v,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()[:24]
groups={};keygroups=C.defaultdict(set);gridgroups={};gridkeys=set()
for ident,mem in sorted(named.items()):
 if not any(m["key"] in wanted for m in mem):continue
 id=gid(ident);assert id not in groups
 byface=C.defaultdict(list)
 for m in mem:byface[m["facing"] or "UNSPECIFIED"].append(m);keygroups[m["key"]].add(id)
 variants=[]
 for face,ms in sorted(byface.items()):
  grid=[];bad=[];unpositioned=[]
  for m in ms:
   s=m["grid_raw"]
   if s is None or s=="":unpositioned.append(m["key"]);continue
   if not isinstance(s,str) or not re.fullmatch(r"-?\d+,-?\d+",s):bad.append(m["key"]);continue
   x,y=map(int,s.split(","));grid.append({"key":m["key"],"dx":x,"dy":y})
  xy=[(m["dx"],m["dy"]) for m in grid];unique=set(xy);reachable=set()
  if unique:
   stack=[next(iter(unique))]
   while stack:
    a=stack.pop()
    if a in reachable:continue
    reachable.add(a);stack.extend(b for b in [(a[0]+1,a[1]),(a[0]-1,a[1]),(a[0],a[1]+1),(a[0],a[1]-1)] if b in unique and b not in reachable)
  if grid:
   if bad or unpositioned or len(unique)!=len(grid) or (0,0) not in unique or reachable!=unique or any(x<0 or y<0 for x,y in xy) or face not in ("N","E","S","W"):
    status="AMBIGUOUS_GRID_GROUP"
   elif len(grid)>=2:status="UNIQUE_CONNECTED_GRID_CANDIDATE"
   else:status="ONE_GRID_SLOT_ONLY"
  elif bad:status="INVALID_GRID_VALUE"
  elif len(ms)==1 and face in ("N","E","S","W"):status="ONE_NAMED_FACING_SLOT_NO_GRID"
  else:status="UNRESOLVED_MULTIPLE_OR_UNSPECIFIED"
  vid=id+"/"+face;v={"variant_id":vid,"facing_raw":face,"status":status,"members":ms,"grid_members":sorted(grid,key=lambda x:(x["dy"],x["dx"],x["key"])),"unpositioned_keys":unpositioned,"invalid_grid_keys":bad,"grid_bounds":[max(x for x,y in xy)+1,max(y for x,y in xy)+1] if status=="UNIQUE_CONNECTED_GRID_CANDIDATE" else None}
  variants.append(v);stats[status]+=1
  if status=="UNIQUE_CONNECTED_GRID_CANDIDATE":gridgroups[vid]=v;gridkeys.update(m["key"] for m in grid)
 groups[id]={"group_id":id,"source":ident[0],"tileset":ident[1],"GroupName":ident[2],"CustomName":ident[3],"member_keys":sorted(m["key"] for m in mem),"variants":variants,"limits":"Exact raw name grouping within one source and tileset. May contain unrelated designs/states. No identity merge or assumed one-block footprint."}
# Independently validate the 14 archive map cells with actual source XML and hash inventory.
rawplacement=[]
for x in rw:
 for r in x["archive_raw"]["placements"]:rawplacement.append((x["rw_id"],r))
assert len(rawplacement)==23794
def pos(r):return (r["tile_id"],int(r["x"]),int(r["y"]),int(r["z"]),r["map"],r["layer"])
archive_tuples={pos(r) for _,r in rawplacement};assert len(archive_tuples)==23396
mapnames=sorted({r["map"] for _,r in rawplacement});assert len(mapnames)==14
mapinv={x["path"]:x for x in load(D/"D01/map_file_inventory.json")["files"]}
needed=gridkeys|{x[0] for x in archive_tuples}
found=C.defaultdict(list);gridpos=C.defaultdict(lambda:C.defaultdict(list));scans=[]
for name in mapnames:
 f=mapinv[name];raw=(ROOT/"B4220.3_MapExport_256/tmx"/name).read_bytes()
 assert len(raw)==f["bytes"] and hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==f["sha"]
 root=ET.fromstring(raw);assert root.tag=="map" and (root.get("width"),root.get("height"))==("256","256")
 sets=sorted((int(t.get("firstgid")),t.get("name")) for t in root.findall("tileset"));starts=[s[0] for s in sets];assert len(starts)==len(set(starts))
 byset={n:s for s,n in sets};assert len(byset)==len(sets)
 gids={}
 for k in needed:
  n,i=k.rsplit("/",1)
  if n not in byset:continue
  g=byset[n]+int(i);idx=bisect.bisect_right(starts,g)-1
  if idx>=0 and sets[idx][1]==n:
   assert g not in gids;gids[g]=k
 gidarr=np.array(sorted(gids),dtype=np.int64);cx,cy=map(int,name[:-4].split("_"));layers=0;hits=0
 for j,l in enumerate(root.iter("layer")):
  layers+=1;d=l.find("data");assert d is not None and d.get("encoding")=="csv" and not d.get("compression") and not list(d)
  with warnings.catch_warnings():
   warnings.simplefilter("error");a=np.fromstring(d.text or "",dtype=np.int64,sep=",")
  assert len(a)==65536 and not np.any(a<0) and not np.any(a>0xffffffff)
  g=a&0x0fffffff;ii=np.flatnonzero(np.isin(g,gidarr));z=int(l.get("level","0"));layer=l.get("name","")
  for i in ii.tolist():
   k=gids[int(g[i])];x=cx*256+i%256;y=cy*256+i//256;hits+=1
   t=(k,x,y,z,name,layer);evidence={"map":name,"layer":layer,"layer_index":j,"raw_gid":int(a[i])}
   if t in archive_tuples:found[t].append(evidence)
   if k in gridkeys and int(a[i])==int(g[i]):gridpos[k][(x,y,z)].append(evidence)
 scans.append({"map":name,"blob_sha":f["sha"],"layers":layers,"selected_tile_hits":hits});print("MAP",name,layers,hits,flush=True)
unmatched=sorted(archive_tuples-set(found));ambiguous=[k for k,v in found.items() if len(v)>1]
placements=[{"archive_tuple":list(t),"match_count":len(found.get(t,[])),"source_hits":found.get(t,[])} for t in sorted(archive_tuples)]
assert len(placements)==23396
exports=[gz("rosewood_placement_validation.jsonl.gz",placements)]
assembly={}
for vid,v in gridgroups.items():
 m=v["grid_members"];a=next(x for x in m if (x["dx"],x["dy"])==(0,0));total=unique=amb=missing=cross=0;examples=[]
 for (x,y,z),aa in gridpos[a["key"]].items():
  total+=1; lists=[gridpos[b["key"]].get((x+b["dx"],y+b["dy"],z),[]) for b in m]
  if any(not q for q in lists):missing+=1;continue
  if any(len(q)!=1 for q in lists):amb+=1;continue
  unique+=1;ev=[q[0] for q in lists];cross+=len({(q["map"],q["layer_index"]) for q in ev})>1
  if len(examples)<3:examples.append({"anchor_world":[x,y,z],"members":[dict(b,source_hit=q) for b,q in zip(m,ev)]})
 assert total==unique+amb+missing
 assembly[vid]={"status":"SOURCE_GRID_AND_MAP_MATCH" if unique else "NO_UNIQUE_MATCH_IN_SCANNED_SCOPE","anchor_key":a["key"],"anchor_coordinate_count":total,"unique_coordinate_matches":unique,"ambiguous_coordinate_matches":amb,"incomplete_or_boundary_matches":missing,"cross_layer_or_cell_matches":cross,"examples":examples,"scope":mapnames,"limits":"Unique raw key adjacency, not engine object identity; incomplete anchors may cross unscanned boundaries. GID transforms excluded. Do not sum across overlapping source groups as objects."}
 v["map_validation"]=assembly[vid]
# preserve name and key set relationships; no candidate merges
byname=C.defaultdict(list);byset=C.defaultdict(list)
for k,c in cs.items():
 n=c["catalog_raw"].get("등록명") or c["catalog_raw"].get("표시명")
 if n:byname[n].append(k)
 if ks[k]:byset[tuple(sorted(ks[k]))].append(k)
same_names=[{"name":n,"candidate_ids":sorted(ids),"distinct_keysets":len({tuple(sorted(ks[k])) for k in ids})} for n,ids in sorted(byname.items()) if len(ids)>1]
same_keys=[{"keys":list(s),"candidate_ids":sorted(ids),"registered_names":sorted({cs[k]["catalog_raw"].get("등록명") or "" for k in ids})} for s,ids in sorted(byset.items()) if len(ids)>1]
write("SHARED_NAME_GROUPS.json",same_names);write("SHARED_KEYSET_GROUPS.json",same_keys)
counts=C.Counter();exampleids={"WIKI:PZW-0118","WIKI:PZW-0150","WIKI:PZW-0062","WIKI:PZW-0103","WIKI:PZW-0231","WIKI:PZW-0474","WIKI:PZW-0073","WIKI:PZW-0074","WIKI:PZW-0075","RW-029","RW-144","RW-386","RW-001"};examples={}
def candidate(id,s,name,status):
 ids=sorted(set().union(*(keygroups[k] for k in s))) if s else []
 refs=[];complete_grid=verified_grid=False;namedkeys=set()
 for g in ids:
  v=groups[g];overlap=s&set(v["member_keys"]);namedkeys.update(overlap)
  variants=[]
  for q in v["variants"]:
   qkeys={m["key"] for m in q["members"]};inter=qkeys&s
   if not inter:continue
   complete=qkeys<=s;verified=q.get("map_validation",{}).get("unique_coordinate_matches",0)>0
   if q["status"]=="UNIQUE_CONNECTED_GRID_CANDIDATE" and complete:complete_grid=True;verified_grid|=verified
   variants.append({"variant_id":q["variant_id"],"overlap_keys":sorted(inter),"all_variant_keys_in_candidate":complete,"status":q["status"],"map_unique_match":verified})
  refs.append({"group_id":g,"overlap_keys":sorted(overlap),"all_group_keys_in_candidate":set(v["member_keys"])<=s,"all_candidate_keys_in_group":s<=set(v["member_keys"]),"variants":variants})
 record={"id":id,"name":name,"status":status,"tile_keys":sorted(s),"source_group_refs":refs,"unnamed_or_unlinked_keys":sorted(s-namedkeys),"has_complete_grid_candidate":complete_grid,"has_map_matched_complete_grid_candidate":verified_grid,"new_certification":False}
 if status=="HISTORICAL_CANDIDATE":
  counts["candidate_named_group"]+=bool(ids);counts["candidate_all_keys_named"]+=bool(s) and s<=namedkeys;counts["candidate_multiple_groups"]+=len(ids)>1;counts["candidate_complete_grid"]+=complete_grid;counts["candidate_map_matched_grid"]+=verified_grid
 if id in exampleids:examples[id]=record
 return record
exports.append(gz("candidate_identity_links.jsonl.gz",(candidate(k,ks[k],c["catalog_raw"].get("등록명") or c["catalog_raw"].get("표시명"),c["candidate_state"]) for k,c in sorted(cs.items()))))
exports.append(gz("rosewood_identity_links.jsonl.gz",(candidate(x["rw_id"],rwks[x["rw_id"]],x["archive_raw"]["name"],"HISTORICAL_RW") for x in rw)))
exports.append(gz("source_group_variants.jsonl.gz",(v for _,v in sorted(groups.items()))))
write("EXAMPLES.json",{"entries":examples,"groups":{g:groups[g] for g in sorted({r["group_id"] for x in examples.values() for r in x["source_group_refs"]})}})
write("MAP_SCAN.json",scans);write("UNMATCHED_ARCHIVE_TUPLES.json",[list(x) for x in unmatched])
summary={"unit":"E02","status":"CONDITIONAL_SOURCE_GROUP_AND_MAP_SYNTHESIS","source_ref":e["source_ref"],"catalog_candidates":2197,"held":34,"rw":430,"D03_keys_read":records,"source_groups":len(groups),"variant_statuses":dict(stats),"candidate_counts":dict(counts),"shared_name_groups":len(same_names),"shared_name_candidate_ids":len({k for x in same_names for k in x["candidate_ids"]}),"shared_keyset_groups":len(same_keys),"shared_keyset_candidate_ids":len({k for x in same_keys for k in x["candidate_ids"]}),"shared_keyset_different_names":sum(len(x["registered_names"])>1 for x in same_keys),"map_cells":len(scans),"map_layers":sum(x["layers"] for x in scans),"archive_placement_rows":len(rawplacement),"archive_distinct_tuples":len(archive_tuples),"archive_matched_distinct":len(found),"archive_unmatched_distinct":len(unmatched),"archive_ambiguous_distinct":len(ambiguous),"archive_matched_rows":sum(pos(r) in found for _,r in rawplacement),"grid_candidates":len(gridgroups),"grid_candidates_map_matched":sum(v["unique_coordinate_matches"]>0 for v in assembly.values()),"grid_candidates_no_unique_match":sum(v["unique_coordinate_matches"]==0 for v in assembly.values()),"new_certifications":0,"merged_candidate_ids":0,"exports":exports,"limits":"Source-specific exact name and Facing grouping; grid candidate requires unique connected nonnegative positions, anchor, no mixed unpositioned slots. Map adjacency in 14 archive cells not engine identity; variant/group ambiguity, color/state meaning, physical geometry and actual identity adjudication remain. Name/key groups may be unrelated or overlap. Held preserved; no new visual review."}
write("SUMMARY.json",summary);print("E02 SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
