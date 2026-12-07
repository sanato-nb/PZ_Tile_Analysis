#!/usr/bin/env python3
"""Validate direct human/AI observations against immutable original files and research ledger."""
import collections as C,csv,gzip,hashlib,io,json,pathlib
from PIL import Image
ROOT=pathlib.Path(__file__).resolve().parents[3];D=ROOT/"encyclopedia/research";O=D/"F01/results/batch_001";O.mkdir(parents=True,exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding="utf-8"))
def write(n,v):(O/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
obs=load(D/"F01/batch_001_direct_observations.json");items=obs["entries"];keys={x["source_key"] for x in items};assert len(items)==len(keys)==97
def readcsv(p,k):
 with p.open(encoding="utf-8",newline="") as f:return {x[k]:x for x in csv.DictReader(f)}
gap=readcsv(D/"D04/results/F01_F03_priority_queue.csv","source_key");target=readcsv(D/"D01/full_scan/target_keys.csv","tile_key")
assert set(gap)==set(target) and len(gap)==62189
audit={x["path"]:x for x in load(D/"D04/results/PNG_AUDIT.json")}
src={};count=0
for shard in load(D/"D03/results/SHARDS.json"):
 p=D/"D03/results"/shard["file"];assert hashlib.sha256(p.read_bytes()).hexdigest()==shard["sha256"]
 with gzip.open(p,"rt",encoding="utf-8") as f:
  for n,l in enumerate(f,1):
   count+=1;r=json.loads(l);k=r["source_key"]
   if k in keys:assert k not in src;src[k]=(r,shard["file"],n)
assert count==62189 and set(src)==keys
ims={};records=[];groups=C.Counter();placements=C.Counter();prior=C.Counter();before=C.Counter();delta=C.Counter();prop=C.defaultdict(C.Counter)
for x in items:
 k=x["source_key"];g=gap[k];t=target[k];r,shard,line=src[k]
 assert g["primary_route"]=="P1_MAP_IDENTITY_OR_SHAPE_GAP" and g["png_status"]=="NONEMPTY_ALPHA_CANDIDATE" and t["map_status"]=="FOUND"
 assert g["d03_shard"]==shard and int(g["line"])==line
 path=x["source_png"];a=audit[path]
 assert a["blob_sha"]==x["source_blob_sha"] and a["alpha_scan"]=="NORMAL_GRID_ALPHA_CHECK"
 if path not in ims:
  raw=(ROOT/path).read_bytes();assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==x["source_blob_sha"]
  im=Image.open(io.BytesIO(raw)).convert("RGBA");assert list(im.size)==x["source_wh"];ims[path]=im
 im=ims[path];n,i=k.rsplit("/",1);i=int(i);rect=[i%8*128,i//8*256,128,256];assert rect==x["crop_xywh"]
 xx,y,w,h=rect;crop=im.crop((xx,y,xx+w,y+h));alpha=crop.getchannel("A");bb=alpha.getbbox();assert bb
 # Derived alpha bound includes possible masks and shadows, never physical object size.
 props=[{"source":s["source"],"properties":s["properties"]} for s in r["raw_definition_slots"] if s["source"].startswith("tiledef/")]
 for s in props:
  for p in s["properties"]:prop[n][p]+=1
 states={q:g[q] for q in ("T02","T05","T06","T07","T08","T10")}
 # P denotes new partial visual evidence only, does not overrule historic candidate or raw properties.
 after={q:"P" for q in states};after["T07"]="P" if x["depicted_material_candidate"] else states["T07"]
 for q in states:
  before[q+":"+states[q]]+=1
  if states[q]!=after[q]:delta[q]+=1
 groups[n]+=1;placements[n]+=int(t["placement_count"]);prior[g["v31_scope"]]+=1
 records.append({"observation":x,"d03_locator":{"shard":shard,"line":line},"prior_gap_states":states,"new_partial_visual_states":after,"prior_historical_candidates":r["historical_field_candidates"],"b42_raw_definitions":props,"raw_disagreements":r["raw_disagreement_fields"],"map_evidence":{z:t[z] for z in ("placement_count","map_count","example_cell","blob_sha","x","y","level","layer","layer_index","raw_gid")},"alpha_bbox_xyxy":list(bb),"alpha_nonzero_pixels":sum(alpha.histogram()[1:]),"crop_rgba_sha256":hashlib.sha256(crop.tobytes()).hexdigest(),"v31_scope":g["v31_scope"],"new_certification":False,"limits":"Visual observation and raw property evidence remain separate. No inferred engine relation or 3D dimensions."})
with (O/"tile_observations.jsonl").open("w",encoding="utf-8") as f:
 for r in records:f.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n")
write("PROPERTY_KEYS.json",prop)
summary={"unit":"F01","batch":"F01-001","status":"PARTIAL","observed_keys":len(records),"source_sheets":len(ims),"groups":dict(groups),"placements_by_sheet":dict(placements),"placements_total":sum(placements.values()),"prior_visual_scope":dict(prior),"before":dict(before),"new_partial_state_changes":dict(delta),"original_crop_checks":len(records),"source_shard_records_read":count,"remaining_P1_keys_not_in_this_batch":15967-len(records),"new_certifications":0,"output_sha256":hashlib.sha256((O/"tile_observations.jsonl").read_bytes()).hexdigest(),"limits":"Direct sheet reading of selected slots, not new image recognition for all tiles. New partial visual evidence, not semantic finalization. No automatic adjacent assembly or variant mapping. F01 remains ongoing."}
write("SUMMARY.json",summary);print(json.dumps(summary,ensure_ascii=False),flush=True)
