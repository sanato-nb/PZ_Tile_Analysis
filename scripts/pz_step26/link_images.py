"""Install verified image assets into a copy of the Step 2-5 encyclopedia."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256, sha1, file_digest
import json
from pathlib import Path
import shutil
import sqlite3
from PIL import Image

BASE_SHA = 'bec0e9d95f2f6cfcf7c81edef815a915289db11a35ace1b690ca66511a7dd6b6'
V259_SHA = 'dd3bbf980e92734369456aa0c7226825e940acc6d29156c8c5ab443a40e1408a'
V39_SHA = '28c11048ea4d6b2c47dd0eb807b20aaac3fad4c856c2a5a640332b1faf5eaab7'
TILES_TREE = '4b24399011335591bd3e9c5a5efa825441e5f678'
V259_REF = 'b595589c366eb4d94829106e9f8a05c0046e8ae4'
RELATIONS = {
    'furniture_tile_wiki_direct': '위키 직접 참조',
    'furniture_tile_group_candidate': '간접 그룹 확장 · 기존 후보',
    'furniture_tile_source_group': '원본 정의 그룹',
}

def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()

def read_db(path):
    connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    return connection

def write_json(root, name, value):
    (root / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def inspect_image(path, expected=None):
    with Image.open(path) as im:
        if expected and im.format != expected:
            raise ValueError('unexpected_image_format')
        im.verify()
    with Image.open(path) as im:
        im.load()
        return {'width': im.width, 'height': im.height, 'mode': im.mode,
                'alpha': 'A' in im.getbands() or 'transparency' in im.info, 'format': im.format}

def add_asset(assets, data, bucket, manifest, origin, image):
    key = sha256(data).hexdigest()
    suffix = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp', 'GIF': '.gif'}[image['format']]
    if key not in manifest:
        path = f'step26/{bucket}/{key}{suffix}'
        dest = assets / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        manifest[key] = {'asset_path': path, 'sha256': key, 'bytes': len(data),
                         **image, 'origins': []}
    manifest[key]['origins'].append(origin)
    return manifest[key]['asset_path']

def image_row(db, entry, asset, original, label, facing, box, status, evidence):
    db.execute('''INSERT INTO images(entry_id,asset_path,original_path,label,facing,
                  x,y,width,height,status,evidence_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
               (entry, asset, original, label, facing, *box, status, evidence))

def ledger(root, name, rows):
    with (root / name).open('w', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')

def build(args):
    base = args.base / 'data/encyclopedia.sqlite'
    for path, expected in [(base, BASE_SHA), (args.v259, V259_SHA), (args.v39, V39_SHA)]:
        if digest(path) != expected:
            raise ValueError(f'Pinned SQLite checksum mismatch: {path}')
    tree = json.loads(args.tiles_tree.read_text())
    if tree.get('sha') != TILES_TREE or tree.get('truncated'):
        raise ValueError('Expected the complete pinned Tiles Git subtree')
    blobs = {'Tiles/' + r['path']: r for r in tree['tree'] if r['type'] == 'blob'}
    args.output.mkdir(parents=True, exist_ok=False)
    shutil.copytree(args.base, args.output, dirs_exist_ok=True)
    for path in args.framework.iterdir():
        if path.name not in {'data', 'assets', 'test_results.txt', 'browser_results.txt'}:
            if path.is_dir():
                shutil.copytree(path, args.output / path.name, dirs_exist_ok=True)
            else:
                shutil.copyfile(path, args.output / path.name)
    assets = args.assets / 'assets'
    inventory, manifest, conflicts, missing = [], {}, [], []
    with closing(read_db(args.v259)) as src, closing(read_db(args.v39)) as furniture, closing(sqlite3.connect(args.output / 'data/encyclopedia.sqlite')) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE')
        tile_summary = link_tiles(args, src, db, assets, blobs, inventory, manifest, missing, conflicts)
        furniture_rows, coverage = furniture_images(db, furniture, missing)
        visual = link_visual(args, db, assets, inventory, manifest, missing, conflicts, furniture_rows)
        db.commit()
        coverage['candidates_with_any_local_image'] = db.execute(
            """SELECT count(DISTINCT i.entry_id) FROM images i JOIN entries e ON e.id=i.entry_id
               WHERE e.kind='furniture' AND i.status='available'""").fetchone()[0]
    coverage['candidate_rows'] = list(furniture_rows.values())
    write_json(args.output, 'STEP_2_6_IMAGE_INVENTORY.json', inventory)
    write_json(args.output, 'STEP_2_6_ASSET_MANIFEST.json', list(manifest.values()))
    write_json(args.output, 'STEP_2_6_TILE_IMAGE_COVERAGE.json', tile_summary)
    write_json(args.output, 'STEP_2_6_FURNITURE_IMAGE_COVERAGE.json', coverage)
    ledger(args.output, 'STEP_2_6_MISSING_IMAGES.jsonl', missing)
    ledger(args.output, 'STEP_2_6_CONFLICT_LEDGER.jsonl', conflicts)
    return {'tile_images': tile_summary, 'furniture': {k:v for k,v in coverage.items() if k!='candidate_rows'},
            'visual': visual, 'inventory_rows': len(inventory), 'unique_asset_files': len(manifest),
            'deduplicated_origins': sum(len(a['origins'])-1 for a in manifest.values()),
            'asset_bytes': sum(a['bytes'] for a in manifest.values()),
            'missing_ledger_rows': len(missing), 'conflict_ledger_rows': len(conflicts),
            'sqlite_sha256': digest(args.output / 'data/encyclopedia.sqlite')}

def link_tiles(args, src, db, assets, blobs, inventory, manifest, missing, conflicts):
    live = {}
    counts = Counter()
    origins = defaultdict(list)
    if args.drive_inventory:
        for candidate in json.loads(args.drive_inventory.read_text()):
            original = 'Tiles/' + candidate['path'].removeprefix('root/')
            origins[original].append(candidate)
    previous = {(r['original_path'], r['label']): r for r in db.execute(
        """SELECT i.*, e.source_key, json_extract(v.locator,'$.grid_id') AS evidence_grid,
                  json_extract(v.locator,'$.png_path') AS evidence_png
           FROM images i JOIN entries e ON e.id=i.entry_id JOIN evidence v ON v.id=i.evidence_id
           WHERE e.kind='tile'""")}
    if len(previous) != 47100:
        raise ValueError('Step 2-5 tile-image key cardinality differs')
    linked_keys = set()
    for a in src.execute('SELECT * FROM image_atlases ORDER BY png_path'):
        original = a['png_path']
        expected = blobs.get(original)
        live[original] = None
        counts['expected_atlases'] += 1
        counts['variable_cell_atlases'] += (a['cell_width'], a['cell_height']) != (128, 256)
        actuals = []
        for info in origins.get(original, []):
            filename = args.atlas_root / info['path']
            if len(origins[original]) > 1:
                filename = args.atlas_root.parent / 'duplicates' / (info['id'] + '.png')
            actuals.append((filename, 'google_drive', info['url'], info['size']))
        if args.git_atlases:
            actuals.append((args.git_atlases / original, 'github', original, None))
        if not origins.get(original) and not args.git_atlases:
            actuals.append((args.atlas_root / (original.removeprefix('Tiles/') if '/' in original[6:]
                           else 'root/' + original.removeprefix('Tiles/')), 'local', original, None))
        if len(origins[original]) > 1:
            conflicts.append({'kind':'duplicate_drive_path','original_path':original,
                              'drive_file_ids':[r['id'] for r in origins[original]]})
        selected = None
        verified_copies = []
        for path, provider, source_locator, source_size in actuals:
            if provider == 'github' and selected:
                continue
            row = {'kind':'v259_atlas','version':'v259','original_path':original,
                   'original_filename':Path(original).name,'source_locator':source_locator,
                   'provider':provider,'acquired_path':path.as_posix(), 'git_blob_expected':expected['sha'] if expected else None}
            inventory.append(row)
            if not path.is_file():
                row['status'] = 'file_not_acquired'
                continue
            try:
                data = path.read_bytes()
                row.update(bytes=len(data), sha256=sha256(data).hexdigest())
                row['git_blob_actual'] = sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
                row.update(inspect_image(path, 'PNG'))
                if source_size is not None and len(data) != source_size:
                    raise ValueError('provider_size_mismatch')
                if (row['width'], row['height']) != (a['width'], a['height']):
                    raise ValueError('atlas_dimensions_mismatch')
                if not expected or row['git_blob_actual'] != expected['sha']:
                    raise ValueError('pinned_git_blob_mismatch')
                if selected and selected[2]['sha256'] != row['sha256']:
                    raise ValueError('conflicting_verified_candidates')
                row['status'] = 'verified_pinned_git_blob'
                verified_copies.append(row)
                if not selected:
                    selected = (path, data, row)
            except (OSError, ValueError) as error:
                row.update(status='held', reason=str(error))
                conflicts.append(row)
        cells = list(src.execute('SELECT * FROM image_cells WHERE png_path=? ORDER BY grid_id', (original,)))
        if len(cells) != a['grid_cells']:
            raise ValueError(f'Atlas cell ledger cardinality mismatch: {original}')
        if selected:
            path, data, row = selected
            asset = add_asset(assets, data, 'atlas', manifest, {'kind':'v259_atlas','original_path':original},
                              {k:row[k] for k in ('width','height','mode','format','alpha')})
            live[original] = asset
            for copy in verified_copies:
                copy['asset_path'] = asset
            counts['verified_source_file_copies'] += len(verified_copies)
            counts['verified_atlases'] += 1
            counts['atlas_bytes'] += len(data)
            with Image.open(path) as im:
                alpha = im.convert('RGBA').getchannel('A')
        else:
            alpha = None
            missing.append({'kind':'original_atlas_not_acquired_or_verified','original_path':original})
        for c in cells:
            w, h = a['cell_width'], a['cell_height']
            x, y = c['column_index']*w, c['row_index']*h
            visible = bool(c['has_visible_pixels'])
            counts['raw_cells'] += 1
            counts['raw_visible' if visible else 'raw_transparent'] += 1
            valid = (min(x,y) >= 0 and min(w,h)>0 and x+w<=a['width'] and y+h<=a['height'])
            if valid and alpha is not None:
                valid = bool(alpha.crop((x,y,x+w,y+h)).getbbox()) == visible
            if not valid:
                conflicts.append({'kind':'rectangle_or_alpha_mismatch','path':original,'grid_id':c['grid_id']})
            if c['link_status'] != 'SOURCE_SLOT_LINKED_GRID_VERIFIED':
                counts['unmapped_local_id'] += 1
                missing.append({'kind':'local_id_not_verified','original_path':original,'grid_id':c['grid_id'],
                                'v259_has_visible_pixels':visible})
                continue
            key = f"{c['tileset']}/{c['local_id']}"
            title = f"v259 original grid {c['grid_id']}"
            old = previous.pop((original, title))
            if (old['source_key'],old['x'],old['y'],old['width'],old['height'],
                old['evidence_grid'],old['evidence_png'],old['status']) != (key,x,y,w,h,c['grid_id'],original,'missing'):
                raise ValueError(f'Step 2-5 image differs from exact v259 cell: {key}')
            linked_keys.add(key)
            counts['checked_existing_image_rows'] += 1
            if valid and selected:
                db.execute("UPDATE images SET asset_path=?,status='available' WHERE id=?", (live[original],old['id']))
                counts['available_visible' if visible else 'available_transparent'] += 1
            else:
                missing.append({'kind':'mapped_asset_unavailable','source_key':key,'original_path':original,'grid_id':c['grid_id']})
    if previous:
        raise ValueError('Unmatched preexisting image rows')
    for e, in db.execute("SELECT source_key FROM entries WHERE kind='tile' ORDER BY source_key"):
        if e not in linked_keys:
            missing.append({'kind':'tile_has_no_v259_image_cell','source_key':e})
            counts['tiles_without_original_cell'] += 1
    counts['unique_original_linked_tiles'] = len(linked_keys)
    counts['available_rows'] = counts['available_visible'] + counts['available_transparent']
    counts['unique_tiles_with_available_cell'] = db.execute(
        "SELECT count(DISTINCT entry_id) FROM images WHERE status='available'").fetchone()[0]
    if tuple(counts[k] for k in ('expected_atlases','raw_cells','checked_existing_image_rows',
                                'unmapped_local_id','tiles_without_original_cell','variable_cell_atlases')) != (
                                406,47796,47100,696,14382,35):
        raise ValueError('Unexpected v259 coverage totals')
    write_json(args.output, 'STEP_2_6_ATLAS_PATHS.json', live)
    return dict(counts)

def furniture_images(db, source, missing):
    candidates = {r['source_key']:{'entry_id':r['id'],'relation_count':0,'available_sprite_count':0,
                   'available_visual_count':0} for r in db.execute("SELECT id,source_key FROM entries WHERE kind='furniture'")}
    urls = dict(source.execute('SELECT entry_id,photo_url FROM registry_entry'))
    assert set(urls) == set(candidates)
    sprites = defaultdict(list)
    for r in db.execute("SELECT * FROM images WHERE status='available' ORDER BY id"):
        sprites[r['entry_id']].append(r)
    relations = Counter()
    for r in db.execute('SELECT r.*,e.source_key FROM relations r JOIN entries e ON e.id=r.from_id ORDER BY r.id'):
        candidate = candidates[r['source_key']]
        candidate['relation_count'] += 1
        label = RELATIONS[r['relation_type']]
        source_row = json.loads(r['detail_json'])['source_row']
        facing = source_row.get('source_sprite_facing')
        if not sprites[r['to_id']]:
            missing.append({'kind':'furniture_relation_without_atlas_cell','entry':r['source_key'],
                            'relation_id':r['id'],'relation_type':r['relation_type'],'tile':r['target_key']})
        for p in sprites[r['to_id']]:
            image_row(db, r['from_id'],p['asset_path'],p['original_path'],
                      f"{label} · {r['target_key']} · {p['label']}", facing,
                      (p['x'],p['y'],p['width'],p['height']),'available', r['evidence_id'])
            candidate['available_sprite_count'] += 1
            relations[r['relation_type']] += 1
    for k, c in candidates.items():
        c.update(external_wiki_image_url=urls[k] or None, external_wiki_image_installed=False)
        if not c['relation_count']:
            missing.append({'kind':'furniture_no_original_tile_relation','entry':k})
        if urls[k]:
            missing.append({'kind':'wiki_external_url_not_installed','entry':k,'url':urls[k]})
    return candidates, {'candidates':len(candidates),
        'candidates_with_sprite':sum(bool(c['available_sprite_count']) for c in candidates.values()),
        'candidates_without_original_relation':sum(not c['relation_count'] for c in candidates.values()),
        'wiki_external_url_only':sum(bool(u) for u in urls.values()), 'sprite_references_by_relation_type':dict(relations)}

def link_visual(args, db, assets, inventory, manifest, missing, conflicts, candidates):
    if not args.visual_plan:
        return {'visual_plan':'not_provided'}
    plan = json.loads(args.visual_plan.read_text(encoding='utf-8'))
    keys = {(r['kind'],r['source_key']):r['id'] for r in db.execute('SELECT id,kind,source_key FROM entries')}
    counts = Counter()
    gallery = []
    seen = set()
    for item in plan:
        src = args.visual_plan.parent / item['input_path']
        origin = item['original_path']
        row = {k:v for k,v in item.items() if k!='links'}
        row.update(acquired_path=src.as_posix(), original_filename=Path(origin).name, kind='visual_evidence')
        inventory.append(row)
        if not src.is_file():
            row.update(status='file_not_acquired')
            missing.append(row)
            continue
        try:
            data = src.read_bytes()
            row.update(bytes=len(data),sha256=sha256(data).hexdigest())
            row.update(inspect_image(src))
            if item.get('expected_sha256') and row['sha256'] != item['expected_sha256']:
                raise ValueError('historical_sha256_mismatch')
            if item.get('git_blob') and sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()!=item['git_blob']:
                raise ValueError('historical_git_blob_mismatch')
            if not item.get('expected_sha256') and not item.get('git_blob'):
                raise ValueError('historical_checksum_not_recorded')
        except (ValueError, OSError) as error:
            row.update(status='held',reason=str(error))
            conflicts.append(row)
            continue
        row.update(status='verified')
        asset = add_asset(assets,data,'visual',manifest,{'kind':'visual_evidence','original_path':origin},
                          {k:row[k] for k in ('width','height','mode','format','alpha')})
        row['asset_path'] = asset
        row['linked_entries'] = 0
        counts['verified_files'] += 1
        source_id = None
        for link in item['links']:
            key = (link['kind'],link['key'])
            entry = keys.get(key)
            if not entry:
                missing.append({'kind':'historical_evidence_entry_unmatched','original_path':origin,'key':key})
                continue
            facing = link.get('facing')
            record_key = (entry,asset,facing,link['scope'])
            if record_key in seen:
                continue
            seen.add(record_key)
            if source_id is None:
                source_id = db.execute(
                    'INSERT INTO sources(label,repository,revision,path,locator,sha256) VALUES(?,?,?,?,?,?)',
                    (item['label'],item.get('repository'),item['version'],origin,item.get('reference'),row['sha256'])).lastrowid
            evidence = db.execute(
                "INSERT INTO evidence(entry_id,source_id,locator,note,basis) VALUES(?,?,?,?,'observation')",
                (entry,source_id,json.dumps(link,ensure_ascii=False),link['scope'])).lastrowid
            image_row(db,entry,asset,origin,item['label']+' · '+link['scope'],facing,
                      (None,None,None,None),'available',evidence)
            row['linked_entries'] += 1
            counts['entry_references'] += 1
            counts['references_'+item['category']] += 1
            if link['scope'].startswith('v255 사용자 판정 참조'):
                counts['v255_user_references'] += 1
            if link['scope'].startswith('v255 기존 맵 장면 참조'):
                counts['v255_other_references'] += 1
            if key[0]=='furniture':
                candidates[key[1]]['available_visual_count'] += 1
        counts['files_with_entry_references' if row['linked_entries'] else 'gallery_only_files'] += 1
        counts['files_'+item['category']] += 1
        gallery.append({k:row[k] for k in ('asset_path','label','original_path','version','category','linked_entries')})
    write_json(args.output / 'static', 'step26-gallery.json', gallery)
    for key,candidate in candidates.items():
        if not candidate['available_sprite_count'] and not candidate['available_visual_count']:
            missing.append({'kind':'furniture_no_verified_local_image','entry':key})
    return dict(counts)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('base','v259','v39','tiles-tree','atlas-root','framework','output','assets'):
        p.add_argument('--'+name,type=Path,required=True)
    for name in ('drive-inventory','git-atlases','visual-plan'):
        p.add_argument('--'+name,type=Path)
    a = p.parse_args()
    report = build(a)
    write_json(a.output,'STEP_2_6_REPORT.json',report)
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':
    main()
