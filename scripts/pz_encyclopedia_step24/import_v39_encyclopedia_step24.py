#!/usr/bin/env python3
"""Build the cumulative furniture-evidence overlay from the verified 2-3 artifact."""
import argparse
import collections
import shutil
import sqlite3
import tempfile
from pathlib import Path

from step24_common import (
    ADJACENT, BASE_ZIP_SHA, DB, OFFICE, QUEUE, RAW_SHA, REPO, REV, ROOT, SCOPED_OFFICE, SIGN,
    SUPPLEMENT, TABLES, ZIP_SHA, CSV_QUEUE, check_inputs, conflict_kinds, csv_rows, discover,
    obs_rows, packed, policy, quote, read_json, record_locator, references, require, ro, sha, source_rows,
    source_spec, state_for, write_json,
)


class RegistryLinks:
    def __init__(self, source):
        self.entries = {r[0] for r in source.execute("SELECT entry_id FROM registry_entry")}
        self.wiki = dict(source.execute("SELECT wiki_id,entry_id FROM registry_entry WHERE source_system='WIKI'"))
        self.groups = collections.defaultdict(dict)
        self.tiles = collections.defaultdict(dict)
        self.tile_groups = dict(source.execute("SELECT source_key,group_id FROM furniture_tile"))
        self.atlases = collections.defaultdict(set)
        self.sign_slots = {f"{SIGN}/{r[0]}" for r in source.execute(
            "SELECT DISTINCT local_id FROM source_slots WHERE name=?", (SIGN,))}
        for key, entry, basis in source.execute("SELECT source_group_id,entry_id,role FROM registry_entry_group"):
            self.groups[key][entry] = basis
        for key, entry, basis in source.execute("SELECT source_key,entry_id,evidence FROM registry_entry_tile"):
            self.tiles[key][entry] = basis
        for atlas, group in source.execute("SELECT DISTINCT atlas,\"group\" FROM evidence_v38_render_index"):
            self.atlases[atlas].add(group)

    @staticmethod
    def context(index, keys):
        result = collections.defaultdict(set)
        for key in keys:
            for entry, basis in index.get(key, {}).items():
                result[entry].add(basis)
        return result

    def resolve(self, table, r):
        if r.get("entry_id"):
            k = r["entry_id"]
            return "registry_entry", [k], {k: {"EXPLICIT_ENTRY_KEY"}} if k in self.entries else {}
        if r.get("wiki_id"):
            k = r["wiki_id"]
            return "wiki_id", [k], {self.wiki[k]: {"EXPLICIT_WIKI_KEY"}} if k in self.wiki else {}
        if table == SUPPLEMENT:
            keys = r["source_keys"]
            if r["scope"] == "tiles":
                return "documented_sprite_context", keys, self.context(self.tiles, keys)
            if r["scope"] == "render_index_atlas":
                groups = sorted({g for k in keys for g in self.atlases[k]})
                return "atlas_summary_render_index_context", groups, self.context(self.groups, groups)
            return "documented_group_context", keys, self.context(self.groups, keys)
        if table == "image_cells":
            if r["link_status"] != "SOURCE_SLOT_LINKED_GRID_VERIFIED":
                return "image_cell_without_verified_source_slot", [], {}
            k = f'{r["tileset"]}/{r["local_id"]}'
            if k not in self.tile_groups:
                return "image_cell_outside_furniture_catalog", [k], {}
            return "source_tile_context", [k], self.context(self.tiles, [k])
        if table in ("evidence_v33_placements", "evidence_v34_level_placements", "evidence_v34_sign_assemblies"):
            ids = (range(int(r["first_id"]), int(r["last_id"]) + 1) if "first_id" in r else [int(r["local_id"])])
            keys = [f"{SIGN}/{local_id}" for local_id in ids]
            require(set(keys) <= self.sign_slots, (table, keys))
            return "documented_sprite_context", keys, self.context(self.tiles, keys)
        if table in SCOPED_OFFICE:
            return "documented_group_context", [OFFICE], self.context(self.groups, [OFFICE])
        if r.get("source_key"):
            k = r["source_key"]
            return "source_tile_context", [k], self.context(self.tiles, [k])
        group = r.get("group_id") or r.get("source_group_id") or r.get("group")
        if group:
            return "source_group_context", [group], self.context(self.groups, [group])
        return "no_furniture_key", [], {}


