import hashlib,json,pathlib,sqlite3,zipfile,collections
from PIL import Image
P=pathlib.Path
def sig(rows):
 return hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
root=P('original')
with zipfile.ZipFile(root/'analysis/current/v259/PZ_v259_full_SQLite.zip') as z:
 n,=[n for n in z.namelist() if n.endswith('.sqlite')]
 P('v259.sqlite').write_bytes(z.read(n))
assert hashlib.sha256(P('v259.sqlite').read_bytes()).hexdigest()=='dd3bbf980e92734369456aa0c7226825e940acc6d29156c8c5ab443a40e1408a'
c=sqlite3.connect('v259.sqlite');files=[];cells=[];counts=collections.Counter()
for path,w,h,cw,ch in c.execute('select png_path,width,height,cell_width,cell_height from image_atlases order by png_path'):
 data=(root/path).read_bytes();digest=hashlib.sha256(data).hexdigest()
 with Image.open(root/path) as im:im.verify()
 with Image.open(root/path) as im:
  im.load();assert im.size==(w,h) and im.format=='PNG'
  files.append([path,digest,len(data),w,h,im.mode,im.format])
  alpha=im.convert('RGBA').getchannel('A')
 for grid,col,row,visible,tileset,local,status in c.execute('select grid_id,column_index,row_index,has_visible_pixels,tileset,local_id,link_status from image_cells where png_path=?',(path,)):
  x,y=col*cw,row*ch
  assert min(x,y)>=0 and x+cw<=w and y+ch<=h
  actual=int(bool(alpha.crop((x,y,x+cw,y+ch)).getbbox()))
  assert actual==visible,(path,grid)
  cells.append([path,grid,x,y,cw,ch,actual,tileset,local,status])
  counts['visible' if actual else 'transparent']+=1
  counts['linked' if status=='SOURCE_SLOT_LINKED_GRID_VERIFIED' else 'unlinked']+=1
assert len(files)==406 and len(cells)==47796
out={'status':'PASS','files':len(files),'file_bytes':sum(x[2] for x in files),'file_signature':sig(files),'cell_signature':sig(cells),'cells':len(cells),'counts':dict(counts)}
P('STEP_3_3_ORIGINAL_ATLAS_AUDIT.json').write_text(json.dumps(out,indent=2)+'\n');print('ATLAS33',json.dumps(out),flush=True)
