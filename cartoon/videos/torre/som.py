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
def acordeao(m,d):  # palhetas levemente desafinadas
    t=T(d); f=hz(m); o=sum(np.sin(2*np.pi*k*f*x*t+k)/k**1.25 for x in (1,1.006,.9945) for k in range(1,7)); return o*.33*np.minimum(1,t/.03)*np.minimum(1,(d-t)/.05)
B=60/168; COMP=3*B  # valsa
AC=[(45,[57,60,64]),(45,[57,60,64]),(50,[57,62,65]),(50,[57,62,65]),(40,[56,59,64]),(40,[56,62,64]),(45,[57,60,64]),(45,[57,60,64])]
MEL=[(76,2),(75,1),(76,2),(72,1),(74,2),(77,1),(81,3),(80,2),(77,1),(76,1),(74,1),(71,1),(72,2),(71,1),(69,3)]
t=0.; c=0
while t<D-1.0:
    b,a=AC[c%8]; por(mus,t,baixo(b,.5),.42)
    for q in (1,2):
        for n in a: por(mus,t+q*B,acordeao(n,.16),.085)
        por(mus,t+q*B,choc(),.06)
    t+=COMP; c+=1
t=0.
while t<D-1.5:
    for m,q in MEL:
        if t<D-1.2 and not 21.45<=t<24.4: por(mus,t,acordeao(m,q*B*.95),.17)
        elif t<D-1.2: por(mus,t,pluck(m+12,.6),.22)
        t+=q*B
for n in (57,64,69,72): por(mus,D-.75,acordeao(n,.6),.13)
def pop(f=520): t=T(.11); return np.sin(2*np.pi*(f*t+f*3*t*t))*np.exp(-26*t)
def toc(): t=T(.16); return (np.sin(2*np.pi*930*t)+.6*np.sin(2*np.pi*1710*t))*np.exp(-38*t)+.4*rng.standard_normal(len(t))*np.exp(-160*t)
def sino(m,d=1.4): t=T(d); f=hz(m); return (np.sin(2*np.pi*f*t)+.4*np.sin(2*np.pi*2.76*f*t)*np.exp(-5*t))*np.exp(-3*t)
def vum(d=.26): t=T(d); n=rng.standard_normal(len(t)); return lp(n,14)*np.sin(np.pi*t/d)**2
def gota(f=900): t=T(.12); return np.sin(2*np.pi*(f*t+2600*t*t))*np.exp(-24*t)*np.minimum(1,t/.004)
def baque(): return bumbo()+.35*np.pad(toc(),(0,max(0,len(bumbo())-len(toc()))))[:len(bumbo())]
def apito(d=.5): t=T(d); return np.sin(2*np.pi*2350*t+3.2*np.sin(2*np.pi*34*t))*np.minimum(1,t/.02)*np.minimum(1,(d-t)/.08)
def desce(d=.7): t=T(d); return np.sin(2*np.pi*(900*t-430*t*t))*np.minimum(1,t/.02)*np.minimum(1,(d-t)/.1)
CENAS=[4.2,5.85,7.5,9.55,11.6,14.6,18.65,19.8,21.45,24.5,27.15,29.0,31.22,32.85,34.95]
for t0 in CENAS: por(fx,t0-.1,vum(),.55)
por(fx,.1,pop(380),.3); por(fx,2.63,baque(),.95); por(fx,33.43,baque(),.95)
por(fx,4.75,sino(93,.9),.22)                                # brilho do monoculo
for i in range(4): por(fx,8.05+.13*i,sino(88+i*2,.5),.13)   # moedas
por(fx,10.6,baque(),1.0)                                    # carimbo
for i in range(4): por(fx,11.65+.3*i,pop(330+40*i),.28)
for i in range(4): por(fx,16.1+.13*i,toc(),.3)
for i in range(5): por(fx,16.8+.16*i,pop(500+60*i),.25)
por(fx,18.77,pop(700),.35); por(fx,20.75,pop(520),.35)
for i in range(8): por(fx,21.6+.3*i,gota(600+110*(i%3)),.16)
por(fx,23.33,baque(),.7); por(fx,23.62,desce(.45)[::-1],.12)
for i in range(3): por(fx,25.2+.09*i,sino(86+3*i,.6),.12)
por(fx,26.05,pop(560),.4); por(fx,28.0,baque(),.8); por(fx,28.1,desce(),.13)
for i in range(6): por(fx,29.1+.455*i/2*2/2,pop(240),.14)
por(fx,31.3,apito(.35)*.5,.10)
por(fx,35.05,apito(.3),.10); por(fx,35.42,apito(.5),.10)
for i in range(20):
    if 35+.185*i<37.9: por(fx,35+.185*i,bumbo()[:4000],.28)
por(fx,37.3,desce(.75),.09); por(fx,39.0,pop(300)[::-1],.3)
env=np.convolve(abs(voz),np.ones(4800)/4800,'same'); duck=1-.55*np.clip(env/.06,0,1)
m=voz+.19*mus*duck+.38*fx*(1-.82*np.clip(env/.06,0,1)); m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR)); m*=.89/abs(m).max()
print('pico',abs(m).max().round(3),'| rms voz',np.sqrt((voz[abs(voz)>.02]**2).mean()).round(3),'musica',(.26*np.sqrt((mus**2).mean())).round(3),'efeitos',(.42*np.sqrt((fx**2).mean())).round(3))
o=wave.open(sys.argv[2],'w'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((m*32767).astype(np.int16).tobytes()); o.close()
