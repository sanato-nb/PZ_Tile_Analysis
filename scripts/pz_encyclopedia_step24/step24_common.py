"""Shared source format and locations for the step 2-4 importer and audit."""
import base64
import csv
import hashlib
import json
import sqlite3
from pathlib import Path

REPO = "sanato-nb/PZ_Tile_Analysis"
REV = "6498af8407817c131648b3dbe6af40e68ba96e7f"
ROOT = "analysis/furniture_full_b42/2026-11-06"
PACK = f"{ROOT}/registry_map_v39/B42_FURNITURE_V39.zip"
ZIP_SHA = "3d88e647b868835eefd98f4bb3f06f5f27d32d95dedc58836018f40aa6a1e618"
RAW_SHA = "28c11048ea4d6b2c47dd0eb807b20aaac3fad4c856c2a5a640332b1faf5eaab7"
BASE_SHA = "d6652f483f262f491db100978fe40baef66f749dfe75e1b5fef0faa29c6f6013"
BASE_ZIP_SHA = "705232bc7898e634e87cd7c5e897480199d6580c44fadbbf1d4158a83f327d5d"
DB = Path("data/encyclopedia.sqlite")
ADJACENT = Path(__file__).resolve().parent
TABLES = ("entries", "facts", "evidence", "images", "sources", "relations", "aliases")
SIGN = "location_restaurant_generic_01"
OFFICE = "FUR-EFCE0AC5D3BB44A4"
SCOPED_OFFICE = {"evidence_v37_occurrences", "evidence_v37_subsets", "evidence_v37_unmatched",
                 "evidence_v38_desk_extension_layouts", "evidence_v38_expected_cells", "evidence_v38_neighbors"}
STATES = {"OPEN", "OPEN_NO_OBJECT_AUTOMERGE", "UNRESOLVED"}
MAP_STATES = {"wiki_exact_sprite_seen": 1252, "source_group_tile_seen": 899,
              "linked_but_no_map_hit": 69, "no_source_tile_link": 11}
CSV_QUEUE = "registry_map_v39/V39_80_MAP_EVIDENCE_QUEUE.csv"
SUPPLEMENT = "reference_observation"
QUEUE = "reference_map_queue"
# The source prose uses these exact groups, sprite ranges or render-index atlases.
# Group/atlas findings remain contextual when attached to a registry candidate.
OBSERVATIONS = (
    ("restaurant_signs_v33/V33_CAFE_SIGN_FINDINGS.md", 3, 13, "tiles", (f"{SIGN}/56", f"{SIGN}/57")),
    ("restaurant_signs_v34/V34_FINDINGS.md", 3, 18, "tiles", tuple(f"{SIGN}/{i}" for i in range(40, 58))),
    ("office_desks_v35/V35_FINDINGS.md", 3, 12, "groups", ("FUR-1BAEC04A10AC7D72", "FUR-93A2BAF20FE07365")),
    ("warning_layouts_v36/V36_FINDINGS.md", 12, 14, "tiles", ("walls_decoration_01/40", "walls_decoration_01/41")),
    ("office_subsets_v37/V37_FINDINGS.md", 3, 11, "groups", (OFFICE,)),
    ("map_review_v38/V38_FINDINGS.md", 3, 5, "groups", (OFFICE,)),
    *((("map_review_v38/V38_FINDINGS.md", i, i, "render_index_atlas", (atlas,))
       for i, atlas in enumerate(("location_community_school_01", "location_community_medical_01",
           "furniture_tables_high_01", "camping_01", "location_business_office_generic_01",
           SIGN, "signs_church", "walls_decoration_01", "walls_logs"), 11))),
)


def require(condition, context):
    if not condition:
        raise ValueError(context)


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_value(value):
    if isinstance(value, bytes):
        return {"__sqlite_blob_base64__": base64.b64encode(value).decode("ascii")}
    raise TypeError(type(value))


