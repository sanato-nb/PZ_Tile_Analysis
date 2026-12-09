#!/usr/bin/env python3
"""Stage 2-1 only. Import the original catalog into an exact copy of the V3.1 blank DB."""
import base64, collections, csv, hashlib, json, pathlib, sqlite3, zipfile, zlib, time
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/"step21_output"
REV="b595589c366eb4d94829106e9f8a05c0046e8ae4"
REPO="sanato-nb/PZ_Tile_Analysis"
P="analysis/current/v259"
PRIOR="review/v255_latest_integrated_10042_2026-10-30/MASTER_ALL_10042_LATEST_PREFERRED.csv"
SRC_SHA="dd3bbf980e92734369456aa0c7226825e940acc6d29156c8c5ab443a40e1408a"
BLANK_SHA="43f2c4312763a39b4b5a4697d2f41d160ef235ff1a68182a60bad330a914d9f9"
BLANK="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"
def sha(b): return hashlib.sha256(b).hexdigest()
def j(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def main():
    OUT.mkdir(exist_ok=False)
    (OUT/"data").mkdir()
    zip_path=ROOT/P/"PZ_v259_full_SQLite.zip"
    with zipfile.ZipFile(zip_path) as z:
        assert z.testzip() is None
        members=[n for n in z.namelist() if n.endswith(".sqlite")]
        assert len(members)==1
        raw=z.read(members[0])
    assert sha(raw)==SRC_SHA,sha(raw)
    tmp=OUT.parent/"source_v259_verified.sqlite"
    assert not tmp.exists()
    tmp.write_bytes(raw)
    src=sqlite3.connect(tmp.resolve().as_uri()+"?mode=ro",uri=True)
    src.row_factory=sqlite3.Row
    assert src.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    expected={"source_files":7,"source_tilesets":616,"source_slots":73644,"source_attributes":195265,"image_atlases":406,"image_cells":47796}
    count=lambda c,t:c.execute("select count(*) from "+t).fetchone()[0]
    assert {t:count(src,t) for t in expected}==expected
    print("Verified original SQLite",expected,flush=True)
    db_path=OUT/"data/encyclopedia.sqlite"
    blank=zlib.decompress(base64.b64decode(BLANK))
    assert sha(blank)==BLANK_SHA
    db_path.write_bytes(blank)
    db=sqlite3.connect(db_path)
    db.execute("pragma foreign_keys=on")
    original_schema=db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()
    assert db.execute("pragma user_version").fetchone()[0]==2
    tables=["entries","facts","relations","images","sources","evidence","aliases"]
    assert all(count(db,t)==0 for t in tables)
    with (ROOT/PRIOR).open(encoding="utf-8-sig",newline="") as f:
        prior_rows=list(csv.DictReader(f))
    prior={(r["tile_set_name"],int(r["local_id"])) for r in prior_rows}
    assert len(prior_rows)==len(prior)==10042
    keys={(r[0],r[1]) for r in src.execute("select distinct name,local_id from source_slots")}
    assert len(keys)==61418 and len(keys&prior)==10039 and len(prior-keys)==3
    assert len({n+"/"+str(i) for n,i in keys})==len(keys)
    def add_source(label,path,locator=None,digest=None):
        return db.execute("insert into sources(label,repository,revision,path,locator,sha256) values(?,?,?,?,?,?)",(label,REPO,REV,path,locator,digest)).lastrowid
    catalog=add_source("v259 original SQLite",P+"/PZ_v259_full_SQLite.zip",members[0],SRC_SHA)
    prior_id=add_source("v255 historical key membership only",PRIOR,None,sha((ROOT/PRIOR).read_bytes()))
    files={}
    for r in src.execute("select * from source_files order by file"):
        files[r["file"]]=add_source(r["file"],"tiledef/tiledef.zip",j(dict(r)),r["sha256"])
    def ev(e,s,l,b="original",note=None):
        return db.execute("insert into evidence(entry_id,source_id,locator,note,basis) values(?,?,?,?,?)",(e,s,j(l),note,b)).lastrowid
    def fact(e,ev_id,field,v,state="known"):
        db.execute("insert into facts(entry_id,section,field,value_json,state,evidence_id) values(?,'original',?,?,?,?)",(e,field,j(v) if v is not None else None,state if v is not None else "not_recorded",ev_id))
    conflicts={(r[0],r[1],r[2]) for r in src.execute("select name,local_id,attribute from source_attributes group by name,local_id,attribute having count(distinct value)>1")}
    assert len(conflicts)==8
    names={ (r[0],r[1]):r[2] for r in src.execute("select name,local_id,min(value) from source_attributes where attribute='CustomName' group by name,local_id having count(distinct value)=1")}
    ids={}; cat_ev={}
    for key in sorted(keys):
        n,i=key; research=key in prior
        e=db.execute("insert into entries(kind,source_key,scope,original_name,status) values('tile',?,?,?,?)",(n+"/"+str(i),"research" if research else "reference",names.get(key),"not_recorded" if research else "original_only")).lastrowid
        ids[key]=e
        ce=ev(e,catalog,{"tileset":n,"local_id":i})
        cat_ev[key]=ce
        fact(e,ce,"tileset",n);fact(e,ce,"local_id",i)
        if research: ev(e,prior_id,{"tileset":n,"local_id":i},note="Existing research membership only; identity/status deferred to 2-2.")
    layouts={(r["name"],r["source_file"]):dict(r) for r in src.execute("select * from source_tilesets")}
    slot_evs={};seen_layouts=set()
    for r in src.execute("select * from source_slots order by name,local_id,source_file"):
        n,i,f=r["name"],r["local_id"],r["source_file"];e=ids[n,i]
        evidence=ev(e,files[f],dict(r));slot_evs[n,i,f]=evidence
        layout=layouts[n,f];seen_layouts.add((n,f))
        fact(e,evidence,"TileDef.source_slot",{"slot":dict(r),"tileset_definition":layout})
    assert seen_layouts==set(layouts)
    for r in src.execute("select * from source_attributes order by name,local_id,source_file,attribute"):
        n,i,f,a,v=(r[k] for k in ("name","local_id","source_file","attribute","value"))
        fact(ids[n,i],slot_evs[n,i,f],"TileDef.attribute:"+a,v,"conflict" if (n,i,a) in conflicts else "known")
    atlases={r["png_path"]:dict(r) for r in src.execute("select * from image_atlases")}
    # The source's exact cell data, without the four v255 semantic columns.
    cols=[r[1] for r in src.execute("pragma table_info(image_cells)") if not r[1].startswith("v255_")]
    linked=0; unlinked=[]; linked_keys=set(); visible=collections.Counter()
    for row in src.execute("select "+",".join(cols)+" from image_cells order by png_path,grid_id"):
        r=dict(row);a=atlases[r["png_path"]];visible[r["has_visible_pixels"]]+=1
        if r["link_status"]!="SOURCE_SLOT_LINKED_GRID_VERIFIED":
            unlinked.append(r);continue
        key=(r["tileset"],r["local_id"]);e=ids[key];linked_keys.add(key);linked+=1
        ce=ev(e,catalog,{"png_path":r["png_path"],"grid_id":r["grid_id"]},"calculation","Existing v259 grid mapping, not official object identity certification.")
        fact(e,ce,"PNG.original_grid",{"cell":r,"atlas":a})
        # Asset itself is not copied. Rectangle is the existing grid calculation.
        db.execute("insert into images(entry_id,original_path,label,x,y,width,height,status,evidence_id) values(?,?,?,?,?,?,?,'missing',?)",(e,r["png_path"],"v259 original grid "+str(r["grid_id"]),r["column_index"]*a["cell_width"],r["row_index"]*a["cell_height"],a["cell_width"],a["cell_height"],ce))
    assert linked==47100 and len(linked_keys)==47036 and len(unlinked)==696
    assert dict(visible)=={1:34090,0:13706}
    # Unmapped records have no invented Local ID. Preserve separately as existing policy requires.
    (OUT/"unlinked_original_cells.jsonl").write_text("".join(j({"cell":r,"atlas":atlases[r["png_path"]]})+"\n" for r in unlinked),encoding="utf-8")
    (OUT/"original_atlases.jsonl").write_text("".join(j(a)+"\n" for a in atlases.values()),encoding="utf-8")
    (OUT/"v255_keys_deferred_to_2_2.json").write_text(j(sorted(prior-keys)),encoding="utf-8")
    db.commit()
    assert db.execute("pragma integrity_check").fetchone()[0]=="ok"
    assert db.execute("pragma foreign_key_check").fetchall()==[]
    assert db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()==original_schema
    # Independent exact-content comparison, not merely count equality.
    assert set(db.execute("select source_key from entries"))=={(n+"/"+str(i),) for n,i in keys}
    actual_slots=set()
    for val, in db.execute("select value_json from facts where field='TileDef.source_slot'"):
        v=json.loads(val);s=v["slot"];assert v["tileset_definition"]==layouts[s["name"],s["source_file"]]
        actual_slots.add((s["name"],s["local_id"],s["source_file"]))
    assert actual_slots=={tuple(r) for r in src.execute("select name,local_id,source_file from source_slots")}
    actual_attrs=set()
    for field,val,loc,state in db.execute("select f.field,f.value_json,e.locator,f.state from facts f join evidence e on e.id=f.evidence_id where f.field like 'TileDef.attribute:%'"):
        l=json.loads(loc);a=field.removeprefix("TileDef.attribute:");n,i=l["name"],l["local_id"]
        assert state==("conflict" if (n,i,a) in conflicts else "known")
        actual_attrs.add((n,i,a,json.loads(val),l["source_file"]))
    assert actual_attrs=={tuple(r) for r in src.execute("select name,local_id,attribute,value,source_file from source_attributes")}
    actual_cells={}
    for val, in db.execute("select value_json from facts where field='PNG.original_grid'"):
        v=json.loads(val);r=v["cell"];assert v["atlas"]==atlases[r["png_path"]]
        k=(r["png_path"],r["grid_id"]);assert k not in actual_cells;actual_cells[k]=r
    for line in (OUT/"unlinked_original_cells.jsonl").read_text(encoding="utf-8").splitlines():
        v=json.loads(line);r=v["cell"];assert v["atlas"]==atlases[r["png_path"]];k=(r["png_path"],r["grid_id"]);assert k not in actual_cells;actual_cells[k]=r
    assert actual_cells=={(r["png_path"],r["grid_id"]):dict(r) for r in src.execute("select "+",".join(cols)+" from image_cells")}
    assert count(db,"entries")==61418 and count(db,"images")==47100
    assert db.execute("select count(*) from facts where field like 'TileDef.attribute:%'").fetchone()[0]==195265
    assert db.execute("select count(*) from facts where field='TileDef.source_slot'").fetchone()[0]==73644
    assert db.execute("select count(*) from facts where section!='original'").fetchone()[0]==0
    assert db.execute("select count(*) from entries where scope='research'").fetchone()[0]==10039
    assert db.execute("select count(*) from entries where identity_text is not null or category is not null or display_name is not null").fetchone()[0]==0
    counts={t:count(db,t) for t in tables}
    scopes=dict(db.execute("select scope,count(*) from entries group by scope"))
    db.close();src.close()
    report={"stage":"2-1","schema_version":2,"source_revision":REV,"source_sqlite_sha256":SRC_SHA,"framework_blank_sha256":BLANK_SHA,"output_sqlite_sha256":sha(db_path.read_bytes()),"source_rows":expected,"target_rows":counts,"scope_counts":scopes,"source_keys":len(keys),"source_slots_exact":len(actual_slots),"source_properties_exact":len(actual_attrs),"source_png_cells_exact":len(actual_cells),"source_atlases_exact":len(atlases),"linked_cells":linked,"unlinked_cells_ledger":len(unlinked),"linked_keys":len(linked_keys),"unlinked_keys":len(keys-linked_keys),"conflicting_properties":len(conflicts),"v255_membership_only":len(prior&keys),"v255_absent_deferred":len(prior-keys),"integrity":"ok","foreign_key_violations":0,"schema_unchanged":True,"identity_imported":False,"image_assets_copied":False}
    (OUT/"STEP_2_1_REPORT.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (OUT/"README_IMPORT.md").write_text("Stage 2-1 overlay for existing V3.1 framework. Replace only a COPY of data/encyclopedia.sqlite after checking SHA-256 and keep ledgers/report beside it. Do not overwrite original framework. Image files not copied; identity and verdicts deferred to 2-2. Missing image status means local asset not yet installed, not missing upstream PNG. Unlinked cells are preserved without invented tile IDs. Original catalog is unchanged. The 3 historical unmatched keys are deferred to 2-2.\\n",encoding="utf-8")
    (OUT/"import_v259_stage21.py").write_bytes(pathlib.Path(__file__).read_bytes())
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
    tmp.unlink()
if __name__=="__main__":main()
