"""Vídeo 6: cenas de imagem com movimento. uso: filme.py CENA... | junta"""
import sys,json,cv2,os,subprocess,numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
cv2.setNumThreads(1)
W,H,R=1080,1920,24;T=json.load(open('ep/tempo.json'));CE={c:(a/R,n) for c,a,n in T['cenas']};LEG=T['leg']
ESC=json.load(open('ep/escolha.json')) if os.path.exists('ep/escolha.json') else {}
NM={'jovemc':'jovemb2t'};arq=lambda n:f"ep/{NM.get(n,n)}{ESC.get(n,1)}.png"
ss=lambda x:float(np.clip(x,0,1)**2*(3-2*np.clip(x,0,1)))
def le(n):
    im=cv2.imread(arq(n));e=max(W/im.shape[1],H/im.shape[0])*1.0
    im=cv2.resize(im,None,fx=e*1.12,fy=e*1.12,interpolation=cv2.INTER_CUBIC);return cv2.addWeighted(im,1.35,cv2.GaussianBlur(im,(0,0),2.2),-.35,0)
YY,XX=np.mgrid[0:H,0:W].astype('float32');NX,NY=(XX-W/2)/(W/2),(YY-H/2)/(H/2)
def cam(im,z=1,cx=.5,cy=.5,prof=0,rot=0,dx=0,dy=0,mx=None):
    """câmera: zoom z, centro (cx,cy) e prof = quanto a borda anda mais que o centro (sensação de avançar)"""
    h,w=im.shape[:2];r2=(NX**2*.32+NY**2);e=1/(z*(1+prof*r2))*(w/W)/1.12;c,s=np.cos(rot),np.sin(rot);x=(XX-W/2)*e;y=(YY-H/2)*e
    mxx=(c*x-s*y)+cx*w+dx;myy=(s*x+c*y)+cy*h+dy
    if mx is not None: mxx=mxx+mx[0];myy=myy+mx[1]
    return cv2.remap(im,mxx.astype('float32'),myy.astype('float32'),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT).astype('float32')
rng=np.random.default_rng(6)
def ruido(w,h,ini=4,n=5):
    o=np.zeros((h,w),'float32')
    for k in range(n): o+=cv2.resize(rng.random((int(ini*2**k*h/w)+2,ini*2**k+2)).astype('float32'),(w,h),interpolation=cv2.INTER_CUBIC)*.55**k
    return (o-o.min())/(o.max()-o.min())