def table_inventory(source, objects, rules, mirrors, prior):
    result = []
    for table, (kind, sql) in objects.items():
        cols = [dict(row) for row in source.execute(f"PRAGMA table_xinfo({quote(table)})")]
        total = source.execute(f"SELECT COUNT(*) FROM {quote(table)}").fetchone()[0]
        keys = [c["name"] for c in cols if c["name"] in
                {"entry_id", "wiki_id", "group_id", "group", "source_group_id", "source_key"}]
        if table == "image_cells":
            keys = ["tileset", "local_id", "link_status"]
        if table in SCOPED_OFFICE:
            keys = ["documented_group_scope"]
        if table in ("evidence_v33_placements", "evidence_v34_level_placements"):
            keys = ["documented_atlas", "local_id"]
        if table == "evidence_v34_sign_assemblies":
            keys = ["documented_atlas", "first_id", "last_id"]
        path, digest = source_spec(table, mirrors)
        result.append({
            "table": table, "type": kind, "source_rows": total, "sql": sql, "columns": cols,
            "primary_key": [c["name"] for c in sorted(cols, key=lambda c: c["pk"]) if c["pk"]],
            "foreign_keys": [dict(r) for r in source.execute(f"PRAGMA foreign_key_list({quote(table)})")],
            "candidate_link_keys": keys, "step23_rows": prior.get(table, 0),
            "source_path": path, "source_sha256": digest, **rules[table],
        })
    return result


def exclusions(table, row, mapping, rule, mode):
    reasons = []
    if mode == "facts" and not mapping and rule != "image_cell_outside_furniture_catalog":
        reasons.append(rule)
    if table in ("v39_candidate_map_status", QUEUE) and row["map_evidence"] == "no_source_tile_link":
        reasons.append("original_candidate_has_no_source_tile")
    if table in ("v12_wiki_unlinked_proof", "v13_unlinked_wiki_candidate", "v9_wiki_missing_id",
                 "v9_wiki_missing_id_candidate"):
        reasons.append("historical_wiki_candidate_without_verified_tile")
    if table in ("v19_23_missing_png_group_diagnostics", "v20_23_original_atlas_filename_audit",
                 "v27_missing_atlas_group", "v27_missing_atlas_source_key", "v27_three_absent_atlas_filenames"):
        reasons.append("historically_missing_exact_atlas")
    return reasons


def main(args):
    require(not args.out.exists(), "Refusing to replace an existing overlay")
    check_inputs(args.raw, args.base)
    rules, refs = policy(), references()
    for path, spec in refs.items():
        require(sha(args.refs / path) == spec["sha256"], path)
    mirrors = {r["source_table_mirror"]: p for p, r in refs.items() if r["source_table_mirror"]}
    with tempfile.TemporaryDirectory(dir=args.out.parent, prefix="stage24-work-") as scratch:
        work = Path(scratch) / "overlay"
        shutil.copytree(args.base, work)
        for path in refs:
            target = work / "furniture_v39_references" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.refs / path, target)
        for fname in ("step24_common.py", "step24_table_policy.json", "step24_reference_manifest.json",
                      "import_v39_encyclopedia_step24.py", "validate_v39_encyclopedia_step24.py", "README_STEP24.md"):
            shutil.copyfile(ADJACENT / fname, work / fname)
        build(args, rules, refs, mirrors, work)
        work.rename(args.out)


