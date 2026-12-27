"""Retoques nas imagens geradas: rosto do 11º dia (pálido, olheiras, pálpebra baixa) e emblema falso do carro."""
import cv2,numpy as np
a=cv2.imread('ep/jovemb2.png').astype('float32');h,w=a.shape[:2];Y,X=np.mgrid[0:h,0:w].astype('float32')
E=[(340,450),(515,455)]
d=sum(5.5*np.exp(-((X-x)/30)**2-((Y-(y-9))/9.5)**2) for x,y in E)
b=cv2.remap(a,X,Y-d,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
m=sum(np.exp(-((X-x)/40)**2-((Y-(y+27+((X-x)/40)**2*-9))/11)**2) for x,y in E).clip(0,1)[...,None]
b=b*(1-m*np.array([.20,.34,.27]));g=b.mean(2,keepdims=True)
verm=np.clip((b[...,2:]-b[...,1:2]-12)/40,0,1);k=.36+.22*cv2.GaussianBlur(verm.astype('float32'),(0,0),3)[...,None];b=(b*(1-k)+g*np.array([.97,.99,1.02])*k)*np.array([1.0,.97,.94])
cv2.imwrite('ep/jovemb2t.png',b.clip(0,255).astype('uint8'))
c=cv2.imread('ep/carrod1.png');s=c.shape[0]/700;k=np.zeros(c.shape[:2],'uint8');cv2.ellipse(k,(int(105*s),int(413*s)),(int(8*s),int(6*s)),0,0,360,255,-1);cv2.imwrite('ep/carrod1b.png',cv2.inpaint(c,k,4,cv2.INPAINT_TELEA))
