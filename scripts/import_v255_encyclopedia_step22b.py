#!/usr/bin/env python3
"""2-2-B: migrate keyed historical details, preserving typed source rows and latest status."""
import csv, json, hashlib, sqlite3, pathlib, shutil, collections, base64, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE=ROOT/"step22_output"
OUT=ROOT/"step22b_output"
HIST=ROOT/"v255_verified.sqlite"
REV="8321566966effdfc8b932a37aaec0fd1129bc31a"
REPO="sanato-nb/PZ_Tile_Analysis"
HP="analysis/current/v255/MANIFEST.json"
MOD="review/v238_integrated_master_2026-10-29/MASTER_NEW_A_BC_ALL_4633_WITH_MANUAL.csv"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
j=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
q=lambda x:'"'+x.replace('"','""')+'"'
def normalize(v):
    if isinstance(v,bytes):return {"__sqlite_blob_base64__":base64.b64encode(v).decode("ascii")}
    return v
def key(r):
    if r.get("source_key") not in (None,""):return str(r["source_key"])
    for col in ("tile_set_locator","tile_set_name","tileset","tile_set","atlas_locator"):
        if r.get(col) not in (None,"") and r.get("local_id") not in (None,""):
            v=r["local_id"]
            try:
                n=int(v)
                if isinstance(v,float) and v!=n:return None
                if isinstance(v,str) and not re.fullmatch(r"[0-9]+",v):return None
                return str(r[col])+"/"+str(n)
            except (TypeError,ValueError):return None
    return None
def is_identity(c):
    c=c.lower()
    return bool(re.search(r"(identity|candidate|object_name|visual_guess|category|part_role|revised_identity|user_action|user_verdict)",c)) or c in ("part","object","name")