def packed(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, default=json_value)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def ro(path):
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def source_rows(con, name, obj_type="table"):
    # All v39 tables have rowids. Rowid stays stable in the verified source file.
    if obj_type == "table":
        query = f"SELECT _rowid_, * FROM {quote(name)} ORDER BY _rowid_"
        for record in con.execute(query):
            yield record[0], dict(zip(record.keys()[1:], tuple(record)[1:]))
    else:
        for seq, record in enumerate(con.execute(f"SELECT * FROM {quote(name)}"), 1):
            yield seq, dict(record)


def references():
    return read_json(ADJACENT / "step24_reference_manifest.json")


def policy():
    return read_json(ADJACENT / "step24_table_policy.json")


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def obs_rows(refs):
    for index, (path, first, last, scope, keys) in enumerate(OBSERVATIONS, 1):
        lines = (refs / path).read_text(encoding="utf-8").splitlines()
        require(last <= len(lines), path)
        yield index, {"path": f"{ROOT}/{path}", "first_line": first, "last_line": last,
                      "scope": scope, "source_keys": keys, "text": "\n".join(lines[first-1:last])}


def conflict_kinds(table, row):
    reasons = []
    if table == "registry_group_conflict":
        reasons.append("distinct_wiki_candidates_share_source_group")
    if table == "furniture_source_conflict":
        reasons.append("original_tile_property_conflict_preserved_in_step23")
    if row.get("value_conflict") == 1 or row.get("conflicting_attributes"):
        reasons.append("reported_property_value_conflict")
    geometry = [row.get(key) for key in ("geometry_status", "original_geometry_status", "state")]
    if any(v in ("DUPLICATE_POSITION", "collision", "COLLISION") for v in geometry):
        reasons.append("overlapping_original_positions")
    if table == "registry_review_queue" and row["reason"] in (
        "DIFFERENT_WIKI_FURNITURE_ROWS_SHARE_SAME_TILEDEF_GROUP",
        "WIKI_IMAGE_REFERENCES_MULTIPLE_TILEDEF_SOURCE_GROUPS",
    ):
        reasons.append("source_registry_conflict_or_ambiguity")
    return reasons


def state_for(table, row):
    if conflict_kinds(table, row):
        return "conflict"
    if row.get("review_state") in STATES or row.get("status") in STATES or row.get("original_warning_status") in STATES:
        return "held"
    if row.get("v255_held") == 1 or (table == "registry_review_queue" and row["manual_verified"] == 0):
        return "held"
    if table in {"v12_wiki_unlinked_proof", "v13_unlinked_wiki_candidate", "v9_wiki_missing_id",
                 "v9_wiki_missing_id_candidate", "v27_missing_atlas_group", "v27_missing_atlas_source_key"}:
        return "held"
    if table in {"v39_candidate_map_status", QUEUE}:
        return {"no_source_tile_link": "held", "linked_but_no_map_hit": "known"}.get(row["map_evidence"], "known")
    return "known"


def record_locator(table, rowid, rule, keys, branch=None):
    return packed({"table": table, "source_row": rowid, "link_rule": rule,
                   "keys": sorted(keys), "source_link_evidence": sorted(branch or [])})


def check_inputs(raw, base):
    require(sha(raw) == RAW_SHA, "v39 SQLite SHA-256")
    require(sha(base / DB) == BASE_SHA, "step 2-3 SQLite SHA-256")
    report = read_json(base / "STEP_2_3_REPORT.json")
    require(report["output_sha256"] == BASE_SHA and report["source_sqlite_sha256"] == RAW_SHA
            and report["source_zip_sha256"] == ZIP_SHA, "step 2-3 manifest digests")


def discover(con):
    return {row["name"]: (row["type"], row["sql"]) for row in con.execute(
        "SELECT name,type,sql FROM sqlite_master WHERE type IN ('table','view') "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")}


def source_spec(table, mirrors):
    if table == QUEUE:
        path = CSV_QUEUE
    else:
        path = mirrors.get(table)
    if path:
        return f"{ROOT}/{path}", references()[path]["sha256"]
    return PACK, ZIP_SHA


def schema_version(con):
    return con.execute("PRAGMA user_version").fetchone()[0]
