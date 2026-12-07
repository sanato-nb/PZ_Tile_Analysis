#!/usr/bin/env python3
"""D03: source-specific tile knowledge, exact text grouping, no identity certification."""
import collections as C,csv,gzip,hashlib,json,pathlib,re,sys
ROOT=pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"scripts"))
from build_v257_original_properties import parse_tiles
D=ROOT/"encyclopedia/research"; OUT=D/"D03/results";OUT.mkdir(parents=True,exist_ok=True)
read=lambda p:json.loads(p.read_text(encoding="utf-8"))
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
 with gzip.open(p,"rt",encoding="utf-8") as f:
  for n,l in enumerate(f,1):yield n,json.loads(l)
inv=read(D/"D01/source_inventory.json")
v31=read(D/"D01/v31_key_crosswalk.json")
index=read(D/"D02/v258/EXPORT_INDEX.json")
targets={}
with (D/"D01/full_scan/target_keys.csv").open(encoding="utf-8",newline="") as f:
 for r in csv.DictReader(f):
  k=r.pop("tile_key");assert k not in targets;targets[k]=r
assert len(targets)==62189
v31keys={f"{n}/{i}" for n,ids in v31["keys_by_tileset"].items() for i in ids}
assert len(v31keys)==33600
assert v31keys=={k for k,r in targets.items() if r["v31"]=="1"}
# Raw properties remain source-specific, including empty strings. Slot identity is name/id comparison only.
rawslots=C.defaultdict(list); source_stats=[]
for source in inv["sources"]:
 path=ROOT/source["path"]; raw=path.read_bytes()
 assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==source["sha"]
 seen=set();propscount=0
 for version,n,img,w,h,sid,i,props in parse_tiles(raw):
  key=f"{n}/{i}";assert key not in seen and key in targets;seen.add(key);propscount+=len(props)
  rawslots[key].append({"source":source["path"],"tileset_id":sid,"image":img,"grid":[w,h],"properties":props})
 assert len(seen)==source["slots"] and propscount==source["properties"]
 source_stats.append({"path":source["path"],"git_blob_sha":source["sha"],"sha256":hashlib.sha256(raw).hexdigest(),"slots":len(seen),"properties":propscount})
assert len(rawslots)==62162
assert sum(any(x["source"].startswith("tiledef/") for x in v) for v in rawslots.values())==61418
# Only exact field names or exact versioned identity candidate columns; no generic notes promoted to facts.
mapping={
"T02_identity_candidate": ["identity_candidate","object_identity_candidate","visual_identity_candidate","visual_candidate","object_candidate","current_candidate","provisional_identity","candidate","revised_identity","latest_identity_candidate","latest_visual_candidate_KO","previous_candidate","prior_candidate_text","current_v15_candidate","user_candidate","user_candidate_verbatim","latest_user_object_name_verbatim","latest_explicit_user_label_KO"],
"T03_category_candidate":["object_category","category","candidate_family"],
"T05_visible_features":["observed_features","visual_features","visible_features","features","visual_observation","independent_original_A_shape","A_visible_shape_note","latest_observed_features","latest_visual_shape_KO"],
"T06_color_description":["color","colour","colors","color_description"],
"T07_material_candidate":["materials","material","latest_user_material_verbatim"],
"T08_surface_description":["surface_description","texture_description"],
"T09_orientation_candidate":["orientation","direction","connection_direction","user_orientation_verbatim","latest_user_orientation_verbatim"],
"T10_part_role_candidate":["part_role","part","latest_part_role","latest_user_part_role_verbatim"],
"T11_relationship_candidate":["multipart","object_group_id","sprite_grid_pos","relationship","object_relation"],
"T17_user_verbatim":["user_verdict_verbatim","latest_user_choice","latest_user_notes_verbatim","latest_user_reason_verbatim"]
}
lookup={x:g for g,cols in mapping.items() for x in cols}
def group(col):
 if col in lookup:return lookup[col]
 if re.fullmatch(r"v\d+[im]?_(identity_candidate|latest_candidate)",col):return "T02_identity_candidate"
 return None
# exact names only; file path accepted solely if it matches D01 recorded PNG path or unique basename+extension.
pngpaths={x["path"]:x["name"] for x in inv["png"]}; pngcount=C.Counter(x["name"] for x in inv["png"])
def getkey(r):
 direct=r.get("source_key")
 if isinstance(direct,str) and re.fullmatch(r".+/\d+",direct):return direct,"explicit_source_key"
 for f in ("tile_set_name","tileset","tile_set","tile_set_locator","atlas_locator"):
  n=r.get(f);i=r.get("local_id")
  if not isinstance(n,str) or isinstance(i,bool) or not re.fullmatch(r"\d+",str(i)):continue
  mode="name_local_id"
  if n in pngpaths:n=pngpaths[n];mode="exact_png_path"
  elif n.endswith(".png") and pngcount[n[:-4]]==1:n=n[:-4];mode="unique_png_basename"
  key=f"{n}/{int(i)}"
  return key,mode
 return None,"unresolved"
