"""Install or verify the original Step 2-6 atlases for the local encyclopedia."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from urllib.parse import quote
from urllib.request import urlopen
from zipfile import ZipFile

RAW = ('https://raw.githubusercontent.com/sanato-nb/PZ_Tile_Analysis/'
       'b595589c366eb4d94829106e9f8a05c0046e8ae4/')

def file_matches(path, checksum, size):
    if not path.is_file() or path.stat().st_size!=size:
        return False
    with path.open('rb') as stream:
        value=sha256()
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            value.update(chunk)
    return value.hexdigest()==checksum

def install_one(task,root,archive,verify_only):
    original,relative,checksum,size=task
    output=root/'assets'/relative
    if file_matches(output,checksum,size):
        return 'verified'
    if verify_only:
        raise ValueError('파일 누락 또는 SHA-256 불일치')
    if output.exists():
        raise ValueError('같은 경로에 해시가 다른 파일이 있습니다')
    output.parent.mkdir(parents=True,exist_ok=True)
    if archive:
        with ZipFile(archive) as source:
            data=source.read('assets/'+relative)
    else:
        for attempt in range(3):
            try:
                with urlopen(RAW+quote(original,safe='/'),timeout=50) as response:
                    data=response.read(size+1)
                break
            except OSError:
                if attempt==2:
                    raise
                time.sleep(attempt+1)
    if len(data)!=size or sha256(data).hexdigest()!=checksum:
        raise ValueError('받은 파일의 크기 또는 SHA-256 불일치')
    temp=output.with_suffix('.download')
    with temp.open('xb') as stream:
        stream.write(data)
    temp.replace(output)
    return 'installed'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--source-zip',type=Path)
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    root=args.root.resolve()
    plan=json.loads((root/'STEP_2_6_ATLAS_PATHS.json').read_text(encoding='utf-8'))
    manifest={r['asset_path']:r for r in json.loads((root/'STEP_2_6_ASSET_MANIFEST.json').read_text(encoding='utf-8'))}
    tasks={}
    for original,relative in sorted(plan.items()):
        if relative is None:
            continue
        parts=Path(original).parts
        if not original.startswith('Tiles/') or any(p in ('.','..') for p in parts) or '\\' in original:
            raise ValueError('원본 아틀라스 경로 오류')
        row=manifest[relative]
        match=re.fullmatch(r'step26/atlas/([0-9a-f]{64})\.png',relative)
        if not match or match[1]!=row['sha256']:
            raise ValueError('설치 아틀라스 경로 또는 SHA-256 오류')
        tasks.setdefault(relative,(original,relative,row['sha256'],row['bytes']))
    counts={'verified':0,'installed':0}
    errors=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        run={pool.submit(install_one,task,root,args.source_zip,args.verify_only):task[0] for task in tasks.values()}
        for result,original in run.items():
            try:
                counts[result.result()]+=1
            except (OSError,ValueError,KeyError) as exc:
                errors.append(f'{original} · {exc}')
    print(f"아틀라스 {len(tasks)}개 중 설치 {counts['installed']}개, 기존 파일 확인 {counts['verified']}개")
    for reason in errors:
        print(reason)
    if errors:
        raise SystemExit(1)

if __name__=='__main__':
    main()
