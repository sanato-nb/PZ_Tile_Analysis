#!/usr/bin/env python3
"""2-2-C: audit historical records and selectively preserve auxiliary property differences."""
import csv,json,hashlib,sqlite3,pathlib,shutil,collections,base64,subprocess,sys
from import_v255_encyclopedia_step22b import normalize,key,j,q
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE=ROOT/"step22b_output"
OUT=ROOT/"step22c_output"
HIST=ROOT/"v255_verified.sqlite"
AUX=ROOT/"aux_v258"/"v258_verified.sqlite"
AUXREV="f1f8fdce9824d3634037486def88fa59943a324e"
REPO="sanato-nb/PZ_Tile_Analysis"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True);c.row_factory=sqlite3.Row;return c
def rows(c,t):
    try:cur=c.execute("select * from "+q(t)+" order by rowid")
    except sqlite3.OperationalError:cur=c.execute("select * from "+q(t))
    for n,r in enumerate(cur,1):yield n,{k:normalize(v) for k,v in dict(r).items()}
def main():
    reportb=json.loads((BASE/"STEP_2_2_B_REPORT.json").read_text())
    assert sha(BASE/"data/encyclopedia.sqlite")==reportb["output_sha256"]
    assert sha(HIST)==reportb["source_sha256"]
    subprocess.run([sys.executable,str(ROOT/"aux_v258/scripts/restore_v258_master.py"),str(AUX)],check=True)
    assert sha(AUX)=="8c15b558f5477815efdac14bcfe10ec4ab1d9ca2d6e28c159e995c97e0a1dbe1"
    h=ro(HIST);aux=ro(AUX)
    # Independent comparison of every historical physical table with the later auxiliary source.
    old_tables=[r[0] for r in h.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
    assert len(old_tables)==260
    hist_compare=[]
    for t in old_tables:
        cols=[tuple(x) for x in h.execute("pragma table_info("+q(t)+")")]
        assert cols==[tuple(x) for x in aux.execute("pragma table_info("+q(t)+")")],t
        # Order-independent multiset digest counts preserve duplicate rows, even if rowid changed.
        def multiset(c):
            return collections.Counter(hashlib.sha256(j(r).encode()).digest() for _,r in rows(c,t))
        a=multiset(h);b=multiset(aux);assert a==b,t
        hist_compare.append({"table":t,"rows":sum(a.values()),"identical_multiset":True})
    shutil.copytree(BASE,OUT)
    p=OUT/"data/encyclopedia.sqlite";db=sqlite3.connect(p);db.execute("pragma foreign_keys=on")
    schema=db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()
    ids=dict(db.execute("select source_key,id from entries where kind='tile' and scope='research'"))
    master={r[0] for r in h.execute("select source_key from v255_latest_preferred_10042")}
    assert len(ids)==10039 and len(master-ids.keys())==3
    decisions=json.loads((BASE/"historical_table_decisions.json").read_text())
    counts=json.loads((BASE/"historical_table_counts.json").read_text())
    assert len(decisions)==269
    # Audit all 228 selected physical tables plus CSV independently: exact cardinality and key scope.
    got=collections.Counter()
    for loc,k in db.execute("select ev.locator,e.source_key from evidence ev join entries e on e.id=ev.entry_id join sources s on s.id=ev.source_id where s.label in ('v255 restored physical historical tables','v238 detailed modern master with verbatim manual fields')"):
        d=json.loads(loc);assert d["source_key"]==k;got[d["table"]]+=1
    assert dict(got)=={t:v["linked"] for t,v in counts.items() if v["linked"]}
    unmatched=collections.Counter()
    for line in (BASE/"historical_unlinked_rows.jsonl").read_text().splitlines():
        d=json.loads(line);assert d["key"] in master-ids.keys();unmatched[d["table"]]+=1
    assert dict(unmatched)=={t:v["unlinked"] for t,v in counts.items() if v["unlinked"]}
    # Non-key records are genuinely global metadata; preserve exact contents separately,
    # never invent a tile association. Include the four master/subset tables to retain their typed values.
    ledger=OUT/"historical_global_and_master_records.jsonl"
    global_counts={}; views=[];placements=[]
    with ledger.open("w",encoding="utf-8") as f:
        for item in decisions:
            t=item["table"];d=item["decision"]
            if d in ("no_supported_exact_tile_key_review_in_2_2_C","latest_master_or_subset_already_in_2_2_A"):
                n=0
                for n,r in rows(h,t):f.write(j({"table":t,"record":n,"row":r})+"\n")
                assert n==item["source_rows"];global_counts[t]=n
            elif d=="derived_view":
                views.append({"table":t,"rows":item["source_rows"],"sql":h.execute("select sql from sqlite_master where name=?",(t,)).fetchone()[0]})
            elif d=="raw_placement_history_not_semantic_detail":
                placements.append({"table":t,"rows":item["source_rows"],"source_sha256":sha(HIST),"deferred_to":"TMX placement research, not encyclopedia semantic details"})
    assert len(global_counts)==30 and len(views)==9 and len(placements)==2
    # Explicit derived conflict view compared with physical v47 conflict table, kept as a ledger.
    conflicts=[r for _,r in rows(h,"candidate_conflicts")]
    physical=[r for _,r in rows(h,"v47__conflicts")]
    # The derived view renames v36_candidate and v46_candidate.
    projected=[{"tile_set_locator":r["tile_set_locator"],"local_id":r["local_id"],"v36_latest_candidate":r["v36_candidate"],"v46_latest_candidate":r["v46_candidate"]} for r in physical]
    assert collections.Counter(j(r) for r in conflicts)==collections.Counter(j(r) for r in projected)
    (OUT/"historical_candidate_conflicts.json").write_text(json.dumps(conflicts,ensure_ascii=False,indent=2)+"\n")
    # Only v258's v257 raw properties absent from v259 canonical values are supplementary.
    # v258 furniture tables are explicitly reserved for 2-3/2-4/2-5.
    canonical=collections.defaultdict(set)
    for k,f,v in db.execute("select e.source_key,f.field,f.value_json from facts f join entries e on e.id=f.entry_id where e.scope='research' and f.section='original' and f.field like 'TileDef.attribute:%'"):
        canonical[k,f.removeprefix("TileDef.attribute:")].add(json.loads(v))
    aux_join={r["source_key"]:dict(r) for r in aux.execute("select * from v257_v255_join")}
    assert set(aux_join)==master
    source=db.execute("insert into sources(label,repository,revision,path,locator,sha256) values(?,?,?,?,?,?)",("v258 auxiliary v257 two-source definitions, NOT canonical",REPO,AUXREV,"analysis/current/v258/MANIFEST.json","restored v258 SQLite",sha(AUX))).lastrowid
    supplemental=collections.Counter();aux_rows=0;expected=[]
    with (OUT/"v258_auxiliary_comparison.jsonl").open("w",encoding="utf-8") as f:
        for r0 in aux.execute("select * from v257_source_property order by tileset,local_id,prop_key,source_file"):
            r=dict(r0);k=key(r)
            if k not in master:continue
            aux_rows+=1
            vals=canonical.get((k,r["prop_key"]),set())
            state="unlinked" if k not in ids else "already_present" if r["prop_value"] in vals else "conflict" if vals else "missing_canonical_property"
            supplemental[state]+=1
            if state=="already_present":continue
            f.write(j({"source_key":k,"comparison":state,"canonical_values":sorted(vals,key=str),"auxiliary":r})+"\n")
            if state=="unlinked":continue
            loc=j({"table":"v257_source_property","source_key":k,"source_file":r["source_file"],"prop_key":r["prop_key"]})
            ev=db.execute("insert into evidence(entry_id,source_id,locator,note,basis) values(?,?,?,?,?)",(ids[k],source,loc,"Auxiliary two-source definition only. Canonical v259 values are never replaced.","original")).lastrowid
            val=j(r);st="conflict" if state=="conflict" else "known"
            db.execute("insert into facts(entry_id,section,field,value_json,state,evidence_id) values(?,'collected',?,?,?,?)",(ids[k],"v258.auxiliary_property:"+r["prop_key"],val,st,ev))
            expected.append((k,loc,val,st))
    db.commit()
    actual=list(db.execute("select e.source_key,ev.locator,f.value_json,f.state from facts f join evidence ev on ev.id=f.evidence_id join entries e on e.id=f.entry_id where ev.source_id=?",(source,)))
    assert collections.Counter(actual)==collections.Counter(expected)
    assert aux_rows==sum(supplemental.values())
    # Validate raw current facts and latest research status are unchanged.
    db.execute("attach database ? as baseline",(str(BASE/"data/encyclopedia.sqlite"),))
    for t in ["entries","facts","evidence","sources","images","relations","aliases"]:
        cs=",".join(q(x[1]) for x in db.execute("pragma main.table_info("+t+")"))
        assert not db.execute("select "+cs+" from baseline."+t+" except select "+cs+" from main."+t+" limit 1").fetchone(),t
    assert db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()==schema
    assert db.execute("pragma integrity_check").fetchone()[0]=="ok" and not db.execute("pragma foreign_key_check").fetchall()
    tables={t:db.execute("select count(*) from "+t).fetchone()[0] for t in ["entries","facts","evidence","sources","images","relations","aliases"]}
    assert tables["entries"]==61418 and tables["images"]==47100
    db.close();h.close();aux.close()
    result={"stage":"2-2-C","source_v255_sha256":sha(HIST),"aux_v258_sha256":sha(AUX),"baseline_sha256":reportb["output_sha256"],"output_sha256":sha(p),"historical_physical_tables_equal_in_v258":len(hist_compare),"historical_selected_tables_reconciled":len(counts)-1,"selected_rows_reconciled":sum(v["linked"]+v["unlinked"] for v in counts.values()),"global_master_ledger_tables":len(global_counts),"global_master_ledger_rows":sum(global_counts.values()),"derived_views":len(views),"raw_placement_tables_deferred":len(placements),"raw_placement_rows_deferred":sum(x["rows"] for x in placements),"historical_conflict_records":len(conflicts),"auxiliary_research_property_rows":aux_rows,"auxiliary_comparison":dict(supplemental),"auxiliary_facts_added":len(expected),"target_rows":tables,"schema_unchanged":True,"original_rows_preserved":True,"integrity":"ok","foreign_key_violations":0,"new_certification":0,"furniture_not_imported":True}
    (OUT/"STEP_2_2_C_REPORT.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    (OUT/"historical_final_audit.json").write_text(json.dumps({"table_comparison":hist_compare,"global_ledger":global_counts,"views":views,"raw_placements":placements},ensure_ascii=False,indent=2)+"\n")
    (OUT/"import_v255_stage22c.py").write_bytes(pathlib.Path(__file__).read_bytes())
    (OUT/"README_STEP22C.md").write_text("Stage 2-2-C audit overlay. v259 canonical source unchanged. v258 is auxiliary only; differences are stored as collected facts with source and conflict status. Global and master typed records in ledger; raw placement histories retained at original pinned source, not imported into semantic encyclopedia. Furniture, image assets and final evidence reconciliation deferred to their planned stages. No new identity certification. Apply to a copy of the original V3.1 framework.\n")
    print("STEP22C_RESULT",j(result),flush=True)
if __name__=="__main__":main()
