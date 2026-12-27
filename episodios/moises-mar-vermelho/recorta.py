import sys,numpy as np,cv2,onnxruntime as o
s=o.InferenceSession('bir.onnx',providers=['CPUExecutionProvider']);n=s.get_inputs()[0]
for f in sys.argv[1:]:
    im=cv2.imread(f+'.png');h,w=im.shape[:2]
    x=cv2.resize(im,(1024,1024))[:,:,::-1].astype('float32')/255
    x=((x-[.485,.456,.406])/[.229,.224,.225]).astype('float32').transpose(2,0,1)[None]
    m=s.run(None,{n.name:x})[-1][0,0]
    if m.min()<0 or m.max()>1: m=1/(1+np.exp(-m))
    m=cv2.resize(m,(w,h));a=np.clip((m-.08)/.84,0,1)
    ys,xs=np.where(a>.5);print(f,h,w,'caixa',xs.min(),xs.max(),ys.min(),ys.max(),'cobre',round(a.mean(),3))
    cv2.imwrite(f+'-r.png',np.dstack([im,(a*255).astype('uint8')]))