hist=C.defaultdict(lambda:C.defaultdict(lambda:C.defaultdict(list)))
table_stats=[];outside=C.Counter();unresolved=[];selected_records=0;field_values=0
for t in index:
 path=D/"D02/v258"/t["path"]; assert sha(path)==t["sha256"]
 # v257 raw and derived original properties deliberately separate from visual material estimates
 fields=[c for c in t["columns"] if group(c)] if not t["table"].startswith("v257_") else []
 stat={"table":t["table"],"rows":0,"mapped_columns":fields,"semantic_rows":0,"linked_rows":0,"outside_target":0,"unresolved":0,"key_modes":{}}
 modes=C.Counter()
 for n,r in rows(path):
  stat["rows"]+=1
  values=[(c,r.get(c)) for c in fields if isinstance(r.get(c),str) and r[c].strip()]
  if not values:continue
  stat["semantic_rows"]+=1;key,mode=getkey(r);modes[mode]+=1
  if key not in targets:
   stat["outside_target" if key else "unresolved"]+=1
   if key:outside[key]+=1
   unresolved.append({"table":t["table"],"record":n,"candidate_key":key,"mode":mode,"raw_locator":{k:r[k] for k in ("source_key","tile_set_name","tile_set","tileset","tile_set_locator","atlas_locator","local_id") if k in r}})
   continue
  stat["linked_rows"]+=1;selected_records+=1
  for c,val in values:
   hist[key][group(c)][val].append([t["table"],n,c])
   field_values+=1
 assert stat["rows"]==t["rows"];stat["key_modes"]=dict(modes);table_stats.append(stat)
# Latest preferred CSV extraction includes user decision and certification metadata, which are preserved verbatim.
latest={}
for path in sorted((D/"D02/v255").glob("extract_*.jsonl")):
 for line in path.read_text(encoding="utf-8").splitlines():
  r=json.loads(line);k=r["source_key"];assert k in targets and k not in latest;latest[k]=r
  for fld,d in r["fields"].items():
   for c,val in d.items():
    g=group(c)
    if g and isinstance(val,str) and val.strip():hist[k][g][val].append(["v255_latest_extract",r["source_record_index"],c]);field_values+=1
assert len(latest)==10042
coverage=C.Counter();historical_coverage=C.Counter();map_coverage=C.Counter();raw_coverage=C.Counter();conflicts=[];examples={};shards=[];historical_variant_keys=C.Counter()
def property_variants(slots):
 a=C.defaultdict(list)
 for s in slots:
  for k,v in s["properties"].items():a[k].append([s["source"],v])
 return dict(a)
