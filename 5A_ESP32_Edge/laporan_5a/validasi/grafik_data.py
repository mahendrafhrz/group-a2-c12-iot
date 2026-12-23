from pathlib import Path
import csv
base=Path(__file__).resolve().parent
with open(base/'run1/skor_per_lipatan.csv') as f,open(base/'ridge.csv') as g,open(base.parent/'model.dat','w') as out:
 r=list(csv.DictReader(g))[-4:-1]
 for v,w in zip(csv.DictReader(f),r):
  assert v['batch_uji']==w['uji']
  print(w['uji'],v['macro_f1'],w['macro_f1'],file=out)
