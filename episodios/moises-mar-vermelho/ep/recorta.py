"""Recorta, acende a borda e anota a caixa: [x0,x1,y0,y1,[centro do corpo, altura do corpo em pixels]]"""
import sys,os,json,numpy as np,cv2,onnxruntime as o
s=o.InferenceSession('bir.onnx',providers=['CPUExecutionProvider']);n=s.get_inputs()[0]
C=json.load(open('ep/caixas.json')) if os.path.exists('ep/caixas.json') else {}
C['mo1-g.png']=[68,577,58,1290,[322,1232]]
for f in sys.argv[1:]:
    im=cv2.imread(f'ep/{f}.png');h,w=im.shape[:2];x=cv2.resize(im,(1024,1024))[:,:,::-1].astype('float32')/255
    x=((x-[.485,.456,.406])/[.229,.224,.225]).astype('float32').transpose(2,0,1)[None];m=s.run(None,{n.name:x})[-1][0,0]
    if m.min()<0 or m.max()>1: m=1/(1+np.exp(-m))
    a=np.clip((cv2.resize(m,(w,h))-.08)/.84,0,1);ys,xs=np.where(a>.5);y0,y1=int(ys.min()),int(ys.max())
    ero=cv2.GaussianBlur(cv2.erode(a,np.ones((5,5))),(0,0),5);Y=np.arange(h)[:,None];rim=np.clip(a-ero,0,1)*a*np.clip((y1-Y)/(.75*(y1-y0)),.15,1)
    b=np.clip(im+rim[...,None]*np.array([70,150,235])*1.1,0,255)*(1-.45*np.clip((Y-(y1-150))/150.,0,1))[...,None]
    cv2.imwrite(f'ep/{f}-r.png',np.dstack([b,a*255]).astype('uint8'))
    meio=(a>.5)[int(y0+.35*(y1-y0)):int(y0+.7*(y1-y0))];cx=float(np.where(meio)[1].mean()) if f.startswith('braco') else float(xs.mean())
    corpo=y1-y0
    if f.startswith('braco'):  # a altura do corpo vai do cabelo aos pés, sem o cajado erguido
        col=(a>.5)[:,int(cx)-25:int(cx)+25].mean(1);corpo=y1-int(np.where(col>.6)[0][0])
    C[f'ep/{f}-r.png']=[int(xs.min()),int(xs.max()),y0,y1-8,[cx,corpo-8]];print(f,w,h,C[f'ep/{f}-r.png'],flush=True)
json.dump(C,open('ep/caixas.json','w'))
