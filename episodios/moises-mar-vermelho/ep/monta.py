"""Junta as cenas, a poeira, a voz, o som, a música e as legendas."""
import json,subprocess,glob,sys,wave,os,numpy as np,cv2
from PIL import Image,ImageDraw,ImageFont,ImageFilter
T=json.load(open('ep/tempo.json'));W,H,FPS=1080,1920,24;FIM=T['fim'];alvo=sys.argv[1] if len(sys.argv)>1 else 'tudo'
def seg(c,ini,n):
    sai=f'ep/s-{c}.mp4'
    if os.path.exists(f'ep/p-{c}.mp4'): return f'ep/p-{c}.mp4'
    fs=sorted(glob.glob(f'ep/r-{c}-*.png'))
    lista=lambda a,b,p:[f'ep/r-{c}-{q:04d}.png' for q in range(a,b,p)]
    def enc(l,taxa,interp,saida,nn):
        open(saida+'.txt','w').write(''.join(f"file '{os.path.abspath(x)}'\n" for x in l))
        f=('tpad=stop_mode=clone:stop=3,minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,' if interp else '')+'scale=1080:1920:flags=lanczos,unsharp=5:5:0.6'
        subprocess.run(['ffmpeg','-v','error','-y','-r',str(taxa),'-f','concat','-safe','0','-i',saida+'.txt','-vf',f,'-frames:v',str(nn),'-r','24','-c:v','libx264','-crf','14','-preset','veryfast','-pix_fmt','yuv420p',saida],check=True)
    if c=='F':
        enc(lista(0,72,1),24,False,'ep/s-Fa.mp4',72);enc(lista(72,n+2,2),12,True,'ep/s-Fb.mp4',n-72)
        subprocess.run('printf "file s-Fa.mp4\nfile s-Fb.mp4\n" > ep/F.txt; ffmpeg -v error -y -f concat -i ep/F.txt -c copy ep/s-F.mp4',shell=True,check=True)
    else: enc(lista(0,n+2,2),12,True,sai,n)
    return sai
if alvo.startswith('seg'):
    for c,i,n in T['cenas']:
        if c in alvo[4:].split(','): seg(c,i,n);print(c,'ok',flush=True)
    sys.exit()
# som
R=48000;N=int(FIM/24*R);v=np.load('ep/voz.npy')[:N];v=np.pad(v,(0,N-len(v)));tt=np.arange(N)/R;rng=np.random.default_rng(3)
ini={c:i/24 for c,i,n in T['cenas']};dur={c:n/24 for c,i,n in T['cenas']}
def ruido(lo,hi):
    f=np.fft.rfft(rng.normal(size=N));k=np.fft.rfftfreq(N,1/R);f*=np.exp(-(k/hi)**2)*(1-np.exp(-(k/lo)**2))/np.sqrt(np.maximum(k,20));x=np.fft.irfft(f,N);return x/x.std()
def ss(x): x=np.clip(x,0,1);return x*x*(3-2*x)
def jan(a,b,e=.25,s=.3): return ss((tt-a)/e)*ss((b-tt)/s)
J=lambda c,e=.25,s=.35: jan(ini[c]-.1,ini[c]+dur[c]+.1,e,s)
vento=ruido(150,800)*(1+.45*np.sin(2*np.pi*.27*tt)+.2*np.sin(2*np.pi*.71*tt));mar_=ruido(300,4000)*(.6+.4*np.sin(2*np.pi*.17*tt)**2);grave=ruido(25,110);agudo=ruido(1500,9000)
abre=ini['F']+.5;amb=vento*(.022+.035*J('E',1.2,.6)+.02*J('B1')+.012*J('C2'))+mar_*(.02*(J('A2')+J('C1')+J('D'))+.03*J('E')+.055*jan(abre,ini['H'],1.2,1.5)+.02*jan(ini['H'],FIM/24,.8,.8))+grave*(.12*jan(abre-.3,abre+4.2,.7,3)+.03*J('E',3,.5))+agudo*.012*jan(abre,ini['G']+3,1,2)
casco=np.zeros(N)
for c in ('A1','B2'):
    t=ini[c]
    while t<ini[c]+dur[c]-.05:
        for d in (0,.075,.17):
            i=int((t+d+rng.normal(0,.008))*R);L=int(.09*R);
            if 0<=i<N-L: q=np.arange(L)/R;casco[i:i+L]+=np.sin(2*np.pi*(95*q-300*q*q))*np.exp(-q*42)*rng.uniform(.6,1)
        t+=.29
amb+=casco*.10+grave*.05*(J('A1',.05,.15)+J('B2',.3,.2))
# música: cordas graves simples em ré menor, abrindo para ré maior na travessia
def nota(f,a,b,g,e=1.2,s=1.4):
    x=0
    for d in (-.12,0,.13):
        for k,ak in enumerate((1,.5,.33,.2,.12,.07),1): x=x+ak*np.sin(2*np.pi*f*(1+d/100)*k*tt+k*d*9+.15*np.sin(2*np.pi*5*tt))
    return x*g*jan(a,b,e,s)/6
