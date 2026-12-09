#!/usr/bin/env python3
"""Read the installed overlay back and independently compare it with both inputs."""
import argparse
import collections
import itertools
import json
from pathlib import Path

from step24_common import (
    CSV_QUEUE, DB, MAP_STATES, OFFICE, QUEUE, REPO, REV, ROOT, SCOPED_OFFICE, SIGN, SUPPLEMENT,
    TABLES, check_inputs, conflict_kinds, csv_rows, discover, obs_rows, packed, policy, quote,
    read_json, references, require, ro, schema_version, sha, source_rows, source_spec, state_for,
    write_json,
)


def verify_baseline(before, after):
    definition = "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name"
    require(before.execute(definition).fetchall() == after.execute(definition).fetchall(), "SQLite schema changed")
    require(schema_version(before) == schema_version(after) == 2, "SQLite target schema version")
    counts = {}
    for name in TABLES:
        table = quote(name)
        if name in {"relations", "aliases"}:
            require(before.execute(f"SELECT * FROM {table}").fetchall() ==
                    after.execute(f"SELECT * FROM {table}").fetchall() == [], name)
            counts[name] = (0, 0)
            continue
        max_id = before.execute(f"SELECT MAX(id) FROM {table}").fetchone()[0]
        baseline = before.execute(f"SELECT * FROM {table} ORDER BY id")
        preserved = after.execute(f"SELECT * FROM {table} WHERE id<=? ORDER BY id", (max_id,))
        before_count = 0
        for a, b in itertools.zip_longest(baseline, preserved):
            require(a is not None and b is not None and tuple(a) == tuple(b), (name, "baseline row", before_count))
            require(all(type(x) is type(y) for x, y in zip(a, b)), (name, "baseline value type", before_count))
            before_count += 1
        n = after.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if name in {"entries", "images"}:
            require(n == before_count, (name, "unexpected additions"))
        counts[name] = (before_count, n)
    return counts


