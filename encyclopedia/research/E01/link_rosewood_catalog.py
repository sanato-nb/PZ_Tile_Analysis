#!/usr/bin/env python3
"""E01 second pass: read exact archive catalog schema; preserve original RW IDs."""
import collections as C,gzip,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[3]; D=ROOT/"encyclopedia/research/E01/results"
def loadgz(n):
 with gzip.open(D/n,"rt",encoding="utf-8") as f:return [json.loads(l) for l in f]
def write(n,v):(D/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
summary=json.loads((D/"SUMMARY.json").read_text())
for x in summary["exports"]:
 a=(D/x["file"]).read_bytes();assert len(a)==x["bytes"] and hashlib.sha256(a).hexdigest()==x["sha256"]
texts=loadgz("rosewood_archive_text_sources.jsonl.gz");assert len(texts)==1 and texts[0]["path"]=="catalog.json"
rw=json.loads(texts[0]["text"]);assert len(rw)==430 and {x["rw_id"] for x in rw}=={f"RW-{i:03d}" for i in range(1,431)}
members={x["path"]:x for x in loadgz("rosewood_archive_member_inventory.jsonl.gz")}
candidates=loadgz("furniture_candidate_sources.jsonl.gz");held=loadgz("held_candidate_sources.jsonl.gz");wikis=loadgz("wiki_and_rosewood_8cell_sources.jsonl.gz")
byname=C.defaultdict(list);bykey=C.defaultdict(set);csets={}
for c in candidates+held:
 k=c["candidate_id"];s={x["tile_key"] for x in c["tile_links"]};csets[k]=s
 for n in {c["catalog_raw"].get("등록명"),c["catalog_raw"].get("표시명")}:
  if n:byname[n].append(k)
 for t in s:bykey[t].add(k)
counts=C.Counter();viewstates=C.Counter();allkeys=set();allrefs=set();mapcounts=C.Counter();placements=set();missing=[];examples=[];out=[]
for r in rw:
 rid=r["rw_id"];ks=set(r["tile_ids"]);assert len(ks)==len(r["tile_ids"]);allkeys.update(ks)
 imgs=r["images"];refs={k:v for k,v in imgs.items() if k in ("front","other_view") and isinstance(v,str) and v}
 sprites=imgs.get("tile_sprites",{});assert isinstance(sprites,dict)
 refs.update({"tile:"+k:v for k,v in sprites.items() if isinstance(v,str) and v})
 for k,v in refs.items():
  allrefs.add(v)
  if v not in members:missing.append([rid,k,v])
 viewstates[str(imgs.get("other_view_status"))]+=1
 if refs.get("front") in members:counts["front_present"]+=1
 if refs.get("other_view") in members:counts["other_view_present"]+=1
 counts["sprite_links"]+=len(sprites)
 counts["sprite_keys_equal_catalog"]+=set(sprites)==ks
 ps=r["placements"];counts["placement_rows"]+=len(ps)
 for x in ps:
  mapcounts[x["map"]]+=1
  if x["tile_id"] not in ks:counts["placement_key_outside_entry"]+=1
  placements.add((x["tile_id"],x["x"],x["y"],x["z"],x["map"],x["layer"]))
 named=set(byname[r["name"]]);overlap=set().union(*(bykey[t] for t in ks)) if ks else set()
 exact=[k for k in sorted(overlap) if csets[k]==ks]; both=sorted(named&overlap)
 counts["name_overlap_candidates"]+=bool(both);counts["exact_keyset_candidates"]+=bool(exact)
 counts["any_key_overlap"]+=bool(overlap)
 counts["any_name_match"]+=bool(named)
 rec={"rw_id":rid,"archive_raw":r,"image_evidence":{k:members[v] for k,v in refs.items() if v in members},"candidate_exact_name":sorted(named),"candidate_exact_keyset":exact,"candidate_name_and_key_overlap":both,"candidate_key_overlap": [{"candidate_id":k,"shared_key_count":len(ks&csets[k]),"candidate_key_count":len(csets[k])} for k in sorted(overlap)],"limits":"Name/key overlaps are links for review, not equality, assembly, or merge. Archive placement rows may recur across RW entries. Source other_view_status preserved, not newly verified visually."}
 out.append(rec)
 if len(examples)<3 or r["name"] in ("Blue Bed","Green Dinner Chair","Medium Table","Washing Machine"):examples.append({"rw_id":rid,"name":r["name"],"tile_count":len(ks),"placement_rows":len(ps),"front":imgs.get("front"),"other_view_status":imgs.get("other_view_status"),"exact_keyset":exact,"name_and_key_overlap":both})
with gzip.open(D/"rosewood_430_sources.jsonl.gz","wt",encoding="utf-8",newline="\n") as f:
 for r in out:f.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n")
eight={f"{x}_{y}.tmx" for x in [31,32] for y in [43,44,45,46]}
result={"status":"SOURCE_ROWS_LINKED","archive_catalog_rows":len(rw),"counts":dict(counts),"distinct_tile_keys":len(allkeys),"distinct_image_paths_referenced":len(allrefs),"missing_image_references":missing,"other_view_statuses":dict(viewstates),"placement_distinct_tuples":len(placements),"placement_map_counts":dict(mapcounts),"placement_rows_outside_original_eight_cells":sum(n for k,n in mapcounts.items() if k not in eight),"examples":examples,"limits":"Actual archive records, not independently revalidated placement or object counts; image bytes structurally checked in E01 first pass. Exact name/key overlaps are not identity certifications. The ZIP archive map scope differs from the 8-cell crosscheck."}
write("ROSEWOOD_430_LINK_SUMMARY.json",result)
print("RW430",json.dumps(result,ensure_ascii=False),flush=True)