f=lambda m:440*2**((m-69)/12);fimt=FIM/24;mus=np.zeros(N)
AC=[(0,ini['B1'],(38,45,50,53)),(ini['B1'],ini['C1'],(34,46,50,53)),(ini['C1'],ini['D'],(38,45,50,57)),(ini['D'],ini['E'],(36,43,52,55)),(ini['E'],ini['F'],(33,45,49,52)),(ini['F'],ini['F']+3.6,(38,50,57,65)),(ini['F']+3.6,ini['G'],(34,46,53,62)),(ini['G'],ini['H'],(36,48,55,64)),(ini['H'],ini['I'],(38,50,57,66)),(ini['I'],fimt,(38,45,50,53))]
for a,b,ns in AC:
    for m in ns: mus+=nota(f(m),a-.3 if a else -.1,b+.5,.030)
mus*=.75+.55*jan(ini['E']+2,ini['H']+1,3,2.5)
env=np.convolve(np.abs(v),np.ones(R//6)/(R//6),'same');abaixa=1-.42*np.clip(env/.05,0,1)
m=(v*1.0+(amb+mus)*abaixa*.8)*ss((fimt-tt)/.12);m/=max(1,np.abs(m).max()/.95)
w=wave.open('ep/mix.wav','wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(R);w.writeframes((m*32000).astype('<i2').tobytes());w.close()
if alvo=='som': sys.exit()
# legendas
P='../pmain/producao/fontes/';F1=ImageFont.truetype(P+'Inter-ExtraBold.otf',62);F2=ImageFont.truetype(P+'Inter-Bold.otf',30)
def tela(q):
    im=Image.new('RGBA',(W,H));s=Image.new('RGBA',im.size);L=[(x,y,f) for x,y,f in ((q,1375,F1),('Baseado em Êxodo 14',225,F2),('Cenas ilustrativas criadas por IA',1470,F2)) if x]
    d=ImageDraw.Draw(s)
    for x,y,f in L: assert d.textlength(x,f)<930,x;d.text((540,y+4),x,font=f,anchor='mm',fill=(0,0,0,235),stroke_width=7 if f is F1 else 4,stroke_fill=(0,0,0,235))
    im.alpha_composite(s.filter(ImageFilter.GaussianBlur(6)));d=ImageDraw.Draw(im)
    for x,y,f in L: d.text((540,y),x,font=f,anchor='mm',fill='white',stroke_width=3 if f is F1 else 2,stroke_fill=(15,15,20,255))
    a=np.array(im).astype('float32');return a[...,2::-1],a[...,3:]/255
vazia=tela('');telas=[(a,b,tela(q)) for q,a,b in T['leg']]
exec(open('ep/placas.py',encoding='utf-8').read().split('def grad')[0].split('def enq')[0]);exec('def poeira'+open('ep/placas.py',encoding='utf-8').read().split('def poeira')[1].split('def grad')[0])
rng=np.random.default_rng(4);_f=fbm(1700,900);_k=np.linspace(0,1,300)[None];_f[:,:300]=_f[:,:300]*_k+_f[:,1400:]*(1-_k);po=np.concatenate([_f[:,:1400]]*2,1)
out=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r','24','-i','-','-i','ep/mix.wav','-af','loudnorm=I=-14.5:TP=-1.5','-ar','48000','-c:v','libx264','-crf','20','-preset','fast','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart','ep/ep01_moises_mar_vermelho.mp4'],stdin=subprocess.PIPE)
PO={'E':(.5,.85,(70,95,120)),'B1':(.42,.5,(70,110,160)),'A2':(.22,.3,(110,100,90)),'C1':(.25,.4,(110,100,90)),'D':(.15,.3,(110,100,90))};G=0
for c,i0,n in T['cenas']:
    cap=cv2.VideoCapture(seg(c,i0,n));ult=None
    for q in range(n):
        ok,im=cap.read();im=im if ok else ult;ult=im;g=i0+q;t=g/24;o=im
        if c in PO: f_,v_,cor=PO[c];o=poeira(o,t,v_,cor,f_,1000);o=poeira(o,t+4,v_*1.7,cor,f_*.7,1350)
        if (c=='A1' and q>=n-4) or (c=='A2' and q<4):   # virada rápida da câmera
            k=(q-(n-5)) if c=='A1' else 4-q;L=90*k+1;o=cv2.blur(o.astype('float32'),(L,1))
        t0=t+.5/24;tl=next((x for a,b,x in telas if a<=t0<b),vazia);o=o.astype('float32') if o.dtype!=np.float32 else o
        o=o*(1-tl[1])+tl[0]*tl[1];out.stdin.write(np.clip(o,0,255).astype('uint8').tobytes())
    print(c,flush=True)
out.stdin.close();out.wait()
