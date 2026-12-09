"""Resolve documented historical image references against complete pinned Git subtrees and local archives."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import re

from link_images import read_db, digest

REPO = 'sanato-nb/PZ_Tile_Analysis'
FURNITURE_REF = '6498af8407817c131648b3dbe6af40e68ba96e7f'
TILE_REF = 'b595589c366eb4d94829106e9f8a05c0046e8ae4'

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def records(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        yield from csv.DictReader(stream)

def add_link(item, kind, key, scope, locator, facing=None):
    item['links'].append(dict(kind=kind, key=key, scope=scope, locator=locator, facing=facing))

def new_item(path, origin, version, category, label, **metadata):
    return dict(input_path=str(path), original_path=origin, version=version, category=category,
                label=label, links=[], **metadata)

def v31(root):
    v = root / 'v31'
    ref = 'v31_신규24992_접촉시트증거.csv'
    rows = list(records(v / ref))
    current = v.parent.parent / ref
    if current.is_file() and digest(current)!=digest(v / ref):
        raise ValueError('Standalone and checkpoint v31 evidence CSV differ')
    full = list(records(v / 'v31_전체33600_시각접촉시트검토현황.csv'))
    assert len(full)==33600 and sum(r['v31_new_contact_screened']=='1' for r in full)==24992
    csv_index = {(r['tile_set'],int(r['local_id']),int(r['page_no']),r['visual_sheet_path'],r['sheet_sha256'])
                 for r in rows if r['individual_identity_certified']=='0'}
    page_index = read_json(v / 'page_index.json')
    assert len(rows)==len(csv_index)==24992 and len(page_index)==339
    assert csv_index=={(r['source_tileset'],local,r['page'],r['image'],r['sha256'])
                       for r in page_index for local in r['ids']}
    for r in page_index:
        name = r['image']
        item = new_item(Path('v31')/name,'v31/'+name,'tile-v31','tile_v31_contact','v31 접촉 시트',
                        expected_sha256=r['sha256'],reference=ref)
        for local in r['ids']:
            add_link(item,'tile',f"{r['source_tileset']}/{local}",'시트 수록 · 개별 정체 미확정',
                     {'page':r['page'],'local_id':local})
        yield item

def followups(root):
    names = ['PZ_B42_v39_Evidence_Followup'+suffix for suffix in ('','_02','_03','_04')]
    for version,name in enumerate(names,1):
        folder = root/name
        meta = read_json(folder/'manifest.json')
        manifest = meta['files_sha256']
        images = {}
        for path,sha in sorted(manifest.items()):
            if Path(path).suffix.lower() not in ('.png','.jpg','.webp'):
                continue
            category = 'furniture_followup_assembly' if path.startswith('assemblies/') else 'furniture_followup'
            images[path] = new_item(Path(name)/path,name+'/'+path,f'v39-followup-{version:02}',category,
                                    '기존 조립 관찰' if category.endswith('assembly') else '기존 가구 후속 시각 근거',
                                    expected_sha256=sha,repository=REPO,reference='manifest.json')
        if version in (1,2):
            record, file = ('sprite_observations.csv','PZ_v39_sprite_sheet.png') if version==1 else ('sprite_crops.csv','sprite_comparison.png')
            for index,row in enumerate(records(folder/record),1):
                add_link(images[file],'tile',row['source_key'],'기존 스프라이트 비교 시트',{'table':record,'row':index,'record':row})
        if version==2:
            for row in records(folder/'neighborhood_render_sources.csv'):
                file = Path(row['path']).stem+'_neighborhood.png'
                if file in images:
                    add_link(images[file],'tile',row['source_key'],'기존 맵 장면 수록',
                             {'table':'neighborhood_render_sources.csv','record':row})
        if version==3:
            for row in records(folder/'assembly_parts.csv'):
                add_link(images[row['assembly_image']],'furniture',row['entry_id'],'기존 조립 관찰 · 출처 좌표',
                         {'table':'assembly_parts.csv','facing':row['facing'],'image':row['assembly_image']},row['facing'])
        if version==4:
            for row in records(folder/'candidate_status.csv'):
                for file in row['current_image'].split('|'):
                    if file in images:
                        add_link(images[file],'furniture',row['entry_id'],'기존 후속 비교 · 원래 판정 유지',
                                 {'table':'candidate_status.csv','record':row})
            for row in records(folder/'poster_assembly.csv'):
                add_link(images['poster_reassembled.png'],'tile',row['source_key'],'기존 조립 관찰 · 원래 판정 유지',
                         {'table':'poster_assembly.csv','record':row},row['visual_facing'])
        yield from images.values()

def git_images(root, trees, v39):
    items = {}
    master = next((root/'git/review').glob('v255_*/MASTER_ALL_*.csv'),None)
    user = next((root/'git/review').glob('v255_*/USER68_*.csv'),None)
    master_rows = list(records(master)) if master else []
    user_rows = {r['source_key']:r for r in records(user)} if user else {}
    explicit = {r['latest_evidence_BC_path'] for r in master_rows if r['latest_evidence_BC_path']}
    for prefix,tree,ref,wanted in trees:
        assert not tree['truncated']
        for row in tree['tree']:
            path = row['path']
            if ((not path.startswith(wanted) and prefix+'/'+path not in explicit)
                    or Path(path).suffix.lower() not in ('.png','.jpg','.jpeg','.webp')):
                continue
            origin = prefix+'/'+path
            directory = path.split('/')[2] if prefix=='analysis' else path.split('/')[0]
            version = re.search(r'v\d+',directory).group()
            category = 'furniture_git_history' if prefix=='analysis' else 'tile_git_history'
            items[origin] = new_item(Path('git')/origin,origin,version,category,
                                     ('기존 가구 시각 근거 ' if prefix=='analysis' else '기존 타일 시각 근거 ') + version,
                                     git_blob=row['sha'],repository=REPO,source_commit=ref,reference=directory)
    by_digest = defaultdict(list)
    for item in items.values():
        path = root/item['input_path']
        if path.is_file():
            by_digest[digest(path)].append(item)

    directions = defaultdict(set)
    source_groups = defaultdict(set)
    with read_db(v39) as source:
        for entry,group,facing in source.execute('SELECT entry_id,group_id,facing FROM registry_orientation'):
            directions[group,facing].add(entry)
        for entry,group in source.execute('SELECT entry_id,source_group_id FROM registry_entry_group'):
            source_groups[group].add(entry)
        for num in range(15,21):
            table = f'v{num}_visual_part_observation'
            for row in source.execute(f'SELECT * FROM {table}'):
                r = dict(row)
                for item in by_digest[r['contact_sheet_sha256']]:
                    if item['version'] == f'v{num}':
                        add_link(item,'furniture',r['entry_id'],'접촉 시트 · 기존 단일 부품 관찰',{'table':table,'record':r})
        for table,version,hash_key in (
            ('v21_direct_multisprite_grid_visual_observation','v21','contact_png_sha256'),
            ('v26_new_direct_original_png_grid_visual','v26','contact_png_sha256')):
            for row in source.execute(f'SELECT * FROM {table}'):
                r = dict(row)
                for item in by_digest[r[hash_key]]:
                    if item['version']!=version:
                        continue
                    for entry in sorted(directions[r['group_id'],r['Facing']]):
                        add_link(item,'furniture',entry,'기존 그룹·방향 접촉 시트 · 그룹 참조',
                                 {'table':table,'record':r},r['Facing'])
        for row in source.execute('SELECT * FROM evidence_v38_render_index'):
            r = dict(row)
            path = 'analysis/furniture_full_b42/2026-11-06/map_review_v38/V38_'+r['atlas']+'.png'
            if path in items:
                for entry in sorted(directions[r['group'],r['facing']]):
                    add_link(items[path],'furniture',entry,'기존 맵 배치 시트 · 그룹 참조',
                             {'table':'evidence_v38_render_index','record':r},r['facing'])
        for item in items.values():
            if item['version'] in ('v4','v6'):
                match = re.search(r'_(FUR-[0-9A-F]{14,16})\.jpg$',item['original_path'])
                if match:
                    group = match[1]
                    # Both galleries use the original group identifier in the artwork filename.
                    for entry in sorted(source_groups[group]):
                        add_link(item,'furniture',entry,'기존 원본 그룹 접촉 시트 · 그룹 참조',
                                 {'group_id':group,'git_path':item['original_path']})
    for path in sorted((root/'git/review').glob('v244_*/*QUEUE.csv')):
        for row in records(path):
            number = int(row['source_index'])
            prefix = path.parent.name
            routes = [item for name,item in items.items() if name.startswith(
                f'review/{prefix}/A_ORIGINAL_RGBA_28/A_{number:05d}_')]
            if len(routes)==1:
                add_link(routes[0],'tile',row['source_key'],'기존 원본 확대 및 관찰 보류 기록',
                         {'table':path.name,'status':row.get('source_status_change'),'source_index':number})
    for path in sorted((root/'git/review').glob('v251_*/ALL188_COMPLETE*.csv')):
        for row in records(path):
            for field,scope in (
                ('single_use_original_B_C_panel','기존 맵 대조 장면 · 잠정 판정'),
                ('A_only_contact_sheet','기존 원본 접촉 시트 · 잠정 판정')):
                item = items.get(row[field])
                if item:
                    add_link(item,'tile',row['source_key'],scope,{'table':path.name,'record':row})
    for path in sorted((root/'git/review').glob('v251_*/OCCLUSION_74*.csv')):
        for row in records(path):
            item = items.get(f"review/{path.parent.name}/occlusion74/{row['diagnostic_contact']}")
            if item:
                add_link(item,'tile',row['source_key'],'기존 가림 진단 장면 · 보류 기록',
                         {'table':path.name,'record':row})
    for row in master_rows:
        path = row['latest_evidence_BC_path']
        if not path:
            continue
        key = row['source_key']
        if path not in items:
            # This is a documented reference. Retain it even if the asset is inaccessible.
            items[path] = new_item(Path('git')/path,path,'v255','tile_git_history',
                                   'v255 기존 시각 자료',repository=REPO,reference=master.name)
        if key in user_rows:
            assert user_rows[key]['latest_evidence_BC_path'] == path
        scope = 'v255 사용자 판정 참조 · 원래 판정 유지' if key in user_rows else 'v255 기존 맵 장면 참조 · 원래 판정 유지'
        locator = {'table':user.name if key in user_rows else master.name,'record':user_rows.get(key,row)}
        add_link(items[path],'tile',key,scope,locator)
    return items

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('visual-root','analysis-tree','review-tree','v39'):
        p.add_argument('--'+name,type=Path,required=True)
    a = p.parse_args()
    items = git_images(a.visual_root,
        [('analysis',read_json(a.analysis_tree),FURNITURE_REF,('furniture_full_b42/',)),
         ('review',read_json(a.review_tree),TILE_REF,('v244_','v251_'))],a.v39)
    output = [*v31(a.visual_root),*followups(a.visual_root),*items.values()]
    (a.visual_root/'plan.json').write_text(json.dumps(output,ensure_ascii=False),encoding='utf-8')
    print(f'Image plan: {len(output)} files')

if __name__=='__main__':
    main()
