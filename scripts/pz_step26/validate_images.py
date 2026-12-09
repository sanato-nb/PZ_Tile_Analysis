"""Independently verify the Step 2-6 database and exact installed image files."""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import file_digest, sha1
import json
from pathlib import Path
from PIL import Image
import sqlite3
from itertools import zip_longest

def fail_unless(condition, message):
    if not condition:
        raise ValueError(message)

def connect(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)

def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()

def schema(db):
    return list(db.execute('SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY 1,2'))

def equal_query(before,after,query,label):
    sentinel = object()
    for index,pair in enumerate(zip_longest(before.execute(query),after.execute(query),fillvalue=sentinel),1):
        fail_unless(pair[0]==pair[1],f'Existing {label} differs at ordered row {index}')

def verify(args, old, new, v259):
    old.execute('PRAGMA query_only=ON')
    new.execute('PRAGMA query_only=ON')
    fail_unless(schema(old)==schema(new),'SQLite schema changed')
    fail_unless(all(db.execute('PRAGMA user_version').fetchone()==(2,) for db in (old,new)),'Schema version changed')
    fail_unless(new.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'SQLite integrity check failed')
    fail_unless(not new.execute('PRAGMA foreign_key_check').fetchone(),'SQLite foreign key check failed')
    stable = ('entries','facts','relations','aliases')
    keys = dict(entries='id',facts='id',relations='id',aliases='entry_id,alias')
    for table in stable:
        equal_query(old,new,f'SELECT * FROM {table} ORDER BY {keys[table]}',table)
    for table in ('sources','evidence','images'):
        n = old.execute(f'SELECT max(id) FROM {table}').fetchone()[0]
        columns = 'id,entry_id,original_path,label,facing,x,y,width,height,evidence_id' if table=='images' else '*'
        equal_query(old,new,f'SELECT {columns} FROM {table} WHERE id<={n} ORDER BY id',table)
    counts = {name:[db.execute(f'SELECT count(*) FROM {name}').fetchone()[0] for db in (old,new)]
              for name in (*stable,'sources','evidence','images')}
    fail_unless(counts['relations']==[14195,14195],'Relation cardinality differs')
    manifest = json.loads((args.output/'STEP_2_6_ASSET_MANIFEST.json').read_text())
    by_path = {}
    hashes = set()
    root = (args.assets/'assets').resolve()
    for row in manifest:
        path = (root / row['asset_path']).resolve()
        fail_unless(path.is_relative_to(root) and path.is_file(),f'Missing or escaping asset: {path}')
        fail_unless(path.stat().st_size==row['bytes'] and sha(path)==row['sha256'],f'Asset bytes changed: {path}')
        fail_unless(row['sha256'] not in hashes and row['asset_path'].casefold() not in by_path,
                    f'Duplicate asset blob or case-folded path: {path}')
        hashes.add(row['sha256'])
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im.load()
            fail_unless((im.width,im.height,im.mode,im.format)==
                        (row['width'],row['height'],row['mode'],row['format']),f'Asset decoding mismatch: {path}')
        by_path[row['asset_path'].casefold()] = row
    installed = {str(p.relative_to(root).as_posix()).casefold() for p in (root/'step26').rglob('*') if p.is_file()}
    fail_unless(installed==set(by_path),'Extra or unlisted installed files')
    canonical = {'Tiles/'+r['path']:r['sha'] for r in json.loads(args.tiles_tree.read_text())['tree'] if r['type']=='blob'}
    atlas_paths = json.loads((args.output/'STEP_2_6_ATLAS_PATHS.json').read_text())
    atlas_counts = Counter()
    attached = 0
    source_slots = set(v259.execute('SELECT DISTINCT name,local_id FROM source_slots'))
    for original,w,h,cw,ch in v259.execute('SELECT png_path,width,height,cell_width,cell_height FROM image_atlases'):
        asset = atlas_paths[original]
        alpha = None
        if asset:
            p = root/asset
            with p.open('rb') as stream:
                git_sha = sha1(f'blob {p.stat().st_size}\0'.encode())
                for chunk in iter(lambda:stream.read(1024*1024),b''):
                    git_sha.update(chunk)
            fail_unless(git_sha.hexdigest()==canonical[original],f'Pinned atlas changed: {original}')
            with Image.open(p) as im:
                fail_unless(im.size==(w,h) and im.format=='PNG',f'Atlas dimensions/format disagree: {original}')
                alpha = im.convert('RGBA').getchannel('A')
            atlas_counts['verified_files'] += 1
        else:
            atlas_counts['unavailable_files'] += 1
        existing = {r[0]:r[1:] for r in new.execute(
            """SELECT i.label, e.source_key, i.asset_path,i.status,i.x,i.y,i.width,i.height
               FROM images i JOIN entries e ON e.id=i.entry_id WHERE i.original_path=?
               AND i.id<=47100 AND e.kind='tile'""",(original,))}
        fail_unless(len(existing)==new.execute(
            "SELECT count(*) FROM images WHERE id<=47100 AND original_path=?",(original,)).fetchone()[0],
            f'Duplicate image records for {original}')
        for grid,col,row,visible,tileset,local,status in v259.execute(
            """SELECT grid_id,column_index,row_index,has_visible_pixels,tileset,local_id,link_status
               FROM image_cells WHERE png_path=?""",(original,)):
            x,y = col*cw,row*ch
            usable = x>=0 and y>=0 and x+cw<=w and y+ch<=h
            if usable and alpha is not None:
                usable = bool(alpha.crop((x,y,x+cw,y+ch)).getbbox())==bool(visible)
            atlas_counts['checked_raw_rectangles'] += 1
            fail_unless(usable, f'Atlas cell rectangle or alpha disagrees: {original} #{grid}')
            if status!='SOURCE_SLOT_LINKED_GRID_VERIFIED':
                fail_unless(local is None,f'Unverified cell claims a Local ID: {original} #{grid}')
                atlas_counts['unmapped_local_id'] += 1
                continue
            fail_unless((tileset,local) in source_slots,f'Local ID absent from source_slots: {tileset}/{local}')
            tile, asset_path, saved, sx,sy,sw,sh = existing.pop(f'v259 original grid {grid}')
            fail_unless((tile,sx,sy,sw,sh)==(f'{tileset}/{local}',x,y,cw,ch),
                        f'Local ID or rectangle differs: {original} #{grid}')
            fail_unless((saved,asset_path)==(('available',asset) if asset else ('missing',None)),
                        f'Availability differs from asset check: {original} #{grid}')
            if asset:
                attached += 1
                atlas_counts['visible' if visible else 'transparent'] += 1
        fail_unless(not existing,f'Unexpected image rows for {original}')
    fail_unless(len(atlas_paths)==406 and atlas_counts['checked_raw_rectangles']==47796 and
                atlas_counts['unmapped_local_id']==696,'Coverage ledger cardinality differs')
    relation_columns = """i.entry_id,i.asset_path,i.original_path,i.label,i.facing,i.x,i.y,i.width,i.height,i.evidence_id"""
    expected_relations = Counter(new.execute("""SELECT r.from_id,i.asset_path,i.original_path,r.relation_type,
        r.target_key,i.label,json_extract(r.detail_json,'$.source_row.source_sprite_facing'),
        i.x,i.y,i.width,i.height,r.evidence_id
        FROM relations r JOIN images i ON i.entry_id=r.to_id WHERE i.id<=47100 AND i.status='available'"""))
    labels = {'furniture_tile_wiki_direct':'위키 직접 참조','furniture_tile_group_candidate':'간접 그룹 확장 · 기존 후보',
              'furniture_tile_source_group':'원본 정의 그룹'}
    expected = Counter()
    for (entry,asset,original,kind,key,label,facing,x,y,w,h,evidence), repeat in expected_relations.items():
        expected[(entry,asset,original,labels[kind]+' · '+key+' · '+label,facing,x,y,w,h,evidence)] += repeat
    relation_max = old.execute('SELECT max(id) FROM evidence').fetchone()[0]
    actual = Counter(new.execute(f'SELECT {relation_columns} FROM images i WHERE i.id>47100 AND i.evidence_id<=?',(relation_max,)))
    fail_unless(actual==expected,'Furniture image references differ from preserved relation evidence')
    duplicates = new.execute('''SELECT count(*) FROM (
        SELECT entry_id,asset_path,original_path,label,facing,x,y,width,height,evidence_id
        FROM images GROUP BY 1,2,3,4,5,6,7,8,9,10 HAVING count(*)>1)''').fetchone()[0]
    fail_unless(duplicates==0,'Duplicate image records')
    for p,x,y,w,h in new.execute("SELECT asset_path,x,y,width,height FROM images WHERE status='available'"):
        row = by_path.get(p.casefold())
        fail_unless(row is not None and row['asset_path']==p,'Available image has missing manifest entry')
        if w is not None:
            fail_unless(min(x,y)>=0 and min(w,h)>0 and x+w<=row['width'] and y+h<=row['height'],
                        'A displayed image rectangle is out of bounds')
    visuals = list(new.execute("""SELECT i.asset_path,s.sha256,v.locator FROM images i
        JOIN evidence v ON i.evidence_id=v.id JOIN sources s ON s.id=v.source_id WHERE v.id>?""",(relation_max,)))
    if args.visual_plan:
        plan=json.loads(args.visual_plan.read_text(encoding='utf-8'))
        expected_visual = {}
        inventory = {r['original_path']:r for r in json.loads(
            (args.output/'STEP_2_6_IMAGE_INVENTORY.json').read_text(encoding='utf-8')) if r['kind']=='visual_evidence'}
        for item in plan:
            origin=item['original_path']
            row=inventory[origin]
            if row['status']!='verified':
                continue
            expected_visual[origin]=(row['asset_path'],row['sha256'])
            source=args.visual_plan.parent/item['input_path']
            fail_unless(sha(source)==row['sha256'],f'Historical image differs from input: {origin}')
            if item.get('expected_sha256'):
                fail_unless(item['expected_sha256']==row['sha256'],f'Historical SHA mismatch: {origin}')
            if item.get('git_blob'):
                data=source.read_bytes()
                fail_unless(sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()==item['git_blob'],
                            f'Historical Git blob mismatch: {origin}')
        for original,asset,checksum in new.execute('''SELECT DISTINCT i.original_path,i.asset_path,s.sha256
            FROM images i JOIN evidence v ON i.evidence_id=v.id JOIN sources s ON s.id=v.source_id WHERE v.id>?''',(relation_max,)):
            fail_unless(expected_visual.get(original)==(asset,checksum),f'Unplanned historical image: {original}')
    for p,expected_sha,locator in visuals:
        fail_unless(expected_sha==by_path[p.casefold()]['sha256'] and
                    json.loads(locator)['scope'], 'Missing visual scope or checksum mismatch')
    return {'status':'pass','table_counts_before_after':counts,'foreign_key_violations':0,
            'sqlite_integrity':'ok','schema_version':2,'preserved_original_rows':True,
            'available_original_tile_rows':attached,'atlas_audit':dict(atlas_counts),
            'distinct_asset_sha256':len(manifest),'furniture_sprite_references_verified':sum(actual.values()),
            'visual_image_references_verified':len(visuals),'duplicate_image_records':duplicates,
            'sqlite_sha256':sha(args.output/'data/encyclopedia.sqlite')}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','output','assets','v259','tiles-tree'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--visual-plan',type=Path)
    a=p.parse_args()
    with closing(connect(a.base/'data/encyclopedia.sqlite')) as old, closing(connect(a.output/'data/encyclopedia.sqlite')) as new, closing(connect(a.v259)) as src:
        result=verify(a,old,new,src)
    (a.output/'STEP_2_6_VALIDATION_REPORT.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
    main()
