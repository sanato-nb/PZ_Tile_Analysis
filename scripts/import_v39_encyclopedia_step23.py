#!/usr/bin/env python3
"""2-3 furniture original catalog: registry candidates only, no invented groups or links."""
import sqlite3, pathlib, json, hashlib, zipfile, shutil, collections, base64
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE=ROOT/"step22c_output"
OUT=ROOT/"step23_output"
REV="6498af8407817c131648b3dbe6af40e68ba96e7f"
REPO="sanato-nb/PZ_Tile_Analysis"
DIR="analysis/furniture_full_b42/2026-11-06/registry_map_v39"
PACK=ROOT/"furniture_v39"/DIR/"B42_FURNITURE_V39.zip"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
j=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
q=lambda x:'"'+x.replace('"','""')+'"'
def normalize(v):
    return {"__sqlite_blob_base64__":base64.b64encode(v).decode("ascii")} if isinstance(v,bytes) else v
def table(c,t):
    return [{k:normalize(v) for k,v in dict(r).items()} for r in c.execute("select * from "+q(t))]
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True);c.row_factory=sqlite3.Row;return c
def main():
    prev=json.loads((BASE/"STEP_2_2_C_REPORT.json").read_text())
    assert sha(BASE/"data/encyclopedia.sqlite")==prev["output_sha256"]=="fcfb0de3351837dc2a2ab6ddf4c2cecbb4e83775b5eff4593eae8682bef2b7bb"
    manifest=json.loads((PACK.parent/"MANIFEST.json").read_text())
    raw=ROOT/"v39_verified.sqlite"
    with zipfile.ZipFile(PACK) as z:
        assert z.testzip() is None
        name,=[n for n in z.namelist() if n.endswith(".sqlite")]
        with z.open(name) as a,raw.open("wb") as b:shutil.copyfileobj(a,b)
    h=ro(raw)
    assert h.execute("pragma integrity_check").fetchone()[0]=="ok" and not h.execute("pragma foreign_key_check").fetchall()
    reg=table(h,"registry_entry")
    groups=table(h,"furniture_group");tiles=table(h,"furniture_tile");wiki=table(h,"wiki_furniture")
    gb={r["group_id"]:r for r in groups};tb={r["source_key"]:r for r in tiles};wb={r["wiki_id"]:r for r in wiki}
    rb={r["entry_id"]:r for r in reg}
    assert len(rb)==len(reg)==manifest["registry_rows"]==2231
    assert collections.Counter(r["source_system"] for r in reg)=={"WIKI":1268,"B42_SOURCE":963} or (sum(r["source_system"]=="WIKI" for r in reg)==1268 and sum(r["source_system"]!="WIKI" for r in reg)==963)
    assert len(wb)==len(wiki)==1268
    assert len(tb)==len(tiles)==manifest["source_keys"]==8219
    assert len(gb)==len(groups)
    actual_groups={r["group_id"] for r in tiles}
    assert len(actual_groups)==manifest["source_groups"]==1852 and actual_groups<=set(gb)
    assert all(r["source_key"]==r["tileset"]+"/"+str(r["local_id"]) for r in tiles)
    assert all(r["game_object_confirmed"]==0 for r in groups)
    assert all(r["spatial_object_identity_verified"]==0 and r["minecraft_implementation"]=="UNDECIDED" for r in reg)
    assert all(r["wiki_id"] in wb for r in reg if r["source_system"]=="WIKI")
    assert all(r["source_group_id"] in actual_groups for r in reg if r["source_system"]!="WIKI")
    rg=table(h,"registry_entry_group");rt=table(h,"registry_entry_tile")
    assert all(r["entry_id"] in rb and r["source_group_id"] in actual_groups for r in rg)
    assert all(r["entry_id"] in rb and r["source_key"] in tb and tb[r["source_key"]]["group_id"]==r["source_group_id"] for r in rt)
    group_links=collections.defaultdict(list);tile_links=collections.defaultdict(list);wiki_imgs=collections.defaultdict(list);group_tiles=collections.defaultdict(list)
    for r in rg:group_links[r["entry_id"]].append(r)
    for r in rt:tile_links[r["entry_id"]].append(r)
    for r in tiles:group_tiles[r["group_id"]].append(r)
    for r in table(h,"wiki_image_tile"):wiki_imgs[r["wiki_id"]].append(r)
    assert {r["source_group_id"] for r in rg}==actual_groups
    assert {r["source_key"] for r in rt}==set(tb)
    shutil.copytree(BASE,OUT)
    p=OUT/"data/encyclopedia.sqlite";db=sqlite3.connect(p);db.execute("pragma foreign_keys=on")
    schema=db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()
    assert db.execute("select count(*) from entries where kind='furniture'").fetchone()[0]==0
    tile_ids=dict(db.execute("select source_key,id from entries where kind='tile'"))
    # Compare exact raw property tuples against v259 canonical tables in the furniture source DB.
    canonical={(r[0],int(r[1]),r[2],r[3],r[4]) for r in h.execute("select name,local_id,source_file,attribute,value from source_attributes")}
    assert len(canonical)<=195265 and h.execute("select count(*) from source_attributes").fetchone()[0]==195265
    for r in tiles:
        props=json.loads(r["raw_properties_with_source_json"])
        assert all((r["tileset"],r["local_id"],v["source_file"],k,v["value"]) in canonical for k,vs in props.items() for v in vs),r["source_key"]
    # Preserve physical source records once in a lossless ledger, while adding directly
    # queryable facts to each furniture registry entry. Group and tile links are
    # evidence-bearing raw facts only; actual graph relations are stage 2-5.
    selected=["registry_entry","wiki_furniture","wiki_image_tile","furniture_group","furniture_tile","registry_entry_group","registry_entry_tile","furniture_source_conflict","wiki_group_candidate"]
    ledger=OUT/"furniture_v39_original_rows.jsonl"
    led_counts={}
    with ledger.open("w",encoding="utf-8") as f:
        for t in selected:
            rr=table(h,t);led_counts[t]=len(rr)
            for r in rr:f.write(j({"table":t,"row":r})+"\n")
    # Keep raw source row and origin distinct from prior semantic judgement.
    sources={}
    for t in selected:
        sources[t]=db.execute("insert into sources(label,repository,revision,path,locator,sha256) values(?,?,?,?,?,?)",("v39 "+t,REPO,REV,DIR+"/B42_FURNITURE_V39.zip",t,sha(raw))).lastrowid
    expected=collections.Counter();fact_counts=collections.Counter()
    def insert(e,k,t,r):
        loc=j({"table":t,"entry_id":k,"key":{x:r[x] for x in ("entry_id","wiki_id","group_id","source_group_id","source_key","part_index","attribute") if x in r}})
        basis="original" if t in ("wiki_furniture","furniture_tile","wiki_image_tile","furniture_source_conflict") else "not_recorded"
        ev=db.execute("insert into evidence(entry_id,source_id,locator,note,basis) values(?,?,?,?,?,?)",(e,sources[t],loc,"Existing v39 source record; grouping and identity are not game-certified.",basis)).lastrowid
        val=j(r)
        db.execute("insert into facts(entry_id,section,field,value_json,state,evidence_id) values(?,'original',?,?,?,?)",(e,"v39."+t,val,"conflict" if t=="furniture_source_conflict" else "known",ev))
        expected[(k,t,val)]+=1;fact_counts[t]+=1
    conflicts=collections.defaultdict(list)
    for r in table(h,"furniture_source_conflict"):conflicts[r["source_key"]].append(r)
    wc=collections.defaultdict(list)
    for r in table(h,"wiki_group_candidate"):wc[r["wiki_id"]].append(r)
    for k,r in sorted(rb.items()):
        # Name/category fields are direct registry metadata, not a newly verified identity.
        e=db.execute("insert into entries(kind,source_key,scope,display_name,original_name,category,status) values('furniture',?,'research',?,?,?,'original_only')",(k,r["display_name"],wb[r["wiki_id"]]["name"] if r["source_system"]=="WIKI" else r["display_name"],r["category"] or None)).lastrowid
        insert(e,k,"registry_entry",r)
        if r["wiki_id"] in wb:
            insert(e,k,"wiki_furniture",wb[r["wiki_id"]])
            for x in wiki_imgs[r["wiki_id"]]:insert(e,k,"wiki_image_tile",x)
            for x in wc[r["wiki_id"]]:insert(e,k,"wiki_group_candidate",x)
        # Include synthetic wiki-only source placeholder as an original source record, not a distinct furniture candidate.
        gids={x["source_group_id"] for x in group_links[k]}|{x["group_id"] for x in wc[r["wiki_id"]]}
        for g in sorted(gids):insert(e,k,"furniture_group",gb[g])
        for x in group_links[k]:insert(e,k,"registry_entry_group",x)
        for x in tile_links[k]:
            insert(e,k,"registry_entry_tile",x)
            insert(e,k,"furniture_tile",tb[x["source_key"]])
            for z in conflicts[x["source_key"]]:insert(e,k,"furniture_source_conflict",z)
    db.commit()
    got=collections.Counter((k,f.removeprefix("v39."),v) for k,f,v in db.execute("select e.source_key,f.field,f.value_json from facts f join entries e on e.id=f.entry_id where e.kind='furniture'"))
    assert got==expected
    # Independently compare ledger source multiset to exact rows read from v39 again.
    check=collections.Counter()
    with ledger.open(encoding="utf-8") as f:
        for line in f:
            d=json.loads(line);check[d["table"],j(d["row"])]+=1
    original=collections.Counter((t,j(r)) for t in selected for r in table(h,t))
    assert check==original
    assert db.execute("select count(*) from entries where kind='furniture'").fetchone()[0]==2231
    assert set(r[0] for r in db.execute("select source_key from entries where kind='furniture'"))==set(rb)
    assert db.execute("select count(*) from entries where kind='furniture' and identity_text is not null").fetchone()[0]==0
    db.execute("attach database ? as baseline",(str(BASE/"data/encyclopedia.sqlite"),))
    for t in ["entries","facts","evidence","sources","images","relations","aliases"]:
        cols=",".join(q(x[1]) for x in db.execute("pragma main.table_info("+t+")"))
        assert not db.execute("select "+cols+" from baseline."+t+" except select "+cols+" from main."+t+" limit 1").fetchone(),t
    assert db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()==schema
    assert db.execute("pragma integrity_check").fetchone()[0]=="ok" and not db.execute("pragma foreign_key_check").fetchall()
    target={t:db.execute("select count(*) from "+t).fetchone()[0] for t in ["entries","facts","evidence","sources","images","relations","aliases"]}
    inventory=[]
    for n,typ in h.execute("select name,type from sqlite_master where type in ('table','view') and name not like 'sqlite_%' order by name"):
        inventory.append({"table":n,"type":typ,"rows":h.execute("select count(*) from "+q(n)).fetchone()[0],"columns":[x[1] for x in h.execute("pragma table_info("+q(n)+")")],"stage":"2-3" if n in selected else "2-4/2-5/2-6/2-7 or original duplicate; review before import"})
    db.close();h.close()
    result={"stage":"2-3","source_revision":REV,"source_zip_sha256":sha(PACK),"source_sqlite_sha256":sha(raw),"base_sha256":prev["output_sha256"],"output_sha256":sha(p),"registry_rows":len(reg),"registry_source_counts":dict(collections.Counter(r["source_system"] for r in reg)),"registry_categories":dict(collections.Counter(r["category"] or "(none)" for r in reg)),"physical_group_rows":len(groups),"original_tile_groups":len(actual_groups),"synthetic_group_rows":len(set(gb)-actual_groups),"original_tile_keys":len(tb),"original_tile_keys_in_v259":len(set(tb)&set(tile_ids)),"original_tile_keys_missing_v259":len(set(tb)-set(tile_ids)),"registry_group_rows":len(rg),"registry_tile_rows":len(rt),"ledger_counts":led_counts,"ledger_rows":sum(led_counts.values()),"added_facts":sum(fact_counts.values()),"fact_counts":dict(fact_counts),"source_objects":len(inventory),"target_rows":target,"schema_unchanged":True,"baseline_rows_preserved":True,"integrity":"ok","foreign_key_violations":0,"source_crc_ok":True,"new_certifications":0,"relations_added":0,"images_added":0}
    (OUT/"STEP_2_3_REPORT.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    (OUT/"v39_table_inventory.json").write_text(json.dumps(inventory,ensure_ascii=False,indent=2)+"\n")
    (OUT/"import_v39_stage23.py").write_bytes(pathlib.Path(__file__).read_bytes())
    (OUT/"README_STEP23.md").write_text("V3.1 stage 2-3 cumulative overlay. Registry entries are 2231 candidates, not unique furniture designs. Original groups and member sprites preserved in source ledger and queryable original facts; no relationship graph edges or image assets imported yet. Existing status fields in raw source are preserved verbatim but not promoted to encyclopedia final identity. Apply to a copy of the original framework.\n")
    print("STEP23_RESULT",j(result),flush=True)
    for x in inventory:print("V39_TABLE",x["table"],x["rows"],",".join(x["columns"]),flush=True)
if __name__=="__main__":main()
