"""Apply the image labels and evidence gallery to the existing V3.1 viewer."""
import argparse
from pathlib import Path
import shutil

def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected framework version around {old[:80]}')
    return text.replace(old,new)

def patch(root):
    app = root/'app.py'
    source = app.read_text(encoding='utf-8')
    source = replace(source, "'/app.js','/style.css'", "'/app.js','/style.css','/step26-gallery.html','/step26-gallery.js','/step26-gallery.json'")
    app.write_text(source,encoding='utf-8')
    index = root/'static/index.html'
    html = index.read_text(encoding='utf-8')
    html = replace(html,'V3.1 / 틀 제작','V3.1 / 이미지 연결')
    html = replace(html,'</nav><div class="toc">','</nav><p><a href="/step26-gallery.html">기존 시각 연구 자료</a></p><div class="toc">')
    index.write_text(html,encoding='utf-8')
    js = root/'static/app.js'
    source = js.read_text(encoding='utf-8')
    source = replace(source, "ip.append(el('p','원본 및 방향별 이미지 연결 영역','muted'))",
                     "ip.append(el('p',preview?'원본 및 방향별 이미지 연결 영역':'연결된 이미지 없음','muted'))")
    source = replace(source, "c.getContext('2d').drawImage(img,i.x,i.y,i.width,i.height,0,0,i.width,i.height);fig.insertBefore(c,cap);",
                     """const context=c.getContext('2d',{willReadFrequently:true});context.drawImage(img,i.x,i.y,i.width,i.height,0,0,i.width,i.height);
const rgba=context.getImageData(0,0,c.width,c.height).data;let visible=false;
for(let offset=3;offset<rgba.length;offset+=4){if(rgba[offset]){visible=true;break;}}
fig.insertBefore(c,cap);
if(!visible){fig.classList.add('transparent-cell');fig.insertBefore(el('p','투명 셀 · 원본 PNG 확보','muted'),cap);}""")
    source = replace(source, "}else fig.append(el('p',i.original_path||'이미지 미확보','muted'));",
                     "}else fig.append(el('p',i.original_path?'이미지 미확보 · '+i.original_path:'이미지 미확보','muted'));")
    source = replace(source,"img.onload=()=>fig.insertBefore(img,cap);", "img.onload=()=>fig.insertBefore(img,cap);img.className='historical-image';")
    js.write_text(source,encoding='utf-8')
    css = root/'static/style.css'
    with css.open('a',encoding='utf-8') as stream:
        stream.write('\n.transparent-cell canvas { background: repeating-conic-gradient(#3a434c 0% 25%, #273039 0% 50%) 0 / 16px 16px; }\n'
                     '.image-list img.historical-image { max-width: min(620px, 100%); height: auto; }\n'
                     '.step26-gallery { max-width: 72rem; margin: auto; padding: 1.5rem; }\n'
                     '.step26-gallery li { margin-block: .5rem; overflow-wrap: anywhere; }\n')
    for name in ('step26-gallery.html','step26-gallery.js'):
        shutil.copyfile(Path(__file__).with_name(name),root/'static'/name)

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('framework_copy',type=Path)
    patch(p.parse_args().framework_copy)
