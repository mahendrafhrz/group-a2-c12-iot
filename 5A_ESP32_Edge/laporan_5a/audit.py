from pathlib import Path
import numpy as np,sys,re,ast,csv,hashlib
raw=Path(sys.argv[1])
def load(k):
 x=[]
 for line in (raw/f'batch{k}.dat').read_text().splitlines():
  y,*f=line.split()
  x.append([*map(float,y.split(';'))]+[float(v.split(':')[1]) for v in f])
 return np.array(x)
a=np.vstack([load(k) for k in range(1,8)])
b=np.vstack([load(k) for k in range(8,11)])
for i in range(1,7):
 c=np.vstack([a,b]);v=c[c[:,0]==i,1];print(i,sum(a[:,0]==i),sum(b[:,0]==i),len(v),min(v),max(v))
s=Path('bukti/model.rs').read_text()
def arr(k):
 return np.array(ast.literal_eval(re.search(r'pub const '+k+r': .*? = (.*?);',s,re.S)[1]),dtype='f')
def predict(x):
 z=(x.astype('f')-arr('MEAN'))/arr('SCALE')
 scores=np.tile(arr('BIAS'),(len(x),1))
 w=arr('WEIGHTS_I8');h=arr('W_SCALE')
 for i in range(128): scores+=z[:,i,None]*w[:,i]*h
 return scores.argmax(1)
p=predict(b[:,2:]); y=b[:,0].astype(int)-1
m=np.bincount(y*6+p,minlength=36).reshape(6,6)
print(m)
d=m.diagonal()
print('F1 BA Acc',np.mean(2*d/(m.sum(0)+m.sum(1))),np.mean(d/m.sum(1)),np.mean(p==y))
v=np.loadtxt('bukti/vektor_acuan.csv',delimiter=',',skiprows=1)
print('n, same labels, matches Rust simulation, mismatched ids',len(v),sum(v[:,3]==v[:,4]),sum(predict(v[:,5:])==v[:,4]),v[v[:,3]!=v[:,4],0])
print('extrema test vs sample',b[:,2:].min(),b[:,2:].max(),v[:,5:].min(),v[:,5:].max())
extremes=[]
for f in (np.argmin,np.argmax):
 i,j=np.unravel_index(f(b[:,2:]),b[:,2:].shape)
 batch,row=(8,i+1) if i<294 else ((9,i-293) if i<764 else (10,i-763))
 extremes.append([batch,row,j+1,int(y[i]),int(p[i]),*b[i,2:]])
with open('kasus_batas.csv','w',newline='') as fp:
 w=csv.writer(fp);w.writerow(['batch','baris_1_based','fitur_ekstrem','label_idx','simulasi_i8',*[f'f{k}' for k in range(1,129)]]);w.writerows(extremes)
