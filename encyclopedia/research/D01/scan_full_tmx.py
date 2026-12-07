#!/usr/bin/env python3
"""D01: finish the fixed TMX tile-layer inventory without changing source data."""
import csv, gzip, hashlib, json, pathlib, collections, bisect, warnings, xml.etree.ElementTree as ET
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[3]
D=ROOT/"encyclopedia/research/D01"
MAP=ROOT/"B4220.3_MapExport_256/tmx"
OUT=D/"full_scan"
OUT.mkdir(exist_ok=True)
load=lambda n: json.loads((D/n).read_text(encoding="utf-8"))
inv=load("map_file_inventory.json")
src=load("source_inventory.json")
hist=load("v31_key_crosswalk.json")
prior=load("map_sample_scan.json")
assert inv["ref"]==src["source_ref"]==prior["source_ref"]
files=inv["files"]
assert len(files)==4914 and len({f["path"] for f in files})==len(files)
groups=collections.defaultdict(list)
for f in files: groups[f["sha"]].append(f)
assert len(groups)==4066
previous={r["sha"]:r for r in prior["results"]}
assert len(previous)==12 and set(previous)<=set(groups)
def keyset(d): return {f"{n}/{i}" for n,ids in d.items() for i in ids}
old=keyset(src["old_master"]["keys_by_tileset"])
v31=keyset(hist["keys_by_tileset"])
canonical=set(); alldef=set(); propertyful=set()
for s in src["sources"]:
 for t in s["sets"]:
  keys={f'{t["name"]}/{i}' for i in range(t["slots"])}
  alldef.update(keys)
  if s["path"].startswith("tiledef/"):canonical.update(keys)
