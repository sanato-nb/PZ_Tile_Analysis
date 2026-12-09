#!/usr/bin/env python3
"""Stage 2-2: preserve v255 research records without new identity judgements."""
import csv, json, hashlib, sqlite3, pathlib, shutil, collections, subprocess, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE=ROOT/"step21_output"
OUT=ROOT/"step22_output"
REV="b595589c366eb4d94829106e9f8a05c0046e8ae4"
REPO="sanato-nb/PZ_Tile_Analysis"
DIR=ROOT/"review/v255_latest_integrated_10042_2026-10-30"
MASTER=DIR/"MASTER_ALL_10042_LATEST_PREFERRED.csv"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
j=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def read(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        r=csv.DictReader(f); rows=list(r); assert all(None not in x and None not in x.values() for x in rows);return r.fieldnames,rows
def main():
    manifest=json.loads((DIR/"MANIFEST.json").read_text())
    assert sha(MASTER)==manifest["new_master_sha256"]
    fields,rows=read(MASTER)
    by={r["source_key"]:r for r in rows}
    assert len(by)==len(rows)==10042 and all(r["source_key"]==r["tile_set_name"]+"/"+str(int(r["local_id"])) for r in rows)
    subsets={}
    for fn,n in [("HELD439_LATEST_VISUAL_USER_PRIORITY.csv",439),("USER68_EFFECTIVE_ROWS.csv",68)]:
        f,rr=read(DIR/fn);assert f==fields and len(rr)==n and len({r["source_key"] for r in rr})==n
        assert all(by[r["source_key"]]==r for r in rr)
        subsets[fn]={r["source_key"] for r in rr}
    held=subsets["HELD439_LATEST_VISUAL_USER_PRIORITY.csv"]; users=subsets["USER68_EFFECTIVE_ROWS.csv"]
    assert users<=held
    assert sum(r["active_flag"]=="1" for r in rows)==9587
    assert all(r["active_flag"]=="0" for r in rows if r["source_key"] in held)
    assert all(r["certified"]=="0" and r["official_mapping_verified"]=="0" and r["tilezed_verified"]=="0" for r in rows)
    assert all(r["latest_final_certification"] in ("","0") for r in rows)
    hist=ROOT/"v255_verified.sqlite"
    subprocess.run([sys.executable,str(ROOT/"scripts/restore_v255_master.py"),str(hist)],check=True)
    with sqlite3.connect(hist.resolve().as_uri()+"?mode=ro",uri=True) as h:
        h.row_factory=sqlite3.Row
        inventory=[]
        for name,typ in h.execute("select name,type from sqlite_master where type in ('table','view') and name not like 'sqlite_%' order by name"):
            q='"'+name.replace('"','""')+'"'
            cols=[x[1] for x in h.execute("pragma table_info("+q+")")]
            n=h.execute("select count(*) from "+q).fetchone()[0]
            inventory.append({"name":name,"type":typ,"rows":n,"columns":cols})
        for table in ["v255_latest_preferred_10042","v255_latest_held439","v255_user68_manual_verdict"]:
            cols=[x[1] for x in h.execute("pragma table_info("+table+")")]
            assert "source_key" in cols
            got={r[0] for r in h.execute("select source_key from "+table)}
            expected=set(by) if table.endswith("10042") else held if table.endswith("439") else users
            assert got==expected
    shutil.copytree(BASE,OUT)
    dbp=OUT/"data/encyclopedia.sqlite"
    base_report=json.loads((BASE/"STEP_2_1_REPORT.json").read_text())
    assert sha(dbp)==base_report["output_sqlite_sha256"]
    old=sqlite3.connect((BASE/"data/encyclopedia.sqlite").resolve().as_uri()+"?mode=ro",uri=True)
    db=sqlite3.connect(dbp);db.execute("pragma foreign_keys=on")
    schema=db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()
    ids=dict(db.execute("select source_key,id from entries where kind='tile'"))
    missing=set(by)-set(ids)
    assert len(missing)==3 and set(by)&set(ids)=={k for k, in db.execute("select source_key from entries where scope='research'")}
    assert missing=={n+"/"+str(i) for n,i in json.loads((BASE/"v255_keys_deferred_to_2_2.json").read_text())}
    def source(p,label):
        return db.execute("insert into sources(label,repository,revision,path,sha256) values(?,?,?,?,?)",(label,REPO,REV,p.relative_to(ROOT).as_posix(),sha(p))).lastrowid
    sid=source(MASTER,"v255 latest preferred historical research")
    hs=source(DIR/"HELD439_LATEST_VISUAL_USER_PRIORITY.csv","v255 historical held subset")
    us=source(DIR/"USER68_EFFECTIVE_ROWS.csv","v255 effective user subset")
    identity={"object_identity_candidate","latest_visual_candidate_KO","latest_explicit_user_label_KO","latest_user_object_name_verbatim","latest_user_part_role_verbatim","user_candidate_verbatim"}
    userfields={f for f in fields if f.startswith("latest_user_") or f.startswith("user_") or f=="latest_explicit_user_label_KO"}
    unmatched=[]; statuses=collections.Counter(); field_count=collections.Counter()
    for line,r in enumerate(rows,2):
        k=r["source_key"]
        if k in missing:
            unmatched.append({"source":MASTER.relative_to(ROOT).as_posix(),"csv_record":line,"reason":"no exact v259 raw key; no invented Local ID", "record":r});continue
        e=ids[k]
        label=r["latest_explicit_user_label_KO"] or r["latest_visual_candidate_KO"] or r["user_candidate_verbatim"] or r["object_identity_candidate"] or None
        status="held" if k in held else "excluded" if r["active_flag"]=="0" else "provisional" if label else "not_recorded"
        db.execute("update entries set display_name=?,identity_text=?,status=? where id=?",(label,label,status,e));statuses[status]+=1
        def ev(s,b,note):
            return db.execute("insert into evidence(entry_id,source_id,locator,note,basis) values(?,?,?,?,?)",(e,s,j({"source_key":k,"master_csv_record":line}),note,b)).lastrowid
        general=ev(sid,"not_recorded","Historical composite record; original flags and wording preserved; no new certification.")
        h_ev=ev(hs,"not_recorded","Historical hold unchanged.") if k in held else general
        u_ev=ev(us,"user","Original v255 effective user decision; not final certification.") if k in users else general
        for f in fields:
            v=r[f]
            sec="identity" if f in identity else "collected"
            basis=u_ev if f in userfields and k in users else h_ev if f.startswith("latest_") and k in held else general
            state="not_recorded" if v=="" else "held" if k in held and f in identity else "known"
            db.execute("insert into facts(entry_id,section,field,value_json,state,evidence_id) values(?,?,?,?,?,?)",(e,sec,"v255."+f,j(v),state,basis));field_count[f]+=1
    (OUT/"v255_unmatched_research.jsonl").write_text("".join(j(x)+"\n" for x in unmatched),encoding="utf-8")
    db.commit()
    # Independent exact row reconstruction, including blank and verbatim fields.
    got=collections.defaultdict(dict)
    for k,f,v in db.execute("select e.source_key,f.field,f.value_json from facts f join entries e on e.id=f.entry_id where f.field like 'v255.%'"):
        f=f.removeprefix("v255.");assert f not in got[k];got[k][f]=json.loads(v)
    assert dict(got)=={k:r for k,r in by.items() if k not in missing}
    assert {x["record"]["source_key"]:x["record"] for x in unmatched}=={k:by[k] for k in missing}
    assert db.execute("pragma integrity_check").fetchone()[0]=="ok" and not db.execute("pragma foreign_key_check").fetchall()
    assert db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()==schema
    # Compare all preexisting data, allowing changes to display/status only for research entries.
    db.execute("attach database ? as baseline",(str(BASE/"data/encyclopedia.sqlite"),))
    for t in ["facts","evidence","sources","images","relations","aliases"]:
        cols=[x[1] for x in db.execute("pragma main.table_info("+t+")")]
        c=",".join(cols)
        assert not db.execute("select "+c+" from baseline."+t+" except select "+c+" from main."+t+" limit 1").fetchone(),t
    for cols in ["id,kind,source_key,scope,original_name,category,role_or_purpose","id,kind,source_key,scope,original_name,category,role_or_purpose,display_name,identity_text,status"]:
        where=" where scope='reference'" if "status" in cols else ""
        assert not db.execute("select "+cols+" from baseline.entries"+where+" except select "+cols+" from main.entries"+where+" limit 1").fetchone()
    counts={t:db.execute("select count(*) from "+t).fetchone()[0] for t in ["entries","facts","relations","images","sources","evidence","aliases"]}
    db.close();old.close()
    report={"stage":"2-2 master migration; historical detailed tables pending selection","matched":len(got),"unmatched":len(missing),"master_rows_exact":len(got)+len(unmatched),"master_fields":len(fields),"master_facts":sum(field_count.values()),"held_matched":len(held-missing),"held_unmatched":len(held&missing),"user_matched":len(users-missing),"user_unmatched":len(users&missing),"status_counts_research":dict(statuses),"source_sqlite_sha256":sha(hist),"master_sha256":sha(MASTER),"base_sqlite_sha256":sha(BASE/"data/encyclopedia.sqlite"),"output_sqlite_sha256":sha(dbp),"target_rows":counts,"schema_unchanged":True,"original_rows_preserved":True,"integrity":"ok","foreign_key_violations":0,"historical_inventory_count":len(inventory),"new_certification":0}
    (OUT/"STEP_2_2_REPORT.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (OUT/"v255_table_inventory.json").write_text(json.dumps(inventory,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (OUT/"import_v255_stage22.py").write_bytes(pathlib.Path(__file__).read_bytes())
    print("STEP22_RESULT",j(report),flush=True)
    for t in inventory:
        if any(c in t["columns"] for c in ["source_key","tile_set","tile_set_name","tileset","local_id"]):
            print("HIST",t["name"],t["rows"],",".join(t["columns"]),flush=True)
if __name__=="__main__":main()
