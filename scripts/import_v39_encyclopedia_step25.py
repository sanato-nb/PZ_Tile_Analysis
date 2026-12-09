#!/usr/bin/env python3
"""2-5: one directed, bidirectionally queryable relation per exact v39 reference."""
import collections as C, hashlib, json, pathlib, shutil, sqlite3, zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE=ROOT/"step24_output"
OUT=ROOT/"step25_output"
PACK=ROOT/"furniture_v39/analysis/furniture_full_b42/2026-11-06/registry_map_v39/B42_FURNITURE_V39.zip"
BASE_SHA="ef7e20c136def9076bb4ce3edbfe481c5711f7b2b087e55a5b764449d61c5642"
SRC_SHA="28c11048ea4d6b2c47dd0eb807b20aaac3fad4c856c2a5a640332b1faf5eaab7"
def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""):h.update(b)
    return h.hexdigest()
def j(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def ro(p):
    c=sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True);c.row_factory=sqlite3.Row;return c
def table(c,t):
    return [dict(r) for r in c.execute('select * from "'+t+'"')]
def write(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def main():
    base=BASE/"data/encyclopedia.sqlite"
    assert sha(base)==BASE_SHA
    assert sha(PACK)=="3d88e647b868835eefd98f4bb3f06f5f27d32d95dedc58836018f40aa6a1e618"
    raw=ROOT/"v39_verified.sqlite"
    with zipfile.ZipFile(PACK) as z:
        assert z.testzip() is None
        name,=[x for x in z.namelist() if x.endswith(".sqlite")]
        with z.open(name) as f,raw.open("wb") as g:shutil.copyfileobj(f,g)
    assert sha(raw)==SRC_SHA
    h=ro(raw);assert h.execute("pragma integrity_check").fetchone()[0]=="ok"
    registry={r["entry_id"]:r for r in table(h,"registry_entry")}
    groups={r["group_id"]:r for r in table(h,"furniture_group")}
    tile={r["source_key"]:r for r in table(h,"furniture_tile")}
    group_rows=table(h,"registry_entry_group");gref={(r["entry_id"],r["source_group_id"]):r for r in group_rows}
    edges=table(h,"registry_entry_tile");edge_ref={(r["entry_id"],r["source_key"]):r for r in edges}
    assert len(registry)==2231 and len(tile)==8219 and len(gref)==len(group_rows)==2226 and len(edge_ref)==len(edges)==14195
    assert {r["source_group_id"] for r in group_rows}=={r["group_id"] for r in tile.values()}
    assert {r["source_key"] for r in edges}==set(tile)
    assert len({r["group_id"] for r in tile.values()})==1852
    reverse=table(h,"v10_reverse_edge")
    assert len(reverse)==14195 and {(r["entry_id"],r["source_key"],r["original_evidence"]) for r in reverse}=={(r["entry_id"],r["source_key"],r["evidence"]) for r in edges}
    assert all(r["game_object_identity_verified"]==0 for r in reverse)
    # A direction is a context on a reference, not a new physical furniture or a duplicate edge.
    orientations=table(h,"registry_orientation");orient_by=C.defaultdict(list)
    for o in orientations:
        assert o["game_object_composition_verified"]==0
        assert (o["entry_id"],o["group_id"]) in gref
        keys=o["sprite_ids"].split("|") if o["sprite_ids"] else []
        assert len(keys)==len(set(keys))
        for k in keys:
            e=edge_ref[o["entry_id"],k];assert e["source_group_id"]==o["group_id"]
            orient_by[o["entry_id"],k].append({"facing":o["facing"],"grid_width":o["grid_width"],"grid_height":o["grid_height"],"source_grid_positions":o["source_grid_positions"],"assembly_status":o["assembly_status"],"game_object_composition_verified":o["game_object_composition_verified"]})
    assert set(orient_by)==set(edge_ref)
    # Original wiki requested IDs that could not be matched remain unresolved, even if a
    # later catalog contains a similar key. A case-insensitive source match is not invented.
    wiki_rows=table(h,"wiki_image_tile");by_wiki={r["wiki_id"]:r["entry_id"] for r in registry.values() if r["wiki_id"] is not None}
    unresolved=C.defaultdict(list)
    for r in wiki_rows:
        if r["matching_status"]!="SOURCE_ID_FOUND":
            unresolved[by_wiki[r["wiki_id"]],r["source_key"]].append(r)
    assert not (set(unresolved)&set(edge_ref))
    shutil.copytree(BASE,OUT)
    p=OUT/"data/encyclopedia.sqlite";db=sqlite3.connect(p);db.execute("pragma foreign_keys=on")
    schema=db.execute("select type,name,sql from sqlite_master order by type,name").fetchall()
    ids={(k,s):i for i,k,s in db.execute("select id,kind,source_key from entries")}
    assert len(ids)==63649 and all(("tile",k) in ids for k in tile) and all(("furniture",k) in ids for k in registry)
    assert db.execute("select count(*) from relations").fetchone()[0]==0
    # Reuse the existing exact 2-3 evidence (no duplicate facts or sources).
    original=C.defaultdict(dict)
    for eid,key,field,val,ev in db.execute("select e.id,e.source_key,f.field,f.value_json,f.evidence_id from facts f join entries e on e.id=f.entry_id where e.kind='furniture' and f.field in ('v39.registry_entry_tile','v39.registry_entry_group','v39.wiki_image_tile')"):
        r=json.loads(val);t=field.removeprefix("v39.")
        k=(key,r.get("source_key") if t=="registry_entry_tile" else r.get("source_group_id") if t=="registry_entry_group" else r["part_index"])
        assert k not in original[t];original[t][k]=(r,ev)
    assert {k:r for k,(r,_) in original["registry_entry_tile"].items()}==edge_ref
    assert {k:r for k,(r,_) in original["registry_entry_group"].items()}==gref
    assert {k:r for k,(r,_) in original["wiki_image_tile"].items()}=={(by_wiki[r["wiki_id"]],r["part_index"]):r for r in wiki_rows}
    types={"EXACT_WIKI_IMAGE_SPRITE_KEY":"furniture_tile_wiki_direct","SAME_TILEDEF_NAME_STYLE_SOURCE_GROUP_UNCONFIRMED":"furniture_tile_group_candidate","SOURCE_ONLY_TILEDEF_GROUP":"furniture_tile_source_group"}
    counts=C.Counter();expected={}
    for (f,k),r in sorted(edge_ref.items()):
        g=r["source_group_id"];typ=types[r["evidence"]];ev=original["registry_entry_tile"][f,k][1]
        d={"source_row":r,"group_reference":gref[f,g],"grouping_basis":groups[g]["grouping_basis"],"orientation_contexts":sorted(orient_by[f,k],key=lambda x:x["facing"]),"identity_certified":False,"relationship_scope":"existing_registry_reference_not_game_object_certification"}
        payload=j(d)
        db.execute("insert into relations(from_id,to_id,target_kind,target_key,relation_type,detail_json,evidence_id) values(?,?,'tile',?,?,?,?)",(ids["furniture",f],ids["tile",k],k,typ,payload,ev))
        counts[typ]+=1;expected[f,k,typ]=(k,payload,ev)
    # Each unmatched requested key remains a nullable relation. Multiple parts preserved
    # in detail instead of duplicating a graph edge.
    for (f,k),rs in sorted(unresolved.items()):
        rs=sorted(rs,key=lambda r:r["part_index"])
        typ="furniture_tile_wiki_unresolved";ev=original["wiki_image_tile"][f,rs[0]["part_index"]][1]
        d={"source_rows":rs,"evidence_ids":[original["wiki_image_tile"][f,r["part_index"]][1] for r in rs],"identity_certified":False,"reason":"Original wiki requested sprite did not match v39 original definition; not auto-linked."}
        payload=j(d)
        db.execute("insert into relations(from_id,to_id,target_kind,target_key,relation_type,detail_json,evidence_id) values(?,NULL,'tile',?,?,?,?)",(ids["furniture",f],k,typ,payload,ev))
        counts[typ]+=1;expected[f,k,typ]=(None,payload,ev)
    db.commit();db.close()
    # Reopen output independently, compare exact relation endpoints and source grade.
    c=ro(p)
    actual={}
    for r in c.execute("select a.source_key as f,r.target_key,r.target_kind,r.relation_type,r.detail_json,r.evidence_id,b.source_key as k,b.kind as bk,ev.entry_id as owner,r.from_id from relations r join entries a on a.id=r.from_id left join entries b on b.id=r.to_id join evidence ev on ev.id=r.evidence_id"):
        key=(r["f"],r["target_key"],r["relation_type"]);assert key not in actual
        assert r["target_kind"]=="tile" and r["owner"]==r["from_id"] and (r["bk"]=="tile" if r["k"] is not None else r["bk"] is None)
        actual[key]=(r["k"],r["detail_json"],r["evidence_id"])
    assert actual==expected
    # Independent raw SQL projection: one edge per source pair, same exact group and grade.
    linked={(r[0],r[1],json.loads(r[2])["source_row"]["evidence"],json.loads(r[2])["source_row"]["source_group_id"]) for r in c.execute("select a.source_key,b.source_key,r.detail_json from relations r join entries a on a.id=r.from_id join entries b on b.id=r.to_id")}
    assert linked=={tuple(r) for r in h.execute("select entry_id,source_key,evidence,source_group_id from registry_entry_tile")}
    assert c.execute("select count(*) from relations where to_id is not null").fetchone()[0]==14195
    assert c.execute("select count(distinct to_id) from relations where to_id is not null").fetchone()[0]==8219
    assert c.execute("select count(distinct from_id) from relations where to_id is not null").fetchone()[0]==2220
    # Reverse lookup through same row; no duplicated inverse edges.
    reverse_counts=dict(c.execute("select b.source_key,count(*) from relations r join entries b on b.id=r.to_id group by b.source_key"))
    assert reverse_counts==dict(C.Counter(r["source_key"] for r in edges))
    c.execute("attach database ? as baseline",(base.resolve().as_uri()+"?mode=ro",))
    tables=["entries","facts","evidence","images","sources","relations","aliases"]
    for t in tables:
        if t=="relations":continue
        assert c.execute("select count(*) from main."+t).fetchone()[0]==c.execute("select count(*) from baseline."+t).fetchone()[0],t
        assert not c.execute("select * from baseline."+t+" except select * from main."+t+" limit 1").fetchone(),t
    assert [tuple(r) for r in c.execute("select type,name,sql from sqlite_master order by type,name")]==schema
    assert c.execute("pragma user_version").fetchone()[0]==2
    assert c.execute("pragma integrity_check").fetchone()[0]=="ok" and not c.execute("pragma foreign_key_check").fetchall()
    target={t:c.execute("select count(*) from main."+t).fetchone()[0] for t in tables}
    linked_candidates={f for f,k in edge_ref}
    no_link=sorted(set(registry)-linked_candidates)
    assert len(no_link)==11
    write(OUT/"STEP_2_5_UNLINKED_CANDIDATES.json",[{"entry_id":f,"reason":"No original registry_entry_tile reference","requested_unresolved_keys":sorted(k for a,k in unresolved if a==f)} for f in no_link])
    write(OUT/"STEP_2_5_UNRESOLVED_RELATIONS.json",[{"entry_id":f,"source_key":k,"source_rows":rs} for (f,k),rs in sorted(unresolved.items())])
    c.close();h.close()
    report={"stage":"2-5","base_sha256":BASE_SHA,"source_sha256":SRC_SHA,"output_sha256":sha(p),"linked_relations":14195,"relation_type_counts":dict(counts),"unresolved_relations":len(unresolved),"unresolved_requested_rows":sum(map(len,unresolved.values())),"linked_furniture_candidates":len(linked_candidates),"no_link_candidates":len(no_link),"linked_unique_tiles":8219,"original_groups":1852,"group_reference_rows":len(gref),"orientation_rows":len(orientations),"orientation_memberships":sum(map(len,orient_by.values())),"reverse_lookup_exact":True,"duplicate_edges":0,"prior_rows_unchanged":True,"schema_unchanged":True,"integrity":"ok","foreign_key_violations":0,"new_certifications":0,"target_rows":target}
    write(OUT/"STEP_2_5_REPORT.json",report)
    (OUT/"README_STEP25.md").write_text("Stage 2-5 cumulative overlay. One directional edge per original registry reference, queried in both directions by existing app. Original group reference and direction contexts embedded in detail_json; no group entries invented. Exact wiki references, unverified group expansions and source-only groups are different relation types. Unmatched wiki requested keys are nullable references, not confirmed links. Existing research records, images, statuses and schema unchanged. No new object certification. Image asset linking and final browser tests remain later stages.\n",encoding="utf-8")
    (OUT/"import_v39_stage25.py").write_bytes(pathlib.Path(__file__).read_bytes())
    print("STEP25_RESULT",j(report),flush=True)
if __name__=="__main__":main()