def build(args, rules, refs, mirrors, work):
    h = ro(args.raw)
    db = sqlite3.connect(work / DB)
    db.execute("PRAGMA foreign_keys=ON")
    # This file is a disposable copy inside a temporary directory until commit.
    db.execute("PRAGMA journal_mode=MEMORY")
    db.execute("PRAGMA temp_store=MEMORY")
    objects = discover(h)
    require(len(objects) == 165 and set(objects) == set(rules), "Unexpected source objects")
    prior = read_json(args.base / "STEP_2_3_REPORT.json")["ledger_counts"]
    inv = table_inventory(h, objects, rules, mirrors, prior)
    registry = RegistryLinks(h)
    entries = dict(db.execute("SELECT source_key,id FROM entries WHERE kind='furniture'"))
    require(set(entries) == registry.entries and len(entries) == 2231, "baseline furniture keys")
    before = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    coverage = {}
    candidates = {k: {"identity": 0, "collected": 0, "areas": set()} for k in sorted(entries)}
    ledgers = {
        key: (work / name).open("w", encoding="utf-8", newline="\n")
        for key, name in (("rows", "furniture_v39_research_rows.jsonl"),
                          ("conflicts", "STEP_2_4_CONFLICT_LEDGER.jsonl"),
                          ("unlinked", "STEP_2_4_UNLINKED_LEDGER.jsonl"))
    }
    totals = collections.Counter()
    try:
        for spec in inv:
            t = spec["table"]
            process(t, spec, source_rows(h, t, spec["type"]), db, registry, entries, candidates, coverage, ledgers, totals, refs)
        process(SUPPLEMENT, {"section": "identity", "basis": "observation", "area": "B/E",
                            "disposition": "facts"}, obs_rows(args.refs), db, registry, entries,
                candidates, coverage, ledgers, totals, refs)
        process(QUEUE, {"section": "collected", "basis": "calculation", "area": "E", "disposition": "facts",
                       "source_path": f"{ROOT}/{CSV_QUEUE}", "source_sha256": refs[CSV_QUEUE]["sha256"]},
                enumerate(csv_rows(args.refs / CSV_QUEUE), 1), db, registry, entries, candidates, coverage, ledgers, totals, refs)
        db.commit()
    finally:
        for handle in ledgers.values():
            handle.close()
        db.close()
    with ro(work / DB) as final:
        after = {t: final.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    for row in candidates.values():
        row["areas"] = sorted(row["areas"])
    for spec in inv:
        spec["step24_raw_rows"] = coverage[spec["table"]]["raw_rows"]
        spec["step24_facts"] = coverage[spec["table"]]["facts"]
        spec["step24_link_rules"] = coverage[spec["table"]]["link_rules"]
    write_json(work / "STEP_2_4_TABLE_INVENTORY.json", inv)
    write_json(work / "STEP_2_4_FIELD_COVERAGE.json", {
        "tables": coverage, "candidates": candidates,
        "fields_retained_from_step23": {
            "name_classification_and_identity_state": ["registry_entry", "wiki_furniture"],
            "wiki_function_bed_pickup_dismantle": ["wiki_furniture"],
            "raw_material_and_sprite_properties": ["furniture_tile"],
            "wiki_name_and_classification_conflicts": ["registry_entry", "wiki_group_candidate", "furniture_source_conflict"],
        },
        "field_limits": {
            "colors_and_appearance": "기존 접촉 시트·원문에 기록된 사례에 한함",
            "material": "원본 타일 속성과 기존 관찰 범위",
            "runtime_functions_and_container_contents": "원본 속성과 위키 설명 보존. 배포판의 런타임·아이템 내용물 미검증",
            "historical_user_choices": "v39 image_cells에 저장된 v255 판정과 보류 필드의 원문 유지",
            "synthetic_wiki_groups": "2-3의 원본 정보 유지. 실제 게임 객체나 확정 디자인 수로 집계하지 않음",
        },
    })
    write_json(work / "STEP_2_4_REPORT.json", {
        "stage": "2-4", "source_objects": len(objects), "source_revision": REV,
        "source_sqlite_sha256": RAW_SHA, "source_zip_sha256": ZIP_SHA,
        "step23_overlay_sha256": BASE_ZIP_SHA,
        "base_sqlite_sha256": sha(args.base / DB), "output_sqlite_sha256": sha(work / DB),
        "before_rows": before, "after_rows": after, "counts": totals,
        "table_dispositions": collections.Counter(x["disposition"] for x in inv),
        "timeline": {"baseline": "11/21", "after_independent_validation": "12/21", "stage2_after_validation": "4/7"},
        "unverified": ["새 런타임 가구 인증", "PNG 연결·파일 검증", "전체 관계 그래프", "배포 브라우저·Windows 시험"],
    })
    h.close()
    print("Step 2-4 import", packed(dict(totals)), flush=True)


def process(table, spec, rows, db, registry, entries, candidates, coverage, ledgers, totals, refs):
    mode = spec["disposition"]
    cols = collections.defaultdict(collections.Counter)
    rules = collections.Counter()
    states = collections.Counter()
    candidate_keys = set()
    seen_rows = collections.Counter()
    source_ids = {}
    work_counts = collections.Counter()
    for rowid, row in rows:
        work_counts["source_rows"] += 1
        for key, val in row.items():
            cols[key][type(val).__name__] += 1
            if val == "" and isinstance(val, str):
                cols[key]["empty_text"] += 1
            if type(val) is int and val == 0:
                cols[key]["integer_zero"] += 1
        if mode == "excluded":
            continue
        value = packed(row)
        seen_rows[value] += 1
        if mode == "facts" or table == "furniture_source_conflict":
            rule, keys, mapping = registry.resolve(table, row)
        else:
            rule, keys, mapping = mode, [], {}
        rules[rule] += 1
        record = {"table": table, "source_row": rowid, "row": row}
        if mode in ("facts", "ledger"):
            ledgers["rows"].write(packed(record) + "\n")
            work_counts["raw_rows"] += 1
        statuses = {"conflicts": conflict_kinds(table, row), "unlinked": exclusions(table, row, mapping, rule, mode)}
        for ledger, reasons in statuses.items():
            if reasons:
                ledgers[ledger].write(packed({**record, "reasons": reasons, "candidates": sorted(mapping),
                                             "baseline_preserved": mode == "step23", "link_rule": rule,
                                             "link_keys": sorted(keys)}) + "\n")
                work_counts[ledger] += 1
        if not mapping or mode != "facts":
            continue
        work_counts["linked_rows"] += 1
        source_path = row["path"] if table == SUPPLEMENT else spec["source_path"]
        digest = refs[source_path.removeprefix(f"{ROOT}/")]["sha256"] if table == SUPPLEMENT else spec["source_sha256"]
        if source_path not in source_ids:
            source_ids[source_path] = db.execute(
                "INSERT INTO sources(label,repository,revision,path,locator,sha256) VALUES(?,?,?,?,?,?)",
                (f"v39 research {table}", REPO, REV, source_path, table, digest)).lastrowid
        state = state_for(table, row)
        for key, branch in sorted(mapping.items()):
            locator = record_locator(table, rowid, rule, keys, branch)
            note = ("기존 연구 원문. 후보 연결 근거와 그룹·타일 범위를 locator에 보존. "
                    "후보에 대한 최종 게임 인증은 원본 판정을 따름.")
            basis = ("user" if table == "image_cells" and row["v255_user_choice"] else spec["basis"])
            ev = db.execute("INSERT INTO evidence(entry_id,source_id,locator,note,basis) VALUES(?,?,?,?,?)",
                            (entries[key], source_ids[source_path], locator, note, basis)).lastrowid
            section = spec["section"]
            db.execute("INSERT INTO facts(entry_id,section,field,value_json,state,evidence_id) VALUES(?,?,?,?,?,?)",
                       (entries[key], section, f"v39_research.{table}", value, state, ev))
            states[state] += 1
            candidates[key][section] += 1
            candidates[key]["areas"].update(spec["area"].split("/"))
            candidate_keys.add(key)
            work_counts["facts"] += 1
    coverage[table] = {**dict.fromkeys(("source_rows", "raw_rows", "linked_rows", "facts", "conflicts", "unlinked"), 0),
                       **work_counts, "candidate_count": len(candidate_keys), "link_rules": rules, "fact_states": states,
                       "duplicate_payload_rows_in_source": sum(n - 1 for n in seen_rows.values()),
                       "columns": cols}
    totals.update(work_counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("raw", "base", "refs", "out"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    main(parser.parse_args())
