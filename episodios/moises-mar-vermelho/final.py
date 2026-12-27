import wave,json,subprocess,numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
R=48000;DUR=86/11;N=int(DUR*R)
def ler(f):
    d=subprocess.run(['ffmpeg','-v','error','-i',f,'-af','silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True,check=True).stdout
    return np.frombuffer(d,'float32')
v=[ler(f'v{i}_1.wav') for i in range(3)];print([round(len(x)/R,2) for x in v])
livre=DUR-.55-sum(map(len,v))/R-.35;gap=min(.45,max(.12,livre/2));t=.45;voz=np.zeros(N+R*3);ini=[]
for x in v: ini.append((t,len(x)/R));i=int(t*R);voz[i:i+len(x)]+=x;t+=len(x)/R+gap
print('fim da voz',round(t-gap,2),'de',round(DUR,2));voz=voz[:N]
rng=np.random.default_rng(3)
def ruido(lo,hi):
    f=np.fft.rfft(rng.normal(size=N));k=np.fft.rfftfreq(N,1/R);f*=np.exp(-(k/hi)**2)*(1-np.exp(-(k/lo)**2))/np.sqrt(np.maximum(k,20));x=np.fft.irfft(f,N);return x/x.std()
tt=np.arange(N)/R;s=lambda a,b:np.clip((tt-a)/(b-a),0,1)**2*(3-2*np.clip((tt-a)/(b-a),0,1))
amb=ruido(120,700)*.045*(1+.4*np.sin(2*np.pi*.3*tt))+ruido(25,110)*.11*s(.4,1.6)*(1-.55*s(3,6))+ruido(500,5000)*.05*s(.5,2)*(1-.4*s(3.5,6.5))
v_=voz/np.abs(voz).max()*.7;env=np.convolve(np.abs(v_),np.ones(R//8)/(R//8),'same');amb*=1-.45*np.clip(env/.08,0,1)
m=(v_+amb)*np.minimum(1,(DUR-tt)/.25);w=wave.open('mix.wav','wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(R);w.writeframes((np.clip(m,-1,1)*32000).astype('<i2').tobytes());w.close()
F=ImageFont.truetype('../pmain/producao/fontes/Inter-ExtraBold.otf',62);A=ImageFont.truetype('../pmain/producao/fontes/Inter-Bold.otf',30)
L=[("As águas se partiram.",0,0,1),("O chão secou.",1,0,1),("E o mar virou um muro,",2,0,.5),("à direita e à esquerda.",2,.5,1)]
def tela(txt,n):
    im=Image.new('RGBA',(1080,1920));s=Image.new('RGBA',im.size);d=ImageDraw.Draw(s)
    for q,x,y,f in ((txt,540,1375,F),("Baseado em Êxodo 14:21-22",540,225,A),("Cena ilustrativa criada por IA",540,1470,A)):
        if q: d.text((x,y+4),q,font=f,anchor='mm',fill=(0,0,0,230),stroke_width=7 if f is F else 4,stroke_fill=(0,0,0,230))
    im.alpha_composite(s.filter(ImageFilter.GaussianBlur(6)));d=ImageDraw.Draw(im)
    for q,x,y,f in ((txt,540,1375,F),("Baseado em Êxodo 14:21-22",540,225,A),("Cena ilustrativa criada por IA",540,1470,A)):
        if q: d.text((x,y),q,font=f,anchor='mm',fill='white',stroke_width=3 if f is F else 2,stroke_fill=(15,15,20,255))
    im.save(f'leg{n}.png')
tela('','v');fil="[0:v]tpad=stop_mode=clone:stop=3,minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,scale=1080:1920:flags=lanczos,unsharp=5:5:0.5,eq=contrast=1.05:saturation=1.08,noise=alls=2:allf=t[b0]";ent=[];tr=[]
for n,(q,i,a,b) in enumerate(L):
    tela(q,n);x,d=ini[i];tr.append((x+d*a,x+d*b+(gap*.6 if b==1 else 0)))
pr=[(0,tr[0][0],'v')]+[(a,b,n) for n,(a,b) in enumerate(tr)];
for k in range(1,len(tr)):
    if tr[k][0]-tr[k-1][1]>.01: pr.append((tr[k-1][1],tr[k][0],'v'))
pr.append((tr[-1][1],99,'v'))
for k,(a,b,n) in enumerate(pr): ent+=['-i',f'leg{n}.png'];fil+=f";[b{k}][{k+1}:v]overlay=enable='gte(t,{a:.3f})*lt(t,{b:.3f})'[b{k+1}]"
subprocess.run(['ffmpeg','-v','error','-y','-framerate','11','-pattern_type','glob','-i','s-*.png',*ent,'-i','mix.wav','-filter_complex',fil,'-map',f'[b{len(pr)}]','-map',f'{len(pr)+1}:a','-af','loudnorm=I=-15:TP=-1.5','-ar','48000','-c:v','libx264','-crf','21','-preset','medium','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart','amostra-moises-7s.mp4'],check=True)