def verify_prior(source, baseline, overlay, db):
    for original in baseline.rglob("*"):
        if original.is_file() and original.relative_to(baseline) != DB:
            require(sha(original) == sha(overlay / original.relative_to(baseline)),
                    ("modified previous overlay resource", original.name))
    previous = collections.Counter()
    with (overlay / "furniture_v39_original_rows.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            previous[record["table"], packed(record["row"])] += 1
    source_counts = read_json(baseline / "STEP_2_3_REPORT.json")["ledger_counts"]
    originals = collections.Counter((t, packed(r)) for t in source_counts for _, r in source_rows(source, t))
    require(previous == originals, "stage 2-3 original records mismatch")
    # Compare the original entry metadata independently of the previous overlay.
    original_entries = {tuple(row) for row in source.execute(
        """SELECT r.entry_id,r.display_name,r.category,r.source_system,
                  CASE WHEN r.source_system='WIKI' THEN w.name ELSE r.display_name END
           FROM registry_entry AS r LEFT JOIN wiki_furniture AS w USING(wiki_id)""")}
    projected = {tuple(row) for row in db.execute(
        "SELECT source_key,display_name,category,original_name,status,identity_text,scope FROM entries WHERE kind='furniture'")}
    require(len(projected) == len(original_entries) == 2231, "candidate cardinality")
    require(projected == {(k, name, category or None, original, "original_only", None, "research")
                          for k, name, category, _, original in original_entries}, "candidate metadata or status")
    require(dict(collections.Counter(row[3] for row in original_entries)) == {"WIKI": 1268, "B42_SOURCE_ONLY": 963},
            "candidate source makeup")
    require(db.execute("SELECT COUNT(*) FROM entries WHERE kind='tile'").fetchone()[0] == 61418, "tile count")
    require(source_counts["furniture_group"] == 1863 and source_counts["furniture_tile"] == 8219
            and source_counts["registry_entry_group"] == 2226 and source_counts["registry_entry_tile"] == 14195,
            "stage 2-3 source totals")
    return originals.total()


def verify_map(source, refs):
    found = collections.Counter()
    evidence = {}
    for r in source.execute(
        """SELECT e.entry_id,e.display_name,e.source_system,COUNT(DISTINCT r.source_key) AS linked,
             COUNT(DISTINCT CASE WHEN r.evidence='EXACT_WIKI_IMAGE_SPRITE_KEY' AND m.placements>0 THEN r.source_key END) AS wiki,
             COUNT(DISTINCT CASE WHEN r.evidence='SOURCE_ONLY_TILEDEF_GROUP' AND m.placements>0 THEN r.source_key END) AS original,
             COUNT(DISTINCT CASE WHEN r.evidence='SAME_TILEDEF_NAME_STYLE_SOURCE_GROUP_UNCONFIRMED' AND m.placements>0
                                 THEN r.source_key END) AS expanded
           FROM registry_entry e LEFT JOIN registry_entry_tile r USING(entry_id)
           LEFT JOIN v39_source_tile_map m USING(source_key) GROUP BY e.entry_id"""):
        entry, name, system, linked, wiki, original, expanded = r
        if wiki:
            state = "wiki_exact_sprite_seen"
        elif original:
            state = "source_group_tile_seen"
        elif linked:
            require(not expanded, ("expansion-only observation requires review", entry))
            state = "linked_but_no_map_hit"
        else:
            state = "no_source_tile_link"
        found[state] += 1
        evidence[entry] = (name, system, linked, wiki, original, expanded, state)
    recorded = {row[0]: tuple(row)[1:] for row in source.execute(
        """SELECT entry_id,display_name,source_system,linked_keys,exact_wiki_keys_seen,source_only_keys_seen,
                  expanded_keys_seen,map_evidence FROM v39_candidate_map_status""")}
    require(recorded == evidence and found == MAP_STATES, "candidate map recomputation mismatch")
    for table, expected in (("v39_maps", (4914, 3321)), ("v39_source_tile_map", (8219, 7389)),
                            ("v39_source_group_map", (1852, 1783))):
        require(tuple(source.execute(f"SELECT COUNT(*),SUM(placements>0) FROM {table}").fetchone()) == expected, table)
        require(source.execute(f"SELECT SUM(placements) FROM {table}").fetchone()[0] == 21565654, table)
    queue = list(csv_rows(refs / CSV_QUEUE))
    require(len(queue) == len({r["entry_id"] for r in queue}) == 80, "map follow-up queue")
    require({r["entry_id"] for r in queue} == {k for k, data in recorded.items()
            if data[-1] in ("no_source_tile_link", "linked_but_no_map_hit")}, "incorrect follow-up queue")
    return found


def verify_references(source, refs):
    matches = {}
    for path, meta in references().items():
        require(sha(refs / path) == meta["sha256"], ("source document hash", path))
        table = meta["source_table_mirror"]
        if not table:
            continue
        sql = collections.Counter(tuple("" if x is None else str(x) for x in r)
                                  for r in source.execute(f"SELECT * FROM {quote(table)}"))
        csv = collections.Counter(tuple(r.values()) for r in csv_rows(refs / path))
        require(sql == csv, ("upstream CSV mismatch", path))
        matches[table] = csv.total()
    require(len(matches) == 26, "CSV mirror count")
    return matches


def audit_targets(h):
    ids = dict(h.execute("SELECT entry_id,entry_id FROM registry_entry"))
    wikis = dict(h.execute("SELECT wiki_id,entry_id FROM registry_entry WHERE source_system='WIKI'"))
    contexts = {"tile": collections.defaultdict(lambda: collections.defaultdict(set)),
                "group": collections.defaultdict(lambda: collections.defaultdict(set))}
    for typ, query in {
        "tile": "SELECT source_key,entry_id,evidence FROM registry_entry_tile ORDER BY source_key,entry_id",
        "group": "SELECT source_group_id,entry_id,role FROM registry_entry_group ORDER BY source_group_id,entry_id",
    }.items():
        for k, entry, source_grade in h.execute(query):
            contexts[typ][k][entry].add(source_grade)
    panes = collections.defaultdict(set)
    for atlas, group in h.execute('SELECT DISTINCT atlas,"group" FROM evidence_v38_render_index'):
        panes[atlas].add(group)
    tiles = {r[0] for r in h.execute("SELECT source_key FROM furniture_tile")}

    sign_slots = dict(h.execute("SELECT DISTINCT local_id,name FROM source_slots WHERE name=?", (SIGN,)))

    def expected(table, r):
        group = r.get("group_id") or r.get("source_group_id") or r.get("group")
        if r.get("entry_id"):
            return "registry_entry", {r["entry_id"]}, ({ids[r["entry_id"]]: {"EXPLICIT_ENTRY_KEY"}}
                                                      if r["entry_id"] in ids else {})
        if r.get("wiki_id"):
            return "wiki_id", {r["wiki_id"]}, ({wikis[r["wiki_id"]]: {"EXPLICIT_WIKI_KEY"}}
                                               if r["wiki_id"] in wikis else {})
        typ = "tile"
        rule = "source_tile_context"
        if table == SUPPLEMENT:
            scope = r["scope"]
            keys = set(r["source_keys"])
            if scope == "render_index_atlas":
                keys = set().union(*(panes[k] for k in keys))
                typ, rule = "group", "atlas_summary_render_index_context"
            elif scope == "groups":
                typ, rule = "group", "documented_group_context"
            else:
                rule = "documented_sprite_context"
        elif table in SCOPED_OFFICE:
            typ, rule, keys = "group", "documented_group_context", {OFFICE}
        elif table in ("evidence_v33_placements", "evidence_v34_level_placements", "evidence_v34_sign_assemblies"):
            lo = int(r.get("first_id", r.get("local_id")))
            hi = int(r.get("last_id", r.get("local_id")))
            keys = {f"{atlas}/{i}" for i, atlas in sign_slots.items() if lo <= i <= hi}
            require(len(keys) == hi - lo + 1, (table, "sign atlas scope"))
            rule = "documented_sprite_context"
        elif table == "image_cells":
            if r["link_status"] != "SOURCE_SLOT_LINKED_GRID_VERIFIED":
                return "image_cell_without_verified_source_slot", set(), {}
            key = f'{r["tileset"]}/{r["local_id"]}'
            if key not in tiles:
                return "image_cell_outside_furniture_catalog", {key}, {}
            keys = {key}
        elif r.get("source_key"):
            keys = {r["source_key"]}
        elif group:
            typ, rule, keys = "group", "source_group_context", {group}
        else:
            return "no_furniture_key", set(), {}
        expected_links = collections.defaultdict(set)
        for key in keys:
            for entry, grades in contexts[typ].get(key, {}).items():
                expected_links[entry] |= grades
        return rule, keys, expected_links

    return expected


def expect_unlinked(t, row, targets, resolution, action):
    # Match these by source state rather than the emitted ledger's counts.
    reasons = []
    if action == "facts" and not targets and resolution != "image_cell_outside_furniture_catalog":
        reasons.append(resolution)
    if t in (QUEUE, "v39_candidate_map_status") and row["map_evidence"] == "no_source_tile_link":
        reasons.append("original_candidate_has_no_source_tile")
    if t in {"v12_wiki_unlinked_proof", "v13_unlinked_wiki_candidate", "v9_wiki_missing_id",
             "v9_wiki_missing_id_candidate"}:
        reasons.append("historical_wiki_candidate_without_verified_tile")
    if t in {"v19_23_missing_png_group_diagnostics", "v20_23_original_atlas_filename_audit",
             "v27_missing_atlas_group", "v27_missing_atlas_source_key", "v27_three_absent_atlas_filenames"}:
        reasons.append("historically_missing_exact_atlas")
    return reasons


def verify_appended(h, after, before, out, refs):
    fact_ceiling = before.execute("SELECT MAX(id) FROM facts").fetchone()[0]
    ev_ceiling = before.execute("SELECT MAX(id) FROM evidence").fetchone()[0]
    src_ceiling = before.execute("SELECT MAX(id) FROM sources").fetchone()[0]
    # Read facts from the output database through the keys and evidence a caller uses.
    facts = iter(after.execute(
        """SELECT f.id,f.field,f.section,f.value_json,f.state,f.unit,ev.id,ev.locator,ev.basis,e.source_key,
                  s.id,s.label,s.repository,s.revision,s.path,s.locator,s.sha256,e.kind
           FROM facts f JOIN entries e ON e.id=f.entry_id JOIN evidence ev ON ev.id=f.evidence_id
           JOIN sources s ON s.id=ev.source_id WHERE f.id>? ORDER BY f.id""", (fact_ceiling,)))
    resolve = audit_targets(h)
    inv = read_json(out / "STEP_2_4_TABLE_INVENTORY.json")
    coverage_file = read_json(out / "STEP_2_4_FIELD_COVERAGE.json")
    coverage = coverage_file["tables"]
    candidate_coverage = {k: {"identity": 0, "collected": 0, "areas": set()}
                          for k, in h.execute("SELECT entry_id FROM registry_entry")}
    rules = policy()
    ref_meta = references()
    mirrors = {r["source_table_mirror"]: p for p, r in ref_meta.items() if r["source_table_mirror"]}
    objects = discover(h)
    require(len(inv) == 165 and {i["table"] for i in inv} == set(objects) == set(rules), "source inventory coverage")
    data = {}
    for spec in inv:
        t = spec["table"]
        kind, sql = objects[t]
        columns = [dict(r) for r in h.execute(f"PRAGMA table_xinfo({quote(t)})")]
        keys = [dict(r) for r in h.execute(f"PRAGMA foreign_key_list({quote(t)})")]
        primary_key = [c["name"] for c in sorted(columns, key=lambda c: c["pk"]) if c["pk"]]
        require((spec["type"], spec["sql"], spec["columns"], spec["foreign_keys"], spec["primary_key"]) ==
                (kind, sql, columns, keys, primary_key), (t, "inventory columns and keys"))
        require(all(spec[k] == v for k, v in rules[t].items()), (t, "inventory decision"))
        data[t] = (spec, source_rows(h, t, kind))
    data[SUPPLEMENT] = ({"disposition": "facts", "section": "identity", "basis": "observation", "area": "B/E"},
                        obs_rows(refs))
    data[QUEUE] = ({"disposition": "facts", "section": "collected", "basis": "calculation", "area": "E"},
                   enumerate(csv_rows(refs / CSV_QUEUE), 1))
    total = collections.Counter()
    per_table = {}
    source_ids = set()
    last_ev = ev_ceiling
    with (out / "furniture_v39_research_rows.jsonl").open(encoding="utf-8") as raw_book, \
         (out / "STEP_2_4_CONFLICT_LEDGER.jsonl").open(encoding="utf-8") as conflict_book, \
         (out / "STEP_2_4_UNLINKED_LEDGER.jsonl").open(encoding="utf-8") as unlinked_book:
        for t, (spec, rows) in data.items():
            group = collections.Counter()
            payloads = collections.Counter()
            fields = collections.defaultdict(collections.Counter)
            state_counts = collections.Counter()
            link_rules = collections.Counter()
            candidate_keys = set()
            action = spec["disposition"]
            for rowid, original in rows:
                group["source_rows"] += 1
                for key, value in original.items():
                    fields[key][type(value).__name__] += 1
                    if isinstance(value, str) and not value:
                        fields[key]["empty_text"] += 1
                    if type(value) is int and value == 0:
                        fields[key]["integer_zero"] += 1
                if action == "excluded":
                    continue
                payload = packed(original)
                payloads[payload] += 1
                resolution, keys, targets = resolve(t, original) if action == "facts" or t == "furniture_source_conflict" else (action, set(), {})
                link_rules[resolution] += 1
                book_row = {"table": t, "source_row": rowid, "row": original}
                if action in {"facts", "ledger"}:
                    require(raw_book.readline().rstrip("\n") == packed(book_row), (t, rowid, "raw preservation"))
                    group["raw_rows"] += 1
                for tag, handle, reasons in (
                    ("conflicts", conflict_book, conflict_kinds(t, original)),
                    ("unlinked", unlinked_book, expect_unlinked(t, original, targets, resolution, action)),
                ):
                    if reasons:
                        book_row_full = {**book_row, "reasons": reasons, "candidates": sorted(targets),
                                         "baseline_preserved": action == "step23", "link_rule": resolution,
                                         "link_keys": sorted(keys)}
                        require(handle.readline().rstrip("\n") == packed(book_row_full), (tag, t, rowid))
                        group[tag] += 1
                if action != "facts" or not targets:
                    continue
                group["linked_rows"] += 1
                state = state_for(t, original)
                for candidate in sorted(targets):
                    fact = next(facts, None)
                    require(fact is not None, ("missing fact", t, rowid, candidate))
                    fid, field, section, value, actual_state, unit, ev, locator, basis, key, sid, label, repo, rev, path, sloc, digest, kind = fact
                    require((field, section, value, actual_state, unit, key, kind) ==
                            (f"v39_research.{t}", spec["section"], payload, state, None, candidate, "furniture"),
                            (t, rowid, candidate, "fact content, type or classification", fid))
                    require((ev, repo, rev, sloc, label) == (last_ev + 1, REPO, REV, t, f"v39 research {t}")
                            and sid > src_ceiling, (t, rowid, ev, "evidence provenance"))
                    require(json.loads(locator) == {"table": t, "source_row": rowid, "link_rule": resolution,
                            "keys": sorted(keys), "source_link_evidence": sorted(targets[candidate])},
                            (t, rowid, candidate, "link and locator"))
                    require(basis == ("user" if t == "image_cells" and original["v255_user_choice"] else spec["basis"]),
                            (t, rowid, "basis"))
                    expected_path, expected_sha = (source_spec(t, mirrors) if t != SUPPLEMENT else
                        (original["path"], ref_meta[original["path"].removeprefix(f"{ROOT}/")]["sha256"]))
                    require((path, digest) == (expected_path, expected_sha), (path, digest, "source path or digest"))
                    last_ev = ev
                    source_ids.add(sid)
                    group["facts"] += 1
                    state_counts[state] += 1
                    candidate_keys.add(candidate)
                    candidate_coverage[candidate][section] += 1
                    candidate_coverage[candidate]["areas"].update(spec["area"].split("/"))
            if t in objects:
                require(spec["source_rows"] == group["source_rows"] and spec["step24_raw_rows"] == group["raw_rows"]
                        and spec["step24_facts"] == group["facts"] and spec["step24_link_rules"] == dict(link_rules),
                        (t, "inventory counts"))
            count_snapshot = {**dict.fromkeys(("source_rows", "raw_rows", "linked_rows", "facts", "conflicts", "unlinked"), 0),
                              **group, "candidate_count": len(candidate_keys), "link_rules": link_rules,
                              "fact_states": state_counts, "columns": fields,
                              "duplicate_payload_rows_in_source": sum(n - 1 for n in payloads.values())}
            require(packed(count_snapshot) == packed(coverage[t]), (t, "field coverage"))
            per_table[t] = count_snapshot
            total.update(group)
        require(next(facts, None) is None, "extra or duplicate appended facts")
        require(not any(handle.readline() for handle in (raw_book, conflict_book, unlinked_book)), "extra ledger rows")
    require(after.execute("SELECT COUNT(*) FROM evidence WHERE id>?", (ev_ceiling,)).fetchone()[0] == total["facts"],
            "extra or missing evidence")
    require({r[0] for r in after.execute("SELECT id FROM sources WHERE id>?", (src_ceiling,))} == source_ids,
            "extra or missing sources")
    for row in candidate_coverage.values():
        row["areas"] = sorted(row["areas"])
    require(candidate_coverage == coverage_file["candidates"], "candidate coverage")
    require(all(row["collected"] and row["identity"] for row in candidate_coverage.values()), "candidate fact coverage")
    return total, per_table


def main(args):
    check_inputs(args.raw, args.base)
    refs = args.out / "furniture_v39_references"
    with ro(args.raw) as h, ro(args.base / DB) as before, ro(args.out / DB) as after:
        for label, con in (("v39", h), ("step23", before), ("step24", after)):
            require([r[0] for r in con.execute("PRAGMA integrity_check")] == ["ok"], (label, "integrity_check"))
            require(not list(con.execute("PRAGMA foreign_key_check")), (label, "foreign_key_check"))
        counts = verify_baseline(before, after)
        prior_rows = verify_prior(h, args.base, args.out, after)
        map_counts = verify_map(h, refs)
        csv_mirrors = verify_references(h, refs)
        counts_verified, per_table = verify_appended(h, after, before, args.out, refs)
        report = read_json(args.out / "STEP_2_4_REPORT.json")
        require(report["counts"] == dict(counts_verified), "import report count agreement")
        require(report["before_rows"] == {k: v[0] for k, v in counts.items()} and
                report["after_rows"] == {k: v[1] for k, v in counts.items()}, "reported table counts")
        output_sha = sha(args.out / DB)
        require(report["output_sqlite_sha256"] == output_sha, "reported SQLite digest")
    write_json(args.out / "STEP_2_4_VALIDATION_REPORT.json", {
        "result": "PASS", "sqlite_sha256": output_sha, "sqlite_schema_user_version": 2,
        "source_inventory_objects_verified": 165, "step23_original_row_multiset_verified": prior_rows,
        "append_only_baseline": True, "preserved_furniture_candidates": 2231, "preserved_tiles": 61418,
        "sqlite_integrity": "ok", "foreign_key_violations": 0, "schema_unchanged": True,
        "missing_or_extra_facts": 0, "duplicate_migration_facts": 0, "candidate_merges": 0,
        "candidate_status_changes": 0, "new_game_certifications": 0,
        "checked_source_and_append_counts": counts_verified, "table_counts_before_after": counts,
        "actual_facts_per_table": {t: rec["facts"] for t, rec in per_table.items()},
        "source_payload_repetitions_retained": {t: rec["duplicate_payload_rows_in_source"]
                                                for t, rec in per_table.items() if rec["duplicate_payload_rows_in_source"]},
        "verified_csv_mirror_rows": csv_mirrors, "map_counts_independently_recomputed": map_counts,
        "source_links_and_paths_verified": True, "raw_type_preservation_verified": True,
        "overall": {"completed": 12, "total": 21, "percent": 57.14},
        "stage2": {"completed": 4, "total": 7, "percent": 57.14},
    })
    print("Step 2-4 independent audit PASS", packed(dict(counts_verified)), output_sha, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("raw", "base", "out"):
        p.add_argument(f"--{arg}", type=Path, required=True)
    main(p.parse_args())
