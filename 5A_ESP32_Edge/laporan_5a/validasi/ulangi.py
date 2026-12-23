import sys,os,subprocess,shutil,tempfile,csv,hashlib
from pathlib import Path
base=Path(__file__).resolve().parent
os.chdir(base)
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
for line in Path('data/checksums.sha256').read_text().splitlines():
 if not line.strip():continue
 h,name=line.split()
 assert hashlib.sha256((Path('data/raw')/name).read_bytes()).hexdigest()==h
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp)
 shutil.copytree('src',root/'src')
 shutil.copytree('data',root/'data')
 for n in ('run1','run2'):
  subprocess.run([sys.executable,'src/latih.py'],check=True,cwd=root)
  (root/'hasil').rename(root/n)
  for key in ('metrik_P2.json','matriks_kerancuan.csv','skor_per_lipatan.csv'):
   file=root/n/key
   print(n,key,hashlib.sha256(file.read_bytes()).hexdigest())
   assert file.read_bytes()==(root/'run1'/key).read_bytes()
   if file.read_bytes()!=(base/n/key).read_bytes():print('Berbeda dari arsip revisi',n,key)
 shutil.copy('pembanding.py',root)
 subprocess.run([sys.executable,'pembanding.py'],check=True,cwd=root)
 if (root/'ridge.csv').read_bytes()!=Path('ridge.csv').read_bytes():print('Ridge berbeda dari arsip revisi')