def make(key):
 t=targets[key];slots=rawslots.get(key,[]);canonical=[x for x in slots if x["source"].startswith("tiledef/")]
 p=property_variants(canonical);allp=property_variants(slots)
 diff={k:v for k,v in p.items() if len({x[1] for x in v})>1}
 diff_all={k:v for k,v in allp.items() if len({x[1] for x in v})>1}
 if diff or diff_all:conflicts.append({"source_key":key,"b42_explicit_value_disagreements":diff,"all_sources_explicit_value_disagreements":diff_all})
 h=hist.get(key,{})
 fields={g:[{"value":val,"references":refs} for val,refs in vals.items()] for g,vals in h.items()}
 for g,vals in h.items():
  historical_coverage[g]+=1
  if len(vals)>1:historical_variant_keys[g]+=1
  if t["map_status"]=="FOUND":map_coverage[g]+=1
 if fields:coverage["any_historical_semantic"]+=1
 if slots:coverage["any_definition_slot"]+=1
 if canonical:coverage["b42_slot"]+=1
 if any(s["properties"] for s in canonical):coverage["b42_propertyful"]+=1
 if diff:coverage["b42_explicit_value_disagreement_keys"]+=1
 if diff_all:coverage["all_source_explicit_value_disagreement_keys"]+=1
 for k,v in p.items():
  if any(x[1]!="" for x in v):raw_coverage[k]+=1
 original={g:{k:p[k] for k in ks if k in p} for g,ks in {"T02_source_names":["CustomName","GroupName"],"T07_raw_material":["Material","Material2","Material3","MaterialType"],"T09_raw_facing":["Facing"],"T11_raw_grid":["SpriteGridPos"],"T15_raw_function":["IsoType","container","ContainerCapacity","Surface","BedType","IsMoveAble","IsTable","GenericCraftingSurface"]}.items()}
 original={k:v for k,v in original.items() if v}
 record={"source_key":key,"identity_namespace":"comparison_key_only_build_unresolved","map_scope":{"status":t["map_status"],"placement_count":int(t["placement_count"]),"map_count":int(t["map_count"]),"example":{k:t[k] for k in ("example_cell","blob_sha","x","y","level","layer","layer_index","raw_gid") if t[k]}},"named_png":t["named_png"]=="1","v31_record_link":{"present":key in v31keys,"scope":"historical key membership only; individual local extract not in repo"},"latest_v255":latest.get(key),"raw_definition_slots":slots,"b42_selected_attribute_values":original,"historical_field_candidates":fields,"raw_disagreement_fields":list(diff),"all_sources_disagreement_fields":list(diff_all),"multiple_historical_wordings":[g for g,v in h.items() if len(v)>1],"identity_state":"NOT_CERTIFIED_BY_D03","limits":"Original properties are not visual material or runtime verification. Historical wording differences are review candidates, not proved contradictions; no automatic preferred identity."}
 if key in {"carpentry_02/4","furniture_seating_indoor_01/56","furniture_bedding_01/8","walls_exterior_house_01/35"}:examples[key]={"b42_attributes":original,"historical_values":{g:[{"value":x["value"],"first_ref":x["references"][0]} for x in vs[:8]] for g,vs in fields.items()},"raw_disagreement_fields":list(diff)}
 return record
keys=sorted(targets)
for i in range(0,len(keys),2000):
 path=OUT/f"tile_knowledge_{i//2000+1:02}.jsonl.gz"
 with gzip.open(path,"wt",encoding="utf-8") as f:
  for k in keys[i:i+2000]:f.write(json.dumps(make(k),ensure_ascii=False,separators=(",",":"))+"\n")
 shards.append({"file":path.name,"rows":len(keys[i:i+2000]),"sha256":sha(path),"bytes":path.stat().st_size})
assert sum(x["rows"] for x in shards)==62189
with gzip.open(OUT/"unlinked_history_rows.jsonl.gz","wt",encoding="utf-8") as f:
 for r in unresolved:f.write(json.dumps(r,ensure_ascii=False)+"\n")
with gzip.open(OUT/"explicit_property_disagreements.jsonl.gz","wt",encoding="utf-8") as f:
 for r in conflicts:f.write(json.dumps(r,ensure_ascii=False)+"\n")
write(OUT/"PROPERTY_DISAGREEMENTS_READABLE.json",conflicts);write(OUT/"TABLE_LINK_AUDIT.json",table_stats);write(OUT/"SOURCE_FILES.json",source_stats);write(OUT/"SHARDS.json",shards);write(OUT/"EXAMPLES.json",examples)
summary={"unit":"D03","status":"PARTIAL_SYNTHESIS","source_ref":inv["source_ref"],"comparison_keys":len(keys),"source_files":len(source_stats),"b42_source_files":7,"raw_slot_rows":sum(x["slots"] for x in source_stats),"raw_property_rows":sum(x["properties"] for x in source_stats),"b42_raw_property_rows":sum(x["properties"] for x in source_stats if x["path"].startswith("tiledef/")),"historical_tables_read":len(table_stats),"historical_rows_read":sum(x["rows"] for x in table_stats),"historical_linked_semantic_rows":selected_records,"historical_value_references":field_values,"unlinked_semantic_rows":len(unresolved),"outside_target_keys":len(outside),"outside_target_examples":outside.most_common(20),"coverage":dict(coverage),"historical_field_key_counts":dict(historical_coverage),"historical_field_map_key_counts":dict(map_coverage),"historical_multiple_wordings":dict(historical_variant_keys),"b42_nonempty_property_key_counts":dict(raw_coverage),"v31_key_membership":len(v31keys),"new_certifications":0,"limits":"No visual reinspection, no engine precedence verification, no semantic conflict adjudication; all literal variants retained. v31 per-key details remain local; only membership remotely. D03 partial until human/AI substantive comparison and C05 pilot evidence linkage."}
write(OUT/"SUMMARY.json",summary)
print("D03 SUMMARY",json.dumps({k:v for k,v in summary.items() if k!="b42_nonempty_property_key_counts"},ensure_ascii=False),flush=True)
