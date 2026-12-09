"""Exercise the actual V3.1 viewer against installed Step 2-6 assets."""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

def find_entries(db):
    return {
        'visible_tile': db.execute("SELECT entry_id FROM images WHERE id<=47100 AND label='v259 original grid 0' AND original_path='Tiles/2x/advertising_01.png'").fetchone()[0],
        'transparent_tile': db.execute("""SELECT i.entry_id FROM images i JOIN facts f ON f.evidence_id=i.evidence_id
             WHERE i.id<=47100 AND i.original_path='Tiles/2x/advertising_01.png' AND json_extract(f.value_json,'$.cell.has_visible_pixels')=0 LIMIT 1""").fetchone()[0],
        'variable_size_tile': db.execute('SELECT entry_id FROM images WHERE id<=47100 AND width!=128 AND status=\'available\' LIMIT 1').fetchone()[0],
        'unlinked_tile': db.execute("SELECT id FROM entries e WHERE kind='tile' AND NOT EXISTS (SELECT 1 FROM images WHERE entry_id=e.id) LIMIT 1").fetchone()[0],
        'multidirectional_furniture': db.execute("""SELECT i.entry_id FROM images i JOIN entries e ON e.id=i.entry_id
            WHERE e.kind='furniture' AND i.x IS NOT NULL GROUP BY i.entry_id
            HAVING count(DISTINCT i.facing)>=4 AND count(*)>=5 ORDER BY count(*) LIMIT 1""").fetchone()[0],
        'assembled_evidence': db.execute("""SELECT entry_id FROM images WHERE original_path LIKE '%/assemblies/%'
            GROUP BY entry_id HAVING count(DISTINCT facing)>=2 LIMIT 1""").fetchone()[0],
        'v31_sheet': db.execute("SELECT entry_id FROM images WHERE original_path LIKE 'v31/contact_sheets/%' LIMIT 1").fetchone()[0],
        'user_review_evidence': db.execute("SELECT entry_id FROM images WHERE label LIKE '%v255 사용자 판정 참조%' LIMIT 1").fetchone()[0],
    }

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('viewer',type=Path)
    p.add_argument('--chromium',default='/usr/bin/chromium')
    a=p.parse_args()
    root=a.viewer.resolve()
    db_path=root/'data/encyclopedia.sqlite'
    with sqlite3.connect(db_path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        cases=find_entries(db)
    results={}
    with subprocess.Popen([sys.executable,str(root/'app.py'),'--port','0','--no-browser'],
                          stdout=subprocess.PIPE,text=True,cwd=root) as server:
        try:
            url=server.stdout.readline().split()[1]
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=a.chromium,headless=True,args=['--no-sandbox'])
                page=browser.new_page()
                errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(url)
                page.wait_for_selector('#results .entry',timeout=20000)
                for case,entry in cases.items():
                    page.evaluate('(id) => openEntry(id)',entry)
                    figs=page.locator('#detail .image-list figure')
                    if case=='unlinked_tile':
                        page.get_by_text('연결된 이미지 없음',exact=True).wait_for()
                    elif case=='transparent_tile':
                        page.get_by_text('투명 셀 · 원본 PNG 확보',exact=True).first.wait_for()
                    elif case=='v31_sheet':
                        page.locator('img.historical-image[alt^="v31 접촉 시트"]').first.wait_for()
                    elif case=='user_review_evidence':
                        page.locator('img.historical-image[alt*="v255 사용자 판정 참조"]').first.wait_for()
                    elif case=='assembled_evidence':
                        page.locator('img.historical-image[alt^="기존 조립 관찰"]').nth(1).wait_for()
                    elif case=='multidirectional_furniture':
                        page.locator('#detail .image-list canvas').first.wait_for()
                        assert len({caption.split(' · ')[-3] for caption in
                                    page.locator('#detail .image-list figcaption').all_text_contents()})>=4
                    else:
                        canvas=page.locator('#detail .image-list canvas').first
                        canvas.wait_for()
                        if case=='variable_size_tile':
                            assert canvas.evaluate('(node) => node.width')!=128
                        else:
                            assert canvas.evaluate('(node) => node.getContext("2d").getImageData(0,0,node.width,node.height).data.some((v,i)=>i%4===3&&v>0)')
                    results[case]={'entry_id':entry,'image_cards':figs.count(),'status':'pass'}
                page.goto(url+'/step26-gallery.html')
                page.locator('#gallery li a').first.wait_for()
                path=page.locator('#gallery li a').first.get_attribute('href')
                with urlopen(url+path,timeout=5) as response:
                    assert response.headers['Content-Type'].startswith('image/')
                results['historical_gallery']={'listed_files':page.locator('#gallery li').count(),'status':'pass'}
                assert not errors,errors
                browser.close()
        finally:
            server.terminate()
    (root/'STEP_2_6_BROWSER_REPORT.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(results,ensure_ascii=False))

if __name__=='__main__':
    main()
