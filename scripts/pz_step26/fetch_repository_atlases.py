"""Fetch the existing, pinned repository atlas blobs for use in a local build."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from urllib.parse import quote

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('tiles_tree',type=Path)
    p.add_argument('destination',type=Path)
    a=p.parse_args()
    tree=json.loads(a.tiles_tree.read_text())
    if tree['truncated'] or tree['sha']!='4b24399011335591bd3e9c5a5efa825441e5f678':
        p.error('Expected the complete v259 Tiles subtree')
    items=[r['path'] for r in tree['tree'] if r['type']=='blob' and r['path'].endswith('.png')]
    if len(items)!=406:
        p.error('Expected 406 atlas paths')
    revision='b595589c366eb4d94829106e9f8a05c0046e8ae4'
    raw=f'https://raw.githubusercontent.com/sanato-nb/PZ_Tile_Analysis/{revision}/Tiles/'
    def fetch(item):
        path=a.destination/'Tiles'/item
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix('.png.partial')
        subprocess.run(['curl','-fsSL','--retry','4','--max-time','60', raw+quote(item,safe='/'),
                        '-o',str(temp)],check=True)
        temp.replace(path)
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(fetch,items))

if __name__=='__main__':
    main()