assert len(old)==10042 and len(v31)==33600 and len(canonical)==61418 and len(alldef)==62162
pngnames={p["name"] for p in src["png"]}
def scan(f):
 raw=(MAP/f["path"]).read_bytes()
 sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
 if sha!=f["sha"] or len(raw)!=f["bytes"]:raise ValueError("blob mismatch")
 root=ET.fromstring(raw)
 if root.tag!="map" or (root.get("width"),root.get("height"))!=("256","256"):raise ValueError("unexpected map shape")
 sets=[]
 for t in root.findall("tileset"):
  name=t.get("name")
  if not name or t.get("source"):raise ValueError("external/unnamed tileset")
  image=t.find("image")
  cap=None
  if t.get("tilecount"):cap=int(t.get("tilecount"))
  elif image is not None and image.get("width") and image.get("height"):
   w,h=int(t.get("tilewidth")),int(t.get("tileheight"))
   m,s=int(t.get("margin","0")),int(t.get("spacing","0"))
   cap=((int(image.get("width"))-2*m+s)//(w+s))*((int(image.get("height"))-2*m+s)//(h+s))
  sets.append((int(t.get("firstgid")),name,cap))
 sets.sort()
 starts=[x[0] for x in sets]
 if len(starts)!=len(set(starts)):raise ValueError("duplicate firstgid")
 counts=collections.Counter(); samples={}; flagged=0; layers=0; ranges=collections.Counter()
 for j,l in enumerate(root.iter("layer")):
  layers+=1
  d=l.find("data")
  if d is None or d.get("encoding")!="csv" or d.get("compression") or list(d):raise ValueError("non-flat CSV layer")
  w,h=int(l.get("width",root.get("width"))),int(l.get("height",root.get("height")))
  if (w,h)!=(256,256):raise ValueError("unexpected layer shape")
  with warnings.catch_warnings():
   warnings.simplefilter("error")
   a=np.fromstring(d.text or "",dtype=np.int64,sep=",")
  if len(a)!=w*h or np.any(a<0) or np.any(a>0xffffffff):raise ValueError("invalid GID count or range")
  ix=np.flatnonzero(a)
  if not len(ix):continue
  v=a[ix]
  g=v & 0x0fffffff
  if np.any(g==0):raise ValueError("nonzero flags with zero GID")
  flagged+=int(np.count_nonzero(v!=g))
  unique,first,n=np.unique(g,return_index=True,return_counts=True)
  for gid,k,c in zip(unique.tolist(),first.tolist(),n.tolist()):
   pos=bisect.bisect_right(starts,gid)-1
   if pos<0:raise ValueError("GID without tileset")
   start,name,cap=sets[pos]; local=gid-start
   key=f"{name}/{local}"
   if cap is not None and local>=cap:ranges[key]+=c
   counts[key]+=c
   if key not in samples:
    i=int(ix[k]); samples[key]={"x":i%w,"y":i//w,"level":l.get("level","0"),"layer":l.get("name",""),"layer_index":j,"raw_gid":int(v[k])}
 return {"layers":layers,"placements":sum(counts.values()),"flagged":flagged,"counts":dict(counts),"samples":samples,"image_range_exceptions":dict(ranges)}
total=collections.Counter(); cells=collections.Counter(); first_sample={}; errors=[]; maprows=[]; ranges=collections.Counter()
direct=0; reused=0; covered=0; layers=0; placements=0; flagged=0
with gzip.open(OUT/"per_blob_tile_counts.csv.gz","wt",encoding="utf-8",newline="") as fh:
 writer=csv.writer(fh);writer.writerow(["blob_sha","representative_cell","tile_key","count_per_cell","sample_x","sample_y","level","layer","layer_index","raw_gid"])
 for idx,(sha,fs) in enumerate(sorted(groups.items()),1):
  f=fs[0]
  try:
   # Existing 12 source scans are reused; original Git blob identity fixes their inputs.
   if sha in previous:
    r=previous[sha];reused+=1;mode="REUSED_D01"
   else:
    r=scan(f);direct+=1;mode="NEW"
   assert sum(r["counts"].values())==r["placements"]
   assert set(r["counts"])==set(r["samples"])
   mult=len(fs)
   for key,c in r["counts"].items():
    s=r["samples"][key]
    writer.writerow([sha,f["path"],key,c,s["x"],s["y"],s["level"],s["layer"],s["layer_index"],s["raw_gid"]])
    total[key]+=c*mult;cells[key]+=mult
    first_sample.setdefault(key,(f["path"],sha,s))
   for key,c in r.get("image_range_exceptions",{}).items():ranges[key]+=c*mult
   for item in fs:maprows.append([item["path"],sha,mode,r["layers"],r["placements"],len(r["counts"]),""])
   covered+=mult; layers+=r["layers"]*mult;placements+=r["placements"]*mult;flagged+=r["flagged"]*mult
  except Exception as e:
   errors.append({"sha":sha,"cells":[x["path"] for x in fs],"error":str(e)})
   for item in fs:maprows.append([item["path"],sha,"FAILED",None,None,None,str(e)])
  if idx%100==0:print("PROGRESS",idx,"/",len(groups),"covered",covered,"used",len(total),"errors",len(errors),flush=True)
assert len(maprows)==len(files) and sum(total.values())==placements
with (OUT/"per_map.csv").open("w",encoding="utf-8",newline="") as fh:
 w=csv.writer(fh);w.writerow(["cell","blob_sha","status","layers","placements","distinct_keys","error"]);w.writerows(sorted(maprows))
used=set(total); universe=alldef|old|v31|used
with (OUT/"target_keys.csv").open("w",encoding="utf-8",newline="") as fh:
 w=csv.writer(fh);w.writerow(["tile_key","b42_definition","separate_or_b42_definition","v255","v31","named_png","map_status","placement_count","map_count","example_cell","blob_sha","x","y","level","layer","layer_index","raw_gid"])
 for k in sorted(universe):
  name=k.rsplit("/",1)[0]
  m=first_sample.get(k)
  w.writerow([k,int(k in canonical),int(k in alldef),int(k in old),int(k in v31),int(name in pngnames),"FOUND" if k in used else "NOT_FOUND_IN_SCANNED_SCOPE" if covered==len(files) else "INCOMPLETE_SCAN",total.get(k,0),cells.get(k,0),*( [m[0],m[1],*[m[2][x] for x in ["x","y","level","layer","layer_index","raw_gid"]]] if m else [""]*8)])
summary={"unit":"D01","source_ref":inv["ref"],"status":"PASS_MAP_TILE_LAYERS" if covered==len(files) and not errors else "PARTIAL","map_files":len(files),"unique_blobs":len(groups),"reused_blobs":reused,"new_success_blobs":direct,"covered_cells":covered,"failed_cells":len(files)-covered,"layers":layers,"placements":placements,"flagged":flagged,"used_keys":len(used),"used_in_b42_def":len(used&canonical),"used_in_all_def":len(used&alldef),"used_not_in_all_def":sorted(used-alldef),"used_not_v255":len(used-old),"used_not_v255_or_v31":len(used-old-v31),"b42_definition_not_found":len(canonical-used) if covered==len(files) else None,"all_definition_not_found":len(alldef-used) if covered==len(files) else None,"union_keys":len(universe),"history_keys":len(old|v31),"union_without_history":len(universe-old-v31),"image_range_exceptions_new_scan":dict(ranges),"errors":errors,"limits":"Tile layers only; tile-object GIDs, TBX, dynamic spawning, PNG pixel-level matching, exact game build completeness not assessed. Original definitions remain separate. No game-wide completion percentage."}
(OUT/"SUMMARY.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
print("D01 SUMMARY",json.dumps({k:v for k,v in summary.items() if k not in ("errors","image_range_exceptions_new_scan")},ensure_ascii=False),flush=True)
