#!/usr/bin/env python3
"""E04: source-linked furniture gap inventory. No automatic identity certification."""
import collections as C,csv,gzip,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[3]; D=ROOT/"encyclopedia/research"; E=D/"E01/results"; A=D/"E02/results"; F=D/"E03/results"; O=D/"E04/results"; O.mkdir(parents=True,exist_ok=True)
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def write(n,v):(O/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def readgz(p):
 with gzip.open(p,"rt",encoding="utf-8") as f:
  for n,l in enumerate(f,1):yield n,json.loads(l)
def index(base,n,key):
 d={}
 for i,r in readgz(base/n):
  k=r[key];assert k not in d;d[k]=(r,{"path":str((base/n).relative_to(ROOT)),"line":i})
 return d
def union(*ds):
 d={}
 for x in ds:
  assert not set(d)&set(x);d.update(x)
 return d
for base in (E,A,F):
 for x in load(base/"SUMMARY.json")["exports"]:
  p=base/x["file"];assert p.stat().st_size==x["bytes"] and sha(p)==x["sha256"];assert sum(1 for _ in readgz(p))==x["rows"]
cat=index(E,"furniture_candidate_sources.jsonl.gz","candidate_id");held=index(E,"held_candidate_sources.jsonl.gz","candidate_id");rw=index(E,"rosewood_430_sources.jsonl.gz","rw_id")
src=union(cat,held,rw);ident=union(index(A,"candidate_identity_links.jsonl.gz","id"),index(A,"rosewood_identity_links.jsonl.gz","id"));forms=union(*(index(F,n,"id") for n in ("furniture_form_evidence.jsonl.gz","held_form_evidence.jsonl.gz","rosewood_form_evidence.jsonl.gz")))
assert (len(cat),len(held),len(rw))==(2197,34,430) and set(src)==set(ident)==set(forms)
groups=index(A,"source_group_variants.jsonl.gz","group_id");assert len(groups)==1382
variants={v["variant_id"]:(g,v) for g,(r,_) in groups.items() for v in r["variants"]};assert len(variants)==3369
metrics=index(F,"tile_image_measurements.jsonl.gz","source_key");archmetrics=index(F,"rosewood_image_measurements.jsonl.gz","path")
assert len(metrics)==8017 and len(archmetrics)==2740
direct={x["id"]:x for x in load(D/"E03/direct_visual_cases.json")["entries"]}
previews={x["rw_id"]:x for x in load(F/"ROSEWOOD_PREVIEW_VISUAL_REVIEW.json")["entries"]}
assert len(direct)==4 and len(previews)==7
same_names=C.defaultdict(list);same_keys=C.defaultdict(list);name_diffs=set()
for x in load(A/"SHARED_NAME_GROUPS.json"):
 for k in x["candidate_ids"]:same_names[k].append(x["name"])
for i,x in enumerate(load(A/"SHARED_KEYSET_GROUPS.json"),1):
 for k in x["candidate_ids"]:
  same_keys[k].append(i)
  if len(x["registered_names"])>1:name_diffs.add(k)
# Exact name+keyset is a reuse lead, never transfer a physical observation automatically.
reuse=C.defaultdict(list);rw_reviewed=set(previews)
for k,(x,_) in rw.items():
 s=set(ident[k][0]["tile_keys"]);name=ident[k][0]["name"]
 for j in x["candidate_exact_keyset"]:
  if j not in src:raise ValueError(j)
  assert s==set(ident[j][0]["tile_keys"])
  if name==ident[j][0]["name"]:
   reuse[j].append(k);reuse[k].append(j)
# D04 raw tile flags and full map evidence, for all linked keys including held/RW.
with (D/"D04/results/F01_F03_priority_queue.csv").open(encoding="utf-8",newline="") as f:tilegap={x["source_key"]:x for x in csv.DictReader(f)}
with (D/"D01/full_scan/target_keys.csv").open(encoding="utf-8",newline="") as f:targets={x["tile_key"]:x for x in csv.DictReader(f)}
assert len(tilegap)==len(targets)==62189 and set(tilegap)==set(targets)
FIELDS=[f"F{i:02}" for i in range(1,24)]
NAMES=["기본 정보","분류 및 용도","원본 이미지","전체 형태","크기 및 점유","구성 타일","타일 조립 구조","물리적 부품","부품별 형상","부품별 비율","부품별 재질","색상 구성","표면 표현","세부 디자인","방향","변형","기능 및 속성","설치 방식","실제 사용 사례","식별 특징","재현 핵심 요소","관련 타일 및 가구","근거 및 판정"]
SCOPES=["catalog","held","rosewood"]
coverage={s:{g:C.Counter() for g in FIELDS} for s in SCOPES+["all"]}
routes={s:C.Counter() for s in SCOPES+["all"]};flags_count={s:C.Counter() for s in SCOPES+["all"]};categories=C.defaultdict(C.Counter);examples={};records=[];f03=[];f02=[]
def process(k):
 x,xloc=src[k];i,iloc=ident[k];f,floc=forms[k];scope="catalog" if k in cat else "held" if k in held else "rosewood"
 keys=i["tile_keys"];assert keys==f["tile_keys"] and all(t in targets for t in keys)
 assert set(keys)==({a["tile_key"] for a in x["tile_links"]} if scope!="rosewood" else set(x["archive_raw"]["tile_ids"]))
 raw=x.get("catalog_raw",{});wiki=x.get("wiki_raw") or {};ar=x.get("archive_raw",{});hist=f["historical_text_by_exact_value"]
 vrefs=[v for g in i["source_group_refs"] for v in g["variants"]]
 for g in i["source_group_refs"]:assert g["group_id"] in groups
 for v in vrefs:assert v["variant_id"] in variants
 fullgrid=[v for v in vrefs if v["all_variant_keys_in_candidate"] and v["status"]=="UNIQUE_CONNECTED_GRID_CANDIDATE"]
 mapgrid=[v for v in fullgrid if v["map_unique_match"]]
 facing=sorted({variants[v["variant_id"]][1]["facing_raw"] for v in vrefs if variants[v["variant_id"]][1]["facing_raw"] in ("N","S","E","W")})
 found=[t for t in keys if targets[t]["map_status"]=="FOUND"]
 measured=[t for t in keys if t in metrics]; nonempty=[t for t in measured if metrics[t][0]["alpha_nonzero_pixels"]>0]
 arefs=f["archive_image_measurement_refs"];assert all(t in archmetrics for t in arefs)
 direct_obs=direct.get(k);preview=previews.get(k);observed=bool(direct_obs or preview)
 refs=[{"kind":"E01","locator":xloc},{"kind":"E02","locator":iloc},{"kind":"E03","locator":floc}]
 if direct_obs:refs.append({"kind":"VISUAL","path":"encyclopedia/research/E03/direct_visual_cases.json","entry_id":k})
 if preview:refs.append({"kind":"VISUAL","path":"encyclopedia/research/E03/results/ROSEWOOD_PREVIEW_VISUAL_REVIEW.json","entry_id":k})
 states={g:"N" for g in FIELDS};reasons={g:"No independently reviewed dedicated information in selected sources; applicability undetermined." for g in FIELDS}; evidence={g:[] for g in FIELDS}
 def setg(g,s,reason,*r):
  states[g]=s;reasons[g]=reason;evidence[g]=list(r)
 def partial(g,reason,*r):setg(g,"P",reason,*r)
 partial("F01","Historical research ID/name preserved; canonical identity/build not established.", "E01")
 if raw.get("분류") or wiki.get("소분류"):partial("F02","Historical category; not final encyclopedia chapter or actual function.","E01")
 elif scope=="rosewood":partial("F02","Archive furniture name and category context, exact encyclopedia category unreviewed.","E01")
 if nonempty or arefs:partial("F03","Original sprite projection or archive images linked; semantic coverage limited.","E03","E01")
 elif measured:setg("F03","U","Checked image projection contains no nonzero alpha; exact sprite meaning unresolved.","E03")
 else:setg("F03","U","No safe measured sprite or archive image reference in selected sources.","E03")
 if hist.get("F04_F09_F14_historical_description") or observed:partial("F04","Historical tile description and/or scoped direct appearance; complete shape not verified.","E03",*(["VISUAL"] if observed else []))
 if fullgrid or wiki.get("크기_타일수") or measured or arefs:partial("F05","Grid candidate/wiki tile size or 2D image extent; no actual 3D dimensions or collision footprint.","E01","E02","E03")
 if keys:partial("F06","Exact historical candidate tile list linked; true complete composition not certified.","E01","E02")
 if fullgrid or hist.get("F07_F18_relationship_candidate"):partial("F07","Grid/relationship evidence; map-matched variants "+str(len(mapgrid))+"; not all variants validated.","E02","E03")
 if observed:
  for g,reason in [("F08","Visible physical parts explicitly described; hidden parts unreviewed."),("F09","Part shapes described from original image, not hidden geometry."),("F10","Qualitative part proportions only; quantitative part dimensions not measured."),("F11","Depicted material/appearance only; actual part material unconfirmed."),("F12","Visible colors in direct description; not measured part palette."),("F14","Visible details; incomplete view."),("F18","Visible part position/connection; engine installation rules unverified."),("F20","Observed distinctive features; not identity certification."),("F21","Visible features provide reproduction leads, not validated design specification.")]:partial(g,reason,"VISUAL")
  if direct_obs:partial("F13","Explicit visible surface description; material physics unconfirmed.","VISUAL")
 if not observed and hist.get("F11_depicted_material_candidate"):partial("F11","Historical visual material candidate at tile level; not part-specific material.","E03")
 # raw drop materials alone do not qualify for F11 (part-level depicted material).
 if facing or hist.get("F15_orientation_candidate") or (preview and preview.get("other_view")):partial("F15","Raw Facing/historical direction or archive reference; actual orientation semantics unverified.","E02","E03")
 if len(vrefs)>1 or any(variants[v["variant_id"]][1]["members"] and any(m["raw_state_fields"] for m in variants[v["variant_id"]][1]["members"]) for v in vrefs):partial("F16","Direction/state attribute leads only; no automatic color/state/identity equivalence.","E02")
 if raw.get("저장소판정") in ("유형 명시","용량만 명시","간접 근거 후보") or f["raw_material_keys"] or any(wiki.get(z) for z in ("제작표면_원문","침대품질_원문","수납용량_원문","회수_도구","분해_도구")):partial("F17","Stored raw material/function/storage/tool evidence; runtime behavior not tested.","E01","E03")
 if not observed and (fullgrid or hist.get("F07_F18_relationship_candidate")):partial("F18","Grid/relationship clue, not actual installation or physical part joint verification.","E02","E03")
 # A is strictly scoped to the exported TMX evidence question, not a furniture count.
 if scope=="rosewood" and ar.get("placements"):partial("F19","All archived placements checked in E02; tile coordinates, not complete furniture instance counts.","E01","E02")
 elif found:partial("F19","D01 full TMX tile occurrence evidence; not complete object instances.","E01","E02")
 else:setg("F19","U","No linked candidate tile found in exported TMX tile-layer scope; not proof of game-wide absence.","E01")
 if not observed and (hist.get("F20_identity_candidate") or i["source_group_refs"]):partial("F20","Historical identity/name-group candidate only; distinctive features not verified.","E02","E03")
 if keys or reuse[k]:partial("F22","Exact candidate tile references and name/keyset reuse leads; identity not merged.","E01","E02","E03")
 partial("F23","Source rows and previous hold status preserved; no final certification.","E01","E02","E03")
 flags=[]
 def flag(c,cond):
  if cond:flags.append(c)
 flag("HELD_RECORD",scope=="held");flag("SHARED_KEYSET_DIFFERENT_NAME",k in name_diffs)
 flag("SHARED_KEYSET",bool(same_keys[k]));flag("SHARED_NAME",bool(same_names[k]))
 flag("UNLINKED_SOURCE_NAME",not i["source_group_refs"]);flag("MULTIPLE_SOURCE_GROUPS",len(i["source_group_refs"])>1)
 flag("AMBIGUOUS_VARIANT",any(v["status"]=="AMBIGUOUS_GRID_GROUP" for v in vrefs))
 flag("UNRESOLVED_DIRECTION_GROUP",any(v["status"]=="UNRESOLVED_MULTIPLE_OR_UNSPECIFIED" for v in vrefs))
 flag("INCOMPLETE_CANDIDATE_GRID",any(v["status"]=="UNIQUE_CONNECTED_GRID_CANDIDATE" and not v["all_variant_keys_in_candidate"] for v in vrefs))
 flag("GRID_NO_MATCH_IN_14_CELLS",bool(fullgrid) and not mapgrid)
 flag("SOURCE_PROPERTY_DIFFERENCE",any("ALL_SOURCE_EXPLICIT_PROPERTY_DISAGREEMENT" in tilegap[t]["review_flags"] for t in keys))
 flag("HISTORICAL_TILE_HELD",any("HISTORICAL_HELD" in tilegap[t]["review_flags"] for t in keys))
 flag("IMAGE_MISSING_OR_UNRESOLVED",len(measured)!=len(keys) or not nonempty)
 flag("TRANSPARENT_IMAGE_REFERENCE",any(metrics[t][0]["alpha_nonzero_pixels"]==0 for t in measured) or any(archmetrics[t][0]["alpha_nonzero_pixels"]==0 for t in arefs))
 flag("NO_MAP_TILE_FOUND",not found)
 flag("E02_AC_VISUAL_SPLIT",k in {"WIKI:PZW-0073","WIKI:PZW-0074","WIKI:PZW-0075","RW-001"})
 flag("E03_CRATE_VISUAL_DIFFERENCE",k in {"WIKI:PZW-0496","RW-417"})
 flag("NO_DIRECT_PHYSICAL_PART_REVIEW",not observed)
 flag("EXACT_NAME_KEYSET_REUSE_LEAD",bool(reuse[k]))
 # Distinguish actual conflict review candidates from benign shared names/keysets.
 conflict_codes={"HELD_RECORD","SHARED_KEYSET_DIFFERENT_NAME","AMBIGUOUS_VARIANT","INCOMPLETE_CANDIDATE_GRID","SOURCE_PROPERTY_DIFFERENCE","HISTORICAL_TILE_HELD","TRANSPARENT_IMAGE_REFERENCE","E02_AC_VISUAL_SPLIT","E03_CRATE_VISUAL_DIFFERENCE"}
 conflicts=sorted(conflict_codes&set(flags))
 route="P0_HELD_OR_CONFLICT_REVIEW" if conflicts else "P1_IMAGE_OR_IDENTITY_GAP" if "IMAGE_MISSING_OR_UNRESOLVED" in flags or "UNLINKED_SOURCE_NAME" in flags else "P2_REUSE_REVIEWED_ARCHIVE_LEAD" if not observed and any(j in rw_reviewed or j in direct for j in reuse[k]) else "P3_DIRECT_VISUAL_DETAIL_GAP" if observed else "P4_MAP_OR_ARCHIVE_VISUAL_RESEARCH" if found or scope=="rosewood" else "P5_NONMAP_RESEARCH"
 for s in (scope,"all"):
  routes[s][route]+=1;flags_count[s].update(flags)
  for g in FIELDS:coverage[s][g][states[g]]+=1
 if scope=="catalog":categories[raw.get("분류","")][route]+=1
 rec={"id":k,"scope":scope,"name":i["name"],"historical_status":i["status"],"tile_keys":keys,"found_tile_keys":found,"measured_tile_keys":measured,"nonempty_measured_keys":nonempty,"archive_image_refs":arefs,"complete_grid_variant_refs":[v["variant_id"] for v in fullgrid],"map_matched_grid_variant_refs":[v["variant_id"] for v in mapgrid],"facing_candidates":facing,"reuse_exact_name_keyset_ids":sorted(reuse[k]),"shared_name_refs":same_names[k],"shared_keyset_refs":same_keys[k],"field_states":states,"field_reasons":reasons,"field_evidence_kinds":evidence,"source_refs":refs,"flags":flags,"conflict_review_flags":conflicts,"primary_route":route,"applicability":"No automatic N/A","new_certification":False}
 if k in {"WIKI:PZW-0118","WIKI:PZW-0085","WIKI:PZW-0496","WIKI:PZW-0074","RW-029","RW-408","RW-417","RW-001"}:examples[k]=rec
 if conflicts:f03.append({"id":k,"scope":scope,"flags":conflicts,"source_refs":refs})
 f02.append({"id":k,"scope":scope,"route":route,"name":i["name"],"missing_or_partial_fields":[g for g in FIELDS if states[g]!="A"],"reuse_leads":sorted(reuse[k])})
 return rec
with gzip.open(O/"furniture_gap_inventory.jsonl.gz","wt",encoding="utf-8") as out,(O/"F02_F03_priority_queue.csv").open("w",encoding="utf-8",newline="") as q:
 w=csv.writer(q);w.writerow(["id","scope","name","primary_route","flags","conflict_review_flags","reuse_leads",*FIELDS])
 for k in sorted(src):
  r=process(k);out.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n")
  w.writerow([k,r["scope"],r["name"],r["primary_route"],"|".join(r["flags"]),"|".join(r["conflict_review_flags"]),"|".join(r["reuse_exact_name_keyset_ids"]),*(r["field_states"][g] for g in FIELDS)])
for s,n in [("catalog",2197),("held",34),("rosewood",430),("all",2661)]:
 assert sum(routes[s].values())==n and all(sum(coverage[s][g].values())==n for g in FIELDS)
assert len(f02)==2661 and len({x["id"] for x in f02})==2661
write("FIELD_COVERAGE.json",coverage);write("FIELD_RULES.json",{"names":dict(zip(FIELDS,NAMES)),"states":{"P":"Partial evidence, not complete","N":"Not reviewed as dedicated information","U":"Checked limited source; unknown","A":"Sufficient scoped answer (not assigned by this triage)"},"limits":"Conservative evidence availability; not official C04 contract conformance. No automatic N/A or certification. F11 excludes raw drop materials alone. F19 is partial because tile placement is not object count. F08-10 require actual part observation. F21 direct visual leads only."})
write("EXAMPLES.json",examples);write("F03_REVIEW_LEADS.json",f03);write("CATEGORY_ROUTES.json",categories)
summary={"unit":"E04","status":"GAP_INVENTORY_COMPLETE_CONDITIONAL","source_ref":load(E/"SUMMARY.json")["source_ref"],"records":2661,"catalog":2197,"held":34,"rosewood":430,"field_assessments":2661*23,"coverage":coverage,"primary_routes":routes,"flags":flags_count,"exact_name_keyset_reuse_catalog":sum(bool(reuse[k]) for k in cat),"exact_name_keyset_reuse_rw":sum(bool(reuse[k]) for k in rw),"catalog_with_reviewed_rw_reuse_lead":sum(any(j in rw_reviewed for j in reuse[k]) for k in cat),"F03_review_lead_records":len(f03),"new_certifications":0,"merged_ids":0,"limits":"Research IDs may overlap, not unique physical furniture. Existing evidence links, not completed semantic research. F02 includes all records; F03 leads overlap. No new direct visual review or actual 3D dimensions. Priority is provisional. C04 original contract and C05 full artifact import pending."}
write("SUMMARY.json",summary);print("E04 SUMMARY",json.dumps({k:v for k,v in summary.items() if k!="coverage"},ensure_ascii=False),flush=True)
