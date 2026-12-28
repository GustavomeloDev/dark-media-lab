# Trilha e efeitos feitos por codigo (sem amostras de terceiros). Uso: som.py narracao.wav saida.wav
import sys, wave, numpy as np
SR=48000; D=39.6; N=int(SR*D); rng=np.random.default_rng(7)
w=wave.open(sys.argv[1]); v=np.frombuffer(w.readframes(w.getnframes()),np.int16)/32768; r=w.getframerate()
voz=np.zeros(N); x=np.interp(np.arange(int(len(v)*SR/r))*r/SR,np.arange(len(v)),v); voz[:min(N,len(x))]=x[:N]; voz*=.8/abs(voz).max()
mus=np.zeros(N); fx=np.zeros(N)
def por(b,t,s,g=1.):
    i=int(t*SR)
    if i<N: m=min(len(s),N-i); b[i:i+m]+=g*s[:m]
T=lambda d: np.arange(int(d*SR))/SR
hz=lambda m: 440*2**((m-69)/12)
def pluck(m,d=.7):  # marimba/ukulele
    t=T(d); f=hz(m); return (np.sin(2*np.pi*f*t)+.45*np.sin(4*np.pi*f*t)*np.exp(-9*t)+.2*np.sin(2*np.pi*3.93*f*t)*np.exp(-28*t))*np.exp(-6*t)*np.minimum(1,t/.003)
def baixo(m,d=.4): t=T(d); f=hz(m); return np.tanh(1.6*np.sin(2*np.pi*f*t))*np.exp(-5*t)*np.minimum(1,t/.006)
def lp(s,k):  # passa-baixa por media movel
    return np.convolve(s,np.ones(k)/k,'same')
def bumbo(): t=T(.22); return np.sin(2*np.pi*(50*t+9*(1-np.exp(-28*t))))*np.exp(-16*t)
def choc(): t=T(.05); n=rng.standard_normal(len(t)); return (n-lp(n,6))*np.exp(-70*t)
B=60/108; AC=[(48,[60,64,67,72]),(45,[57,60,64,69]),(41,[57,60,65,69]),(43,[59,62,67,71])]; PAD=[0,2,1,3,2,1,3,2]
c=0; t=0.
while t<D-1.2:
    b,a=AC[c%4]; calma=26.7<=t<32 # museu: so marimba
    for i in range(8):
        tt=t+i*B/2+(.03 if i%2 else 0)
        por(mus,tt,pluck(a[PAD[i]]+(12 if c%8>3 and i in(3,6) else 0)),.30)
        if not calma:
            por(mus,tt,choc(),.10 if i%2 else .05)
            if i in(0,3,4): por(mus,tt,baixo(b-(0 if i<4 else 5)),.30)
            if i in(0,4): por(mus,tt,bumbo(),.45)
    t+=4*B; c+=1
por(mus,D-1.15,pluck(72,1.1),.4); por(mus,D-1.15,pluck(60,1.1),.4); por(mus,D-1.0,pluck(76,1),.35)
def raspa(a,b,ritmo,g):
    t=T(b-a); n=rng.standard_normal(len(t)); n=lp(n,10)-lp(n,60); e=np.clip(np.sin(2*np.pi*ritmo*2*t),0,1)**.6*.8+.2; por(fx,a,n*e*np.minimum(1,np.minimum(t,(b-a)-t)/.05),g)
raspa(0,3.37,.62,.55); raspa(3.37,7.2,1.35,.38); raspa(7.2,8.84,1.3,.34); raspa(8.84,11.1,.9,.26); raspa(11.1,14.3,2.6,.5); raspa(14.3,16.35,1.5,.5); raspa(16.35,20.2,2.1,.28); raspa(20.2,20.98,1.9,.2); raspa(20.98,21.5,2.4,.14)
def pop(f=520): t=T(.11); return np.sin(2*np.pi*(f*t+f*3*t*t))*np.exp(-26*t)
def toc(): t=T(.16); return (np.sin(2*np.pi*930*t)+.6*np.sin(2*np.pi*1710*t))*np.exp(-38*t)+.4*rng.standard_normal(len(t))*np.exp(-160*t)
def sino(m,d=1.4): t=T(d); f=hz(m); return (np.sin(2*np.pi*f*t)+.4*np.sin(2*np.pi*2.76*f*t)*np.exp(-5*t))*np.exp(-3*t)
def vum(d=.32): t=T(d); n=rng.standard_normal(len(t)); return lp(n,14)*np.sin(np.pi*t/d)**2
def gota(f=900): t=T(.12); return np.sin(2*np.pi*(f*t+2600*t*t))*np.exp(-24*t)*np.minimum(1,t/.004)
for t0 in (3.37,7.2,8.84,11.1,14.3,16.35,23.35,26.7,33.75,36.28): por(fx,t0-.12,vum(.26),.55)
for i in range(4): por(fx,7.22+.05*i,pop(420+70*i),.2)
tt=16.45; k=0
while tt<20.1: por(fx,tt,toc()[:1500]*(1 if k%2 else .7),.16); tt+=.25; k+=1
por(fx,22.03,toc(),.75)
for j in range(1,4): por(fx,22.03+j*.561,toc(),.32/j)
for i in range(7): por(fx,23.5+.19*i,gota(700+90*(i%4)),.16)
por(fx,24.36,sino(76),.28); por(fx,24.5,sino(81),.22)
for i in range(3): por(fx,26.9+.16*i,pop(480+120*i),.26)
por(fx,32.31,bumbo(),.8); por(fx,32.31,pop(300),.3)
for i in range(6): por(fx,32.9+.13*i,gota(800-60*i),.2)
for i,m in enumerate((72,76,79,84,88,91)): por(fx,33.85+.10*i,sino(m,1.1),.10)
for i,a in enumerate((.15,.55,1.0,1.45)): por(fx,36.28+a,pop(450+90*i),.32)
env=np.convolve(abs(voz),np.ones(4800)/4800,'same'); duck=1-.55*np.clip(env/.06,0,1)
m=voz+.19*mus*duck+.38*fx*(1-.82*np.clip(env/.06,0,1)); m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR)); m*=.89/abs(m).max()
print('pico',abs(m).max().round(3),'| rms voz',np.sqrt((voz[abs(voz)>.02]**2).mean()).round(3),'musica',(.26*np.sqrt((mus**2).mean())).round(3),'efeitos',(.42*np.sqrt((fx**2).mean())).round(3))
o=wave.open(sys.argv[2],'w'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((m*32767).astype(np.int16).tobytes()); o.close()
