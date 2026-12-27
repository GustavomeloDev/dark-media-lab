"""Planos feitos de imagem, em 1080x1920 e 24 quadros: exército, carros de guerra e o rosto."""
import sys,json,cv2,numpy as np,subprocess
T={c[0]:c[2] for c in json.load(open('ep/tempo.json'))['cenas']};W,H=1080,1920
rng=np.random.default_rng(4)
def fbm(w,h,n=5):
    o=np.zeros((h,w),'float32')
    for k in range(n): o+=cv2.resize(rng.random((2+2**(k+1),2+2**(k+1))).astype('float32'),(w,h),interpolation=cv2.INTER_CUBIC)*.55**k
    return (o-o.min())/(o.max()-o.min())
def enq(im,cx,cy,z,rot=0):
    """recorte com centro (cx,cy) em fração e zoom z sobre o quadro que cobre a tela"""
    h,w=im.shape[:2];e=max(W/w,H/h)*z;M=cv2.getRotationMatrix2D((cx*w,cy*h),rot,e);M[0,2]+=W/2-cx*w;M[1,2]+=H/2-cy*h
    return cv2.warpAffine(im,M,(W,H),flags=cv2.INTER_LANCZOS4,borderMode=cv2.BORDER_REFLECT)
def saida(n): return subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r','24','-i','-','-c:v','libx264','-crf','14','-preset','veryfast','-pix_fmt','yuv420p',f'ep/p-{n}.mp4'],stdin=subprocess.PIPE)
_f=fbm(1700,900);_k=np.linspace(0,1,300)[None];_f[:,:300]=_f[:,:300]*_k+_f[:,1400:]*(1-_k);po=np.concatenate([_f[:,:1400]]*2,1)
def poeira(im,t,vel,cor,f,y0):
    x=int(vel*t*W)%1390;d=cv2.resize(po[:,x:x+1000],(W,H-y0));d=np.clip((d-.42)*2.2,0,1)*np.linspace(0,1,H-y0)[:,None]**.6*f
    o=im.astype('float32');o[y0:]=o[y0:]*(1-d[...,None])+np.array(cor,'float32')*d[...,None];return o
def grad(o,b,g,r): return np.clip(o*np.array([b,g,r],'float32'),0,255)
def carros(n,arq,cx,cy,z0,z1,tom,rot):
    im=cv2.imread(f'ep/{arq}.png');im=cv2.addWeighted(im,1.25,cv2.GaussianBlur(im,(0,0),2),-.25,0);p=saida(n);N=T[n];N1=36 if n=='B2' else 0
    for q in range(N1):
        o=cv2.resize(cv2.imread(f'ep/r-R-{q:04d}.png'),(W,H),interpolation=cv2.INTER_LANCZOS4)[:H];t=q/24;o=poeira(o,t,-.6,(70,120,190),.6,900);o=poeira(o,t+3,-1.2,(60,105,165),.6,1180);p.stdin.write(np.clip(o,0,255).astype('uint8').tobytes())
    N-=N1
    for q in range(N):
        t=q/24;s=q/N;tr=np.sin(t*np.array([31.,27.]))*.0022
        o=enq(im,cx+.03*s+tr[0],cy+tr[1],z0+(z1-z0)*s,rot);o=poeira(o,t,.55,(70,120,190),.55,900);o=poeira(o,t+3,1.1,(60,105,165),.45,1250);p.stdin.write(grad(o,*tom).astype('uint8').tobytes())
    p.stdin.close();p.wait()
def rosto():
    c=cv2.imread('ceu.png');r=cv2.imread('ep/rosto1-r.png',-1).astype('float32');a=r[...,3:]/255;_b=cv2.imread('ep/braco-r.png',-1)[640:1140,300:490,:3];manto=cv2.GaussianBlur(cv2.resize(_b,(W,H),interpolation=cv2.INTER_CUBIC),(0,0),5).astype('float32');manto*=.62*(1-.55*np.exp(-((np.arange(W)-W/2)/260.)**2))[None,:,None];p=saida('C2');N=T['C2'];h,w=r.shape[:2]
    for q in range(N):
        t=q/24;s=q/N;s=s*s*(3-2*s);bg=cv2.GaussianBlur(enq(c,.52+.05*s,.36,1.35+.05*s),(0,0),7).astype('float32')*np.array([1.0,.82,.72])
        e=1.41+.10*s;M=np.float32([[e,0,W/2-w*e*.5+6*np.sin(t*.9)],[0,e,690-650*e+4*np.sin(t*1.7)]])
        f=cv2.warpAffine(r[...,:3],M,(W,H),flags=cv2.INTER_LANCZOS4,borderMode=cv2.BORDER_REFLECT);m=cv2.warpAffine(a[...,0],M,(W,H),borderMode=cv2.BORDER_REFLECT)
        yb=int(h*e+M[1,2])
        ld=np.clip((np.abs(np.arange(W)-W/2-10)-150)/170.,0,1)[None]; ld=ld*ld*(3-2*ld); mt=np.clip((np.arange(H)[:,None]-(h*e+M[1,2]-170-330*ld))/(165+300*ld),0,1); mt=mt*mt*(3-2*mt); f=f*(1-mt[...,None])+manto*mt[...,None]; m=np.maximum(m,mt)
        o=bg*(1-m[...,None])+f*np.array([.95,.93,.97])*m[...,None];o=poeira(o,t,.5,(95,85,80),.28,700);yy=np.arange(H)[:,None,None];v=1-.45*np.clip((yy-1330)/520.,0,1)**1.2;p.stdin.write(np.clip(o*v,0,255).astype('uint8').tobytes())
    p.stdin.close();p.wait()
for n in sys.argv[1:]:
    if n=='C2': rosto()
    if n=='A1': carros('A1','sil5',.52,.55,1.04,1.24,(.8,.8,.86),0)
    if n=='B2': carros('B2','sil2b',.5,.46,1.03,1.2,(.8,.8,.86),0)
    print(n,'pronta')