def main():
    prev=json.loads((BASE/"STEP_2_2_REPORT.json").read_text())
    assert sha(BASE/"data/encyclopedia.sqlite")==prev["output_sqlite_sha256"]
    assert sha(HIST)==prev["source_sqlite_sha256"]
    shutil.copytree(BASE,OUT)
    p=OUT/"data/encyclopedia.sqlite"
    db=sqlite3.connect(p);db.execute("pragma foreign_keys=on")
    h=sqlite3.connect(HIST.resolve().as_uri()+"?mode=ro",uri=True);h.row_factory=sqlite3.Row
    schema=db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()
    ids=dict(db.execute("select source_key,id from entries where kind='tile' and scope='research'"))
    master_keys={r[0] for r in h.execute("select source_key from v255_latest_preferred_10042")}
    assert len(ids)==10039 and len(master_keys)==10042 and set(ids)<=master_keys
    excluded=master_keys-set(ids)
    def source(label,path,locator,digest):
        return db.execute("insert into sources(label,repository,revision,path,locator,sha256) values(?,?,?,?,?,?)",(label,REPO,REV,path,locator,digest)).lastrowid
    sid=source("v255 restored physical historical tables",HP,"SQLite SHA256 of reconstructed database",sha(HIST))
    modern_sid=source("v238 detailed modern master with verbatim manual fields",MOD,None,sha(ROOT/MOD))
    counts={}; states=collections.Counter(); coverage=set(); detail_fields=collections.Counter(); detail_keys=collections.defaultdict(set)
    # An exact row payload is split by section only, never silently collapsed across versions.
    # Raw placement tables are not semantic research and are explicitly deferred.
    # v240/v255 master tables repeat the 2-2-A master and are explicitly omitted.
    ledger=OUT/"historical_unlinked_rows.jsonl"
    expected=hashlib.sha256();actual=hashlib.sha256()
    first_fact=db.execute("select coalesce(max(id),0) from facts").fetchone()[0]
    first_evidence=db.execute("select coalesce(max(id),0) from evidence").fetchone()[0]
    def update_digest(d,t,n,k,r):d.update((j([t,n,k,r])+"\n").encode())
    def write_row(t,n,r,s,lf):
        k=key(r)
        a=counts[t];a["rows"]+=1
        if k not in ids:
            a["unlinked"]+=1
            reason="master_key_absent_from_v259" if k in excluded else "not_exact_v255_research_key"
            lf.write(j({"table":t,"record":n,"key":k,"reason":reason,"row":r})+"\n")
            states[reason]+=1
            return
        a["linked"]+=1;coverage.add(k)
        update_digest(expected,t,n,k,r)
        evidence=db.execute("insert into evidence(entry_id,source_id,locator,note,basis) values(?,?,?,?,?)",(ids[k],s,j({"table":t,"record":n,"source_key":k}),"Historical source row, not a new observation or certification.","user" if t in ("v113_user_review","v116_user_excluded_missing_image","v196_user_manual33_decisions","v196_user_excluded10") else "not_recorded")).lastrowid
        i={f:v for f,v in r.items() if is_identity(f)}
        c={f:v for f,v in r.items() if f not in i}
        for sec,v in (("identity",i),("collected",c)):
            if v:
                db.execute("insert into facts(entry_id,section,field,value_json,state,evidence_id) values(?,?,?,?,?,?)",(ids[k],sec,"history."+t,j(v),"conflict" if t in ("candidate_conflicts","v47__conflicts") else "known",evidence));a["facts"]+=1
        for f,v in r.items():
            if v is not None and v!="" and re.search(r"(material|orientation|direction|connection|part_role|^part$|features|description|color|category|function)",f,re.I):
                detail_fields[f]+=1;detail_keys[f].add(k)
    inventory=[]
    with ledger.open("w",encoding="utf-8") as lf:
        for name,typ in h.execute("select name,type from sqlite_master where type in ('table','view') and name not like 'sqlite_%' order by name"):
            cols=[x[1] for x in h.execute("pragma table_info("+q(name)+")")]
            total=h.execute("select count(*) from "+q(name)).fetchone()[0]
            keyed="source_key" in cols or ("local_id" in cols and bool(set(cols)&{"tile_set_locator","tile_set_name","tileset","tile_set","atlas_locator"}))
            if typ=="view":reason="derived_view"
            elif name.startswith(("v240_","v255_")):reason="latest_master_or_subset_already_in_2_2_A"
            elif name in ("v10_placement","v46__placements"):reason="raw_placement_history_not_semantic_detail"
            elif not keyed:reason="no_supported_exact_tile_key_review_in_2_2_C"
            else:reason=None
            inventory.append({"table":name,"type":typ,"source_rows":total,"decision":reason or "import_keyed_historical_record","columns":cols})
            if reason:continue
            counts[name]={"rows":0,"linked":0,"unlinked":0,"facts":0}
            try:cur=h.execute("select * from "+q(name)+" order by rowid")
            except sqlite3.OperationalError:cur=h.execute("select * from "+q(name)+" order by "+",".join(q(c) for c in cols))
            for n,row in enumerate(cur,1):write_row(name,n,{k:normalize(v) for k,v in dict(row).items()},sid,lf)
            assert counts[name]["rows"]==total
        t="v238_modern_master_with_manual"
        counts[t]={"rows":0,"linked":0,"unlinked":0,"facts":0}
        with (ROOT/MOD).open(encoding="utf-8-sig",newline="") as f:
            rr=csv.DictReader(f); rows=list(rr)
        assert len(rows)==4633 and len({key(r) for r in rows})==4633 and {key(r) for r in rows}<=master_keys
        assert {int(r["source_index"]) for r in rows}==set(range(4633))
        assert all(r["mapping_verified"]==r["tilezed_verified"]==r["certified"]=="0" for r in rows)
        for n,r in enumerate(rows,1):write_row(t,n,r,modern_sid,lf)
    db.commit()
    # Independently reconstruct the exact row from the actual target facts by evidence id.
    last=None;data={};meta=None
    for eid,loc,k,sec,val in db.execute("select e.id,e.locator,a.source_key,f.section,f.value_json from evidence e join entries a on a.id=e.entry_id join facts f on f.evidence_id=e.id where e.id>? order by e.id,f.id",(first_evidence,)):
        if eid!=last:
            if last is not None:update_digest(actual,meta["table"],meta["record"],meta["source_key"],data)
            last=eid;data={};meta=json.loads(loc);assert meta["source_key"]==k
        v=json.loads(val);assert not set(data)&set(v);data.update(v)
    if last is not None:update_digest(actual,meta["table"],meta["record"],meta["source_key"],data)
    assert expected.hexdigest()==actual.hexdigest()
    assert sum(x["rows"] for x in counts.values())==sum(x["linked"]+x["unlinked"] for x in counts.values())
    assert db.execute("select count(*) from facts where id>?",(first_fact,)).fetchone()[0]==sum(x["facts"] for x in counts.values())
    # Verify the unlinked ledger against a second read of the source, including every duplicate.
    unlinked_expected=hashlib.sha256()
    def audit_unlinked(t,n,r):
        k=key(r)
        if k not in ids:
            reason="master_key_absent_from_v259" if k in excluded else "not_exact_v255_research_key"
            unlinked_expected.update((j({"table":t,"record":n,"key":k,"reason":reason,"row":r})+"\n").encode())
    for item in inventory:
        t=item["table"]
        if t not in counts:continue
        try:cur=h.execute("select * from "+q(t)+" order by rowid")
        except sqlite3.OperationalError:cur=h.execute("select * from "+q(t)+" order by "+",".join(q(c) for c in item["columns"]))
        for n,row in enumerate(cur,1):audit_unlinked(t,n,{k:normalize(v) for k,v in dict(row).items()})
    for n,r in enumerate(rows,1):audit_unlinked("v238_modern_master_with_manual",n,r)
    assert sha(ledger)==unlinked_expected.hexdigest()
    assert db.execute("pragma integrity_check").fetchone()[0]=="ok" and not db.execute("pragma foreign_key_check").fetchall()
    assert db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()==schema
    db.execute("attach database ? as baseline",(str(BASE/"data/encyclopedia.sqlite"),))
    for t in ["entries","facts","evidence","sources","images","relations","aliases"]:
        cs=",".join(q(x[1]) for x in db.execute("pragma main.table_info("+t+")"))
        assert not db.execute("select "+cs+" from baseline."+t+" except select "+cs+" from main."+t+" limit 1").fetchone(),t
    tables={t:db.execute("select count(*) from "+t).fetchone()[0] for t in ["entries","facts","evidence","sources","images","relations","aliases"]}
    assert tables["entries"]==prev["target_rows"]["entries"] and tables["images"]==prev["target_rows"]["images"]
    db.close();h.close()
    report={"stage":"2-2-B","source_sha256":sha(HIST),"modern_csv_sha256":sha(ROOT/MOD),"base_sha256":sha(BASE/"data/encyclopedia.sqlite"),"output_sha256":sha(p),"source_objects":len(inventory),"selected_physical_tables":len(counts)-1,"additional_csv":1,"selected_rows":sum(x["rows"] for x in counts.values()),"linked_rows":sum(x["linked"] for x in counts.values()),"unlinked_rows":sum(x["unlinked"] for x in counts.values()),"unlinked_reasons":dict(states),"unique_research_keys_with_details":len(coverage),"new_facts":sum(x["facts"] for x in counts.values()),"target_rows":tables,"row_digest":actual.hexdigest(),"unlinked_sha256":sha(ledger),"original_rows_preserved":True,"schema_unchanged":True,"latest_entries_unchanged":True,"integrity":"ok","foreign_key_violations":0,"new_certifications":0,"table_decisions":dict(collections.Counter(x["decision"] for x in inventory)),"detail_field_counts":dict(detail_fields),"detail_field_distinct_keys":{k:len(v) for k,v in detail_keys.items()}}
    (OUT/"STEP_2_2_B_REPORT.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    (OUT/"historical_table_decisions.json").write_text(json.dumps(inventory,ensure_ascii=False,indent=2)+"\n")
    (OUT/"historical_table_counts.json").write_text(json.dumps(counts,ensure_ascii=False,indent=2)+"\n")
    (OUT/"import_v255_stage22b.py").write_bytes(pathlib.Path(__file__).read_bytes())
    (OUT/"README_STEP22B.md").write_text("Stage 2-2-B overlay. Latest master and raw data unchanged. Historical row payloads are split into identity and collected facts, with source table/row locator; not new certification. Unlinked rows preserved verbatim in JSONL. Non-key tables, raw placement history and derived views are inventoried for 2-2-C; raw source files remain intact. Copy overlay into a COPY of V3.1 framework; no standalone viewer included.\n")
    print("STEP22B_RESULT",j(report),flush=True)
    for x in inventory:
        if x["decision"]!="import_keyed_historical_record":print("DEFERRED",x["table"],x["source_rows"],x["decision"],",".join(x["columns"]),flush=True)
if __name__=="__main__":main()
