#!/usr/bin/env python3
"""E03: link historical geometry and material evidence; measure source-image alpha, not physical dimensions."""
import collections as C,gzip,hashlib,io,json,pathlib,subprocess,zipfile
from PIL import Image,ImageDraw
ROOT=pathlib.Path(__file__).resolve().parents[3]; D=ROOT/"encyclopedia/research"; E=D/"E01/results"; A=D/"E02/results"; O=D/"E03/results";O.mkdir(parents=True,exist_ok=True)
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def write(n,v):(O/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def readgz(p):
 with gzip.open(p,"rt",encoding="utf-8") as f:
  for l in f:yield json.loads(l)
def gz(n,rows):
 p=O/n;c=0
 with gzip.open(p,"wt",encoding="utf-8") as f:
  for r in rows:f.write(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n");c+=1
 return {"file":n,"rows":c,"bytes":p.stat().st_size,"sha256":sha(p.read_bytes())}
for base in (E,A):
 for x in load(base/"SUMMARY.json")["exports"]:assert sha((base/x["file"]).read_bytes())==x["sha256"]
c=list(readgz(E/"furniture_candidate_sources.jsonl.gz"));h=list(readgz(E/"held_candidate_sources.jsonl.gz"));rw=list(readgz(E/"rosewood_430_sources.jsonl.gz"))
assert (len(c),len(h),len(rw))==(2197,34,430)
ei={x["id"]:x for n in ("candidate_identity_links.jsonl.gz","rosewood_identity_links.jsonl.gz") for x in readgz(A/n)}
assert len(ei)==2661
wanted=set().union(*(set(x["tile_keys"]) for x in ei.values()))
hist={}; nread=0
fields={"T02_identity_candidate":"F20_identity_candidate","T05_visible_features":"F04_F09_F14_historical_description","T06_color_description":"F12_color_candidate","T07_material_candidate":"F11_depicted_material_candidate","T08_surface_description":"F13_surface_candidate","T09_orientation_candidate":"F15_orientation_candidate","T10_part_role_candidate":"F06_F07_tile_role_not_physical_parts","T11_relationship_candidate":"F07_F18_relationship_candidate"}
for sh in load(D/"D03/results/SHARDS.json"):
 p=D/"D03/results"/sh["file"];assert sha(p.read_bytes())==sh["sha256"]
 n=0
 for n,r in enumerate(readgz(p),1):
  nread+=1;k=r["source_key"]
  if k not in wanted:continue
  hist[k]={"source_key":k,"d03_locator":{"shard":sh["file"],"line":n},"historical_text":{fields[g]:v for g,v in r["historical_field_candidates"].items() if g in fields},"raw_material_attributes":r["b42_selected_attribute_values"].get("T07_raw_material",{}),"raw_disagreements":r["raw_disagreement_fields"]}
 assert n==sh["rows"]
assert nread==62189
# Alpha bounds are image measurements only. Opaque auxiliary masks and shadows are retained.
def measure(im):
 rgba=im.convert("RGBA");a=rgba.getchannel("A");h=a.histogram();bb=a.getbbox();bb128=a.point(lambda v:255 if v>=128 else 0).getbbox()
 w,ht=im.size
 return {"image_wh":[w,ht],"source_mode":im.mode,"alpha_nonzero_pixels":sum(h[1:]),"alpha_ge128_pixels":sum(h[128:]),"alpha_nonzero_bbox_xyxy":list(bb) if bb else None,"alpha_ge128_bbox_xyxy":list(bb128) if bb128 else None,"bbox_width_height_ratio":round((bb[2]-bb[0])/(bb[3]-bb[1]),6) if bb else None,"alpha_present_in_source":"A" in im.getbands() or "transparency" in im.info,"limits":"Image projection including masks/shadows/stray pixels; not physical shape segmentation or 3D size."}
audit=load(D/"D04/results/PNG_AUDIT.json");normal={pathlib.PurePosixPath(x["path"]).stem:x for x in audit if x["alpha_scan"]=="NORMAL_GRID_ALPHA_CHECK"}
byname=C.defaultdict(list)
for k in wanted:byname[k.rsplit("/",1)[0]].append(k)
metrics={};sheets=[]
for name,keys in sorted(byname.items()):
 a=normal.get(name)
 if not a:continue
 raw=(ROOT/a["path"]).read_bytes();assert gitsha(raw)==a["blob_sha"]
 with Image.open(io.BytesIO(raw)) as im:
  im.load();w,ht=im.size;assert (w,ht)==(a["width"],a["height"]);cols=w//128
  for k in keys:
   i=int(k.rsplit("/",1)[1])
   if i<0 or i>=cols*(ht//256):continue
   x=i%cols*128;y=i//cols*256;crop=im.crop((x,y,x+128,y+256))
   metrics[k]={"path":a["path"],"blob_sha":a["blob_sha"],"crop_xywh":[x,y,128,256],**measure(crop)}
 sheets.append(a["path"])
obs=load(D/"E03/direct_visual_cases.json");ob={x["id"]:x for x in obs["entries"]}
for x in ob.values():
 assert set(x["sheet"]+"/"+str(i) for i in x["ids"])==set(ei[x["id"]]["tile_keys"])
 assert all(metrics[t["key"]]["blob_sha"]==x["sha"] and metrics[t["key"]]["crop_xywh"]==t["xywh"] for t in x["crop_rects"])
# Original historical archive, actual bytes; not a new drawing. Preserve all measurements and original refs.
RWREF="774df7a358e4ae4660ce319e50af4025ee87430f";RWPATH="rosewood_furniture/2026-11-03/rosewood_original_430.zip"
subprocess.run(["git","fetch","--depth=1","--filter=blob:none","origin",RWREF],cwd=ROOT,check=True)
raw=subprocess.check_output(["git","show",RWREF+":"+RWPATH],cwd=ROOT)
assert sha(raw)==load(E/"ROSEWOOD_ARCHIVE_SUMMARY.json")["sha256"] and gitsha(raw)=="b8b67906c0a53856d2449e2637b84bc1895c05be"
mem={x["path"]:x for x in readgz(E/"rosewood_archive_member_inventory.jsonl.gz")}
rwmeasure={};review=[]
with zipfile.ZipFile(io.BytesIO(raw)) as z:
 assert z.testzip() is None
 assert {x["rw_id"]:x for x in json.loads(z.read("catalog.json"))}=={x["rw_id"]:x["archive_raw"] for x in rw}
 for n,m in mem.items():
  if not n.lower().endswith(".png"):continue
  b=z.read(n);assert sha(b)==m["sha256"]
  with Image.open(io.BytesIO(b)) as im:im.load();rwmeasure[n]={"path":n,"sha256":m["sha256"],**measure(im)}
 assert len(rwmeasure)==2740
 # selected exact original preview images, displayed later for direct semantic review.
 chosen=[]
 for x in rw:
  r=x["archive_raw"]
  if r["name"] in ("Blue Bed","Green Dinner Chair","Washing Machine","White Sink","White Toilet","Antique Outdoor Lamp","Wooden Crate"):
   chosen.append(r)
 chosen=chosen[:12]
 # image sheet solely copies original previews, no fabricated geometry. labels outside image.
 for batch in range(0,len(chosen),4):
  chunk=chosen[batch:batch+4];canvas=Image.new("RGB",(880,320*len(chunk)),(232,232,232));draw=ImageDraw.Draw(canvas)
  for j,r in enumerate(chunk):
   imgs=r["images"];label=r["rw_id"]+" "+r["name"];draw.text((8,320*j+5),label,fill=(0,0,0))
   for col,k in enumerate(("front","other_view")):
    n=imgs.get(k)
    if not isinstance(n,str) or not n:continue
    with Image.open(io.BytesIO(z.read(n))) as im:
     im=im.convert("RGBA");im.thumbnail((420,280),Image.Resampling.NEAREST);canvas.paste(im,(col*440+8,320*j+30),im)
    draw.text((col*440+8,320*j+18),k,fill=(0,0,0))
   review.append({"rw_id":r["rw_id"],"name":r["name"],"front":imgs.get("front"),"other_view":imgs.get("other_view"),"other_view_status":imgs.get("other_view_status"),"sheet":"review_original_previews_%02d.png"%(batch//4+1)})
  canvas.save(O/("review_original_previews_%02d.png"%(batch//4+1)))
write("PREVIEW_REVIEW_INDEX.json",review)
counts={s:C.Counter() for s in ("catalog","held","rosewood")}
examples={}
def entry(x,id,scope):
 q=ei[id];keys=q["tile_keys"];cnt=counts[scope];cnt["records"]+=1
 links=[];groups=C.defaultdict(lambda:C.defaultdict(set));material_keys=set()
 for k in keys:
  t=hist.get(k);m=metrics.get(k)
  links.append({"key":k,"historical_source":t,"measurement_ref":k if m else None})
  if t:
   for g,vs in t["historical_text"].items():
    for v in vs:groups[g][v["value"]].add(k)
   if t["raw_material_attributes"]:material_keys.add(k)
 for g in groups:cnt[g]+=1
 cnt["raw_material_attribute"]+=bool(material_keys);cnt["any_measured_sprite"]+=any(k in metrics for k in keys);cnt["all_measured_sprites"]+=bool(keys) and all(k in metrics for k in keys)
 cnt["any_nonempty_alpha"]+=any(metrics.get(k,{}).get("alpha_nonzero_pixels",0)>0 for k in keys)
 cnt["all_keys_have_history"]+=bool(keys) and all(hist.get(k,{}).get("historical_text") for k in keys)
 rwrefs=[]
 if scope=="rosewood":
  for path in x["image_evidence"].values():
   n=path["path"];assert n in rwmeasure;rwrefs.append(n)
  cnt["archive_image_refs"]+=bool(rwrefs)
 record={"id":id,"name":q["name"],"status":q["status"],"scope":scope,"tile_keys":keys,"source_group_refs":q["source_group_refs"],"historical_text_by_exact_value":{g:[{"verbatim":v,"tile_keys":sorted(ks)} for v,ks in sorted(vs.items())] for g,vs in groups.items()},"tile_evidence":links,"raw_material_keys":sorted(material_keys),"archive_image_measurement_refs":sorted(set(rwrefs)),"direct_visual_observation":ob.get(id),"physical_parts_state":"PARTIAL_DIRECT_VISUAL" if id in ob else "NOT_REVIEWED_AS_PHYSICAL_PARTS","part_ratio_state":"QUALITATIVE_DIRECT_VISUAL" if id in ob else "NOT_REVIEWED","limits":"Tile roles are not physical parts. Historical text may be conflicting or vague. Raw materials not actual visual materials. Image bounds include nonobject pixels and projection. No inference of actual 3D dimensions."}
 if id in ob or id in ("RW-029","RW-144","RW-386","WIKI:PZW-0118","WIKI:PZW-0150","WIKI:PZW-0062"):examples[id]={"name":q["name"],"historical_field_values":{g:[{"verbatim":v,"tile_keys":sorted(ks)} for v,ks in list(vs.items())[:5]] for g,vs in groups.items()},"raw_material_keys":sorted(material_keys),"measurements":{k:metrics[k] for k in keys if k in metrics},"direct_visual":ob.get(id),"archive_image_refs":record["archive_image_measurement_refs"]}
 return record
exports=[gz("tile_image_measurements.jsonl.gz",(dict(source_key=k,**v) for k,v in sorted(metrics.items()))),gz("rosewood_image_measurements.jsonl.gz",(v for _,v in sorted(rwmeasure.items()))),gz("furniture_form_evidence.jsonl.gz",(entry(x,x["candidate_id"],"catalog") for x in c)),gz("held_form_evidence.jsonl.gz",(entry(x,x["candidate_id"],"held") for x in h)),gz("rosewood_form_evidence.jsonl.gz",(entry(x,x["rw_id"],"rosewood") for x in rw))]
write("EXAMPLES.json",examples)
summary={"unit":"E03","status":"EVIDENCE_LINK_AND_MEASUREMENTS_PARTIAL_SEMANTIC","source_ref":obs["source_ref"],"candidate_count":len(c),"held_count":len(h),"rosewood_count":len(rw),"D03_keys_read":nread,"distinct_candidate_and_rw_tile_keys":len(wanted),"keys_with_D03_record":len(hist),"keys_with_image_measurement":len(metrics),"nonempty_measured_keys":sum(v["alpha_nonzero_pixels"]>0 for v in metrics.values()),"transparent_measured_keys":sum(v["alpha_nonzero_pixels"]==0 for v in metrics.values()),"source_png_sheets_measured":len(sheets),"archive_png_measured":len(rwmeasure),"archive_png_nonempty":sum(v["alpha_nonzero_pixels"]>0 for v in rwmeasure.values()),"counts_by_scope":{s:dict(v) for s,v in counts.items()},"direct_visual_cases":len(ob),"direct_visual_physical_parts":sum(len(x["parts"]) for x in ob.values()),"preview_review_count":len(review),"exports":exports,"new_certifications":0,"limits":"Original image alpha measurements only; physical part geometry and part sizes not automatically segmented. Four source sheet visual cases; archive preview sheets awaiting direct review. Not all 2197 semantic descriptions adjudicated. No C04 conformance or C05 artifact import."}
write("SUMMARY.json",summary);print("E03 SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
