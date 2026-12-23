from src.muat import muat_semua
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import RidgeClassifier
from sklearn.metrics import f1_score, balanced_accuracy_score,accuracy_score
import numpy as np,csv
from pathlib import Path
d=muat_semua()
def data(batches):
 return np.vstack([d[i][0] for i in batches]).astype('f'), np.concatenate([d[i][1] for i in batches])-1
def fit(n,a):
 return make_pipeline(StandardScaler(),RidgeClassifier(alpha=a,solver='cholesky')).fit(*data(range(1,n+1)))
def score(model,batches):
 x,y=data(batches); p=model.predict(x)
 return [f1_score(y,p,average='macro',labels=np.unique(y)),balanced_accuracy_score(y,p),accuracy_score(y,p)]
with open('ridge.csv','w') as f:
 w=csv.writer(f);w.writerow(['alpha','latih_sampai','uji','macro_f1','balanced_acc','akurasi'])
 means={}
 for a in [1,10,100,1000]:
  vals=[]
  for j in [5,6,7]:
   m=score(fit(j-1,a),[j]); vals.append(m[0]);w.writerow([a,j-1,j,*m])
  means[a]=np.mean(vals)
 print(means)
 a=max(means,key=means.get); model=fit(7,a)
 for j in (8,9,10,0):
  m=score(model,[j] if j else [8,9,10]);w.writerow([a,7,j or '8-10',*m]);print(j,m)