VIN=(1-.40*np.clip((NX**2*.7+NY**2*.75)-.25,0,1.2)**1.3)[...,None]
PQ=rng.random((70,5))
def po(o,t,f=.5,cor=(190,200,215)):
    c=np.zeros((H//4,W//4),'float32')
    for a,b,v,s,g in PQ:
        x=(a+.02*np.sin(t*.7+g*9)+t*.012*(v-.5))%1;y=(b-t*(.01+.03*v))%1;cv2.circle(c,(int(x*W/4),int(y*H/4)),1+int(s*2.2),.25+.75*g*(.6+.4*np.sin(t*2+a*20)),-1)
    c=cv2.resize(cv2.GaussianBlur(c,(0,0),1.3),(W,H));return o+c[...,None]*np.array(cor,'float32')*f
FN='../pmain/producao/fontes/'
def fonte(n,t): return ImageFont.truetype(FN+n,t)
def texto(o,s,x,y,tam,a=1,brilho=0,arqf='Inter-ExtraBold.otf',ang=0,cor=(255,255,255)):
    if a<=.01: return o
    f=fonte(arqf,int(tam));l=int(f.getlength(s))+160;hh=int(tam*2)+80;im=Image.new('L',(l,hh));ImageDraw.Draw(im).text((l/2,hh/2),s,font=f,anchor='mm',fill=255)
    if ang: im=im.rotate(ang,expand=True,resample=3)
    m=np.array(im,'float32')/255;m2=cv2.GaussianBlur(m,(0,0),7);l,hh=m.shape[1],m.shape[0];x0,y0=int(x-l/2),int(y-hh/2);a0,b0=max(0,x0),max(0,y0);a1,b1=min(W,x0+l),min(H,y0+hh)
    if a1<=a0 or b1<=b0: return o
    m=m[b0-y0:b1-y0,a0-x0:a1-x0,None]*a;m2=m2[b0-y0:b1-y0,a0-x0:a1-x0,None]*a;r=o[b0:b1,a0:a1]
    if brilho: r=r+cv2.GaussianBlur(m[...,0],(0,0),14)[...,None]*np.array([255,190,120],'float32')*brilho
    else: r=r*(1-.75*np.clip(m2*1.4,0,1))
    o[b0:b1,a0:a1]=r*(1-m)+np.array(cor[::-1],'float32')*m;return o
def contador(o,v,t,rot='HORAS SEM DORMIR',a=1):
    o=texto(o,rot,540,330,34,a*.95,0,'Inter-Bold.otf');return texto(o,v,540,428,132,a)
tleg=lambda s:next(a for q,a,b in LEG if q==s)
def rosto(n):
    g=le(n);return g
def mesa():
    """Mesa de madeira escura e seis fotos impressas, em sépia."""
    n=np.random.default_rng(5);v=cv2.GaussianBlur(n.normal(0,1,(H//2,W//2)).astype('float32'),(0,0),sigmaX=2.2,sigmaY=90);v/=v.std();v=cv2.resize(v,(W,H));o=(np.array([26,40,60],'float32')*(1+.22*v[...,None])).clip(0,255)
    for x in (270,560,835): o[:,x:x+4]*=.35
    pw,ph=430,520;mio=np.zeros((ph,pw),'float32');mio[26:430,26:404]=1;mio=mio[...,None];L=[]
    for arq,x,y,an in(('ep/praia1.png',275,840,8),('ep/casa1.png',805,820,-7),('ep/corda1.png',290,1330,-6),('ep/costasb3.png',800,1300,9),('ep/altura2.png',540,1060,-3)):
        im=cv2.imread(arq);h,w=im.shape[:2];cy=int(h*(.50 if 'costas' in arq else .5 if 'praia' in arq or 'casa' in arq else .42));im=cv2.resize(im[max(0,cy-int(w*.534)):cy+int(w*.534)],(378,404),interpolation=cv2.INTER_AREA).astype('float32');g=im.mean(2);g=((g-g.mean())*1.15+max(95,g.mean()*1.2)).clip(0,255);g=np.stack([g*.78,g*.92,g*1.02],2)
        f=np.full((ph,pw,4),1,'float32');f[...,:3]=np.array([158,170,177]);f[26:430,26:404,:3]=g.clip(0,255);L.append((f,x,y,an))
    return o,L,mio
def cena(c):
    t0,n=CE[c];D=n/R
    if c in 'AL':
        L=le('livro');raio=np.exp(-((NX+.0)**2)/(.16+.25*(NY+1)))*np.clip(1-(NY+1)/2.2,0,1)
        def q(t):
            u=t if c=='A' else t-D;z=1.02+.045*u;o=cam(L,z,.5,.5,.05*u);o*=1+.10*np.sin(u*1.7);o+=(raio*(26+7*np.sin(u*2.3)))[...,None]*np.array([.75,.9,1.],'float32');o=po(o,u+3,.8)
            if c=='A':
                k=t-tleg('parou de aceitar.')-.15
                if k>-.02:
                    e=1+1.6*max(0,1-k/.13)**2;a=ss((k+.02)/.10);sh=9*np.exp(-k*9)*np.sin(k*70);im=Image.new('L',(W,520));d=ImageDraw.Draw(im);d.rounded_rectangle((120,150,960,370),26,outline=255,width=16);d.text((540,258),'NÃO ACEITO',font=fonte('Inter-ExtraBold.otf',118),anchor='mm',fill=255);m=np.array(im.rotate(9,resample=3),'float32')/255;m*=.72+.28*(TEX[:520]>.38)
                    M=np.float32([[e,0,W/2*(1-e)+sh],[0,e,650+sh-260*(e-1)]]);m=cv2.warpAffine(m,M,(W,H))[...,None]*a;o=o*(1-m)+np.array([40,38,205],'float32')*m
            return o
        global TEX;TEX=ruido(W,H,12,5);return q,n
    if c=='B':
        I=[le('altura'),le('fogo'),le('carrod')*.9];b=[0,tleg('fogo')-t0-.03,tleg('ou velocidade.')-t0-.03,99]
        def q(t):
            k=sum(t>=x for x in b[1:]);u=t-b[k];im=I[k]
            if k==0: o=cam(im,1.05+.16*u,.5,.5,.35*u,rot=.05*np.sin(u*1.1),dx=5*np.sin(u*2.1))
            if k==1: o=cam(im,1.05+.25*u,.5,.55,.2*u,mx=(9*np.sin(YY/60+t*13),14*np.sin(XX/80-t*11)));o*=1+.18*np.sin(t*23)
            if k==2: o=cam(im,1.03+.15*u,.5,.56,0,dx=20-40*u+4*np.sin(t*60),dy=4*np.sin(t*47))
            if u<.12 and k: o=o+(1-u/.12)*30
            e=b[k+1] if k<2 else D
            if k==0:e=b[1]
            kx=u-(.12 if k==1 else .28)
            if k==0: kx=t-(tleg('com altura,')-t0)-.25
            if kx>0:
                m=np.zeros((H,W),'uint8');p=min(1,kx/.09);p2=np.clip((kx-.07)/.09,0,1);cv2.line(m,(340,560),(int(340+400*p),int(560+400*p)),255,46,cv2.LINE_AA)
                if p2>0: cv2.line(m,(740,560),(int(740-400*p2),int(560+400*p2)),255,46,cv2.LINE_AA)
                m=(m/255.)[...,None].astype('float32');o=o*(1-m*.95)+255*m*.95
            return o
        return q,n
    if c=='C':
        I=le('olho');I=cv2.copyMakeBorder(I,0,520,0,0,cv2.BORDER_REFLECT_101)
        def q(t): u=t;hh=I.shape[0];o=cam(I,1.09+.11*ss(t/D)+.03*t,.5,((hh-520)*.5+185)/hh,0,rot=.02*t,dx=2*np.sin(t*31),dy=2*np.sin(t*27));o*=1.05-.12*(np.sin(t*9)>.8);return o
        return q,n
    if c=='D':
        F=le('costasb')
        def q(t):
            s=t/D;o=cam(F,1.02+.16*s,.5,.5,.12*s);return contador(po(o*1.12,t,.5),str(int(24*ss((t-D*.30)/(D*.62)))),t,a=ss((t-.3)/.3))
        return q,n
    if c=='E':
        F=le('jovemb');G=mesa();tm=tleg('e a memória')-t0-.05
        def q(t):
            s=t/D;h=str(max(24,int(24+48*ss(t/1.1))))
            if t<tm:
                w=ss(t/.9);mx=(w*13*np.sin(YY/230+t*2.4),w*10*np.sin(XX/190+t*2.0));o=cam(F,1.05+.10*s,.5,.5,0,rot=.035*np.sin(t*1.7)*w,mx=mx);d=w*(20+16*np.sin(t*2.3));o=.70*o+.30*cam(F,1.07+.10*s,.5,.5,0,rot=-.03*np.sin(t*1.4)*w,dx=d,dy=4,mx=mx);return contador(o,h,t)
            u=t-tm;v=u/(D-tm);o=G[0].copy()
            for j,(f,x,y,an) in enumerate(G[1]):
                k=ss((u-.40-.20*j)/.50);g=f.copy();a=g[...,3:];g=g[...,:3];mio=G[2];g=g*(1-mio*k)+np.array([128,140,148],'float32')*mio*k
                z=(1.04+.12*v)*(1+.05*(1-ss((u+.1*j)/.3)));M=cv2.getRotationMatrix2D((f.shape[1]/2,f.shape[0]/2),an+3*v,z);M[0,2]+=W/2+(x-W/2)*(1.04+.12*v)-f.shape[1]/2;M[1,2]+=H/2+(y-H/2)*(1.04+.12*v)-f.shape[0]/2
                g=cv2.warpAffine(g,M,(W,H),flags=cv2.INTER_LINEAR);a=cv2.warpAffine(a,M,(W,H));sb=cv2.resize(cv2.GaussianBlur(cv2.resize(a,(W//4,H//4)),(0,0),7),(W,H));sb=np.roll(sb,(18,14),(0,1))[...,None];o=o*(1-.65*sb);o=o*(1-a[...,None])+g*a[...,None]
            return contador(o,h,t)
        return q,n
    if c=='F':
        A=le('quarto');B=le('floresta');rd=ruido(W,H,5,5);tv=tleg('e viu uma floresta.')-t0
        def q(t):
            s=t/D;a=cam(A,1.02+.13*s,.5,.5,.16*s);b=cam(B,1.0+.16*s,.5,.5,.25*s)*np.array([1.5,1.55,1.35],'float32');k=ss((t-tv+.3)/.8);m=np.clip((k*1.5-(rd*.55+.45*np.clip(np.hypot(NX,NY),0,1)))*6,0,1)[...,None];bo=(4*m*(1-m))*np.array([190,220,160],'float32')*.35;o=a*(1-m)+b*m+bo;return contador(po(o,t,.4+.5*k),str(int(72+48*ss(t/.8))),t)
        return q,n
    if c=='G':
        F=le('jovemc');Q=le('lousa');t7=tleg('tirar 7 de 100,')-t0;tp=tleg('Ele parou no 65.')-t0;te=tleg('Tinha esquecido')-t0;N=[100,93,86,79,72,65];pas=(tp+.75-t7)/5.0;pc=tleg('pediram')-t0-.05
        giz=(.72+.5*ruido(W,H,60,3)).clip(0,1);dis=ruido(W,H,14,4)
        def esc(m,s,x,y,tam,a):
            im=Image.new('L',(W,H));ImageDraw.Draw(im).text((x,y),s,font=fonte('Inter-Bold.otf',int(tam)),anchor='mm',fill=int(255*a));return np.maximum(m,np.array(im,'float32')/255)
        def q(t):
            s=t/D
            if t<pc: u=t;return contador(cam(F,1.10+.06*u,.5,.45,0,rot=.03*np.sin(t*1.2),mx=(9*np.sin(YY/230+t*2.2),7*np.sin(XX/190+t*1.8)))*.92,str(int(120+144*ss(t/1.0))),t)
            u=t-pc;o=cam(Q,1.05+.018*u,.5,.5,0)*(1.0-.25*ss((t-te)/.8));m=np.zeros((H,W),'float32');k=(t-t7)/pas
            m=esc(m,'100 − 7',540,345,128,ss((t-pc-.25)/.35)*.9)
            if k>=0:
                i=int(min(5,k));f=k-i if i<5 else (t-(t7+5*pas))
                for j in range(1,i+1): m=esc(m,str(N[j]),540,345+j*136,128*(1+.25*max(0,1-f/.14)**2 if j==i else 1),1 if j==i else .55)
            sai=ss((t-te)/1.5);m=m*giz*(1-np.clip((sai*1.5-dis)*5,0,1)*.97)
            if t-te>1.0: m=esc(m,'?',540,690,430,ss((t-te-1.0)/.3))
            m=cv2.GaussianBlur(m,(0,0),.9)[...,None];return o*(1-m)+np.array([225,235,238],'float32')*m
        return q,n
    if c=='H':
        F=le('quarto')
        def q(t):
            k=min(10.999,11*ss(t/(D*.72))+.0);d=int(k)+1;f=k-int(k);luz=(.5-.5*np.cos(np.pi*k*4/11))*.62 if k<10.99 else 0;o=cam(F,1.0+.16*t/D,.5,.5,.2*t/D);dia=o*np.array([.95,1.15,1.35])*1.45+np.array([45,60,75]);jan=np.exp(-((NX+.85)**2/.35+(NY+.25)**2/.30))[...,None];dia=dia+jan*55;o=o*(1-luz)+dia*luz
            o=texto(o,'DIA',540,560,64,.95,0,'Inter-Bold.otf');return texto(o,str(d),540,760,330,1,.5)
        return q,n
    if c=='I':
        F=le('cerebro');rd=ruido(W//2,H//2,7,3);rd=cv2.resize(rd,(W,H));ta=tleg('a apagar sozinho,')-t0
        def q(t):
            s=t/D;o=cam(F,1.02+.16*s,.5,.5,0,rot=.06*np.sin(t*.8));k=ss((t-ta+.15)/2.3)*(1-ss((t-ta-1.9)/.35)*.8)
            pul=(1+.16*np.sin(t*9)*np.exp(-((t*1.3)%1)*2)+.55*np.exp(-((NY-(((t*.9)%1)*2.6-1.3))/.16)**2)*(1-k))[...,None];m=np.clip((k*1.22-rd)*4,0,1);m=m*m*(3-2*m);return po(o*pul*(1-.80*m[...,None]),t,.5,(230,180,120))
        return q,n
    if c=='J':
        F=le('estrada')
        def q(t):
            s=t/D;f=ss((t-.2)/max(.6,D*.45));vt=max(.95,D*.50);v=ss((t-vt)/.12);b=f*(1-v);des=((1-v)*f+v*(1-ss((t-vt)/.5)))*45;z=1.0+.14*s
            o=cam(F,z,.5,.60,.12*s,rot=.05*b+.03*v*np.exp(-(t-vt)*5)*np.sin(t*40),dx=des+4*np.sin(t*3),dy=3*np.sin(t*17))
            if b>.03: o=cv2.GaussianBlur(o,(0,0),.4+15*b)
            rr=np.sqrt(NX**2*.8+NY**2);m=np.clip((1.75*(1-b)+.34*b-rr)*(2.2+2*b)+.0,0,1);m=m*m*(3-2*m);return o*m[...,None]
        return q,n
    if c=='K':
        F=le('noiteb');J=le('janela');G=le('copo');tb=tleg('como se você')-t0-.05;t17=tleg('Com 17 horas acordado,')-t0
        def q(t):
            s=t/D
            if t<t17-.05: u=t;return po(cam(J,1.03+.035*u,.5,.5,0)*1.08,t,.4)
            if t<tb:
                p=t>=t17-.05;w=.12+.5*p*ss((t-t17)/1.5);mx=(w*20*np.sin(YY/260+t*2.0),w*12*np.sin(XX/200+t*1.7));o=cam(F,1.02+.05*s,.5,.5,0,rot=.05*w*np.sin(t*1.8),mx=mx)
            else:
                w=.4+.6*ss((t-tb)/.6);mx=(w*24*np.sin(YY/260+t*2.2),w*12*np.sin(XX/200+t*1.9));g=lambda dx,r_:cam(G,1.06+.10*(t-tb),.5,.5,0,rot=r_,dx=dx,mx=mx);d=w*(46+34*np.sin(t*2.6));o=.6*g(-d*.4,.05*w*np.sin(t*2))+.4*g(d,.05*w*np.sin(t*2+.6))
            if t>t17-.1: o=contador(o,str(int(17*ss((t-t17+.1)/.9))),t,a=ss((t-t17+.1)/.2))
            return o
        return q,n
def legenda():
    F1=fonte('Inter-ExtraBold.otf',57);F2=fonte('Inter-Bold.otf',30)
    def tela(q):
        s=Image.new('RGBA',(W,H));L=[(x,y,f) for x,y,f in((q,1160,F1),('Cenas ilustrativas criadas por IA',1226,F2)) if x];d=ImageDraw.Draw(s)
        for x,y,f in L: assert d.textlength(x,f)<930,x;d.text((540,y+4),x,font=f,anchor='mm',fill=(0,0,0,235),stroke_width=7 if f is F1 else 4,stroke_fill=(0,0,0,235))
        im=s.filter(ImageFilter.GaussianBlur(6));d=ImageDraw.Draw(im)
        for x,y,f in L: d.text((540,y),x,font=f,anchor='mm',fill='white',stroke_width=3 if f is F1 else 2,stroke_fill=(15,15,20,255))
        a=np.array(im)[1075:1290].astype('float32');return a[...,2::-1],a[...,3:]/255
    v=tela('');return v,[(a,b,tela(q)) for q,a,b in LEG]
if __name__=='__main__' and sys.argv[1]!='junta':
    vz,telas=legenda();gr=[rng.normal(0,3.2,(H//2,W//2)).astype('float32') for _ in range(6)];gr=[cv2.resize(g,(W,H))[...,None] for g in gr];qs=os.environ.get('Q')
    for c in sys.argv[1:]:
        f,n=cena(c);t0=CE[c][0];fr=range(n) if not qs else [min(n-1,int(float(x)*n)) for x in qs.split(',')]
        if not qs: p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r','24','-i','-','-c:v','libx264','-crf','17','-preset','fast','-threads','1','-pix_fmt','yuv420p',f'ep/c-{c}.mp4'],stdin=subprocess.PIPE)
        for k in fr:
            t=k/R;o=f(t)*VIN+gr[k%6]
            if k<3 and c not in 'AL' and not qs: o=o*(1+.35*(3-k)/3)
            g=t0+t+.5/R;tl=next((x for a,b,x in telas if a<=g<b),vz);o[1075:1290]=o[1075:1290]*(1-tl[1])+tl[0]*tl[1];o=np.clip(o,0,255).astype('uint8')
            if qs: cv2.imwrite(f'ep/x-{c}-{k:03d}.jpg',cv2.resize(o,(405,720),interpolation=cv2.INTER_AREA))
            else: p.stdin.write(o.tobytes())
        if not qs: p.stdin.close();p.wait()
        print(c,'ok',flush=True)
