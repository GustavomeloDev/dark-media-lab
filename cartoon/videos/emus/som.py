# Trilha e efeitos feitos por codigo (sem amostras de terceiros). Uso: som.py narracao.wav saida.wav
import sys, wave, numpy as np
SR=48000; D=42.0; N=int(SR*D); rng=np.random.default_rng(7)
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
def caixa(d=.09): t=T(d); n=rng.standard_normal(len(t)); return (n-lp(n,5))*np.exp(-42*t)+.35*np.sin(2*np.pi*190*t)*np.exp(-45*t)
def tuba(m,d=.26): t=T(d); f=hz(m); return np.tanh(1.8*(np.sin(2*np.pi*f*t)+.45*np.sin(4*np.pi*f*t)+.2*np.sin(6*np.pi*f*t)))*np.minimum(1,t/.02)*np.minimum(1,(d-t)/.07)
def pifano(m,d): t=T(d); f=hz(m)*(1+.006*np.sin(2*np.pi*6*t)); p=2*np.pi*np.cumsum(f)/SR; return (np.sin(p)+.18*np.sin(2*p)+.05*rng.standard_normal(len(t)))*np.minimum(1,t/.02)*np.minimum(1,(d-t)/.04)
def trombone(m,m2,d): t=T(d); f=hz(m)*(hz(m2)/hz(m))**np.clip((t-.12)/(d-.12),0,1); p=2*np.pi*np.cumsum(f*(1+.012*np.sin(2*np.pi*6*t)))/SR; return np.tanh(1.5*sum(np.sin(q*p)/q for q in range(1,7)))*np.minimum(1,t/.03)*np.minimum(1,(d-t)/.08)
B=60/126  # marchinha militar
AC=[(43,[55,59,62]),(43,[55,59,62]),(38,[54,57,62]),(43,[55,59,62]),(48,[55,60,64]),(43,[55,59,62]),(45,[57,61,64]),(38,[54,57,60])]
MEL=[(74,.5),(74,.5),(79,1),(78,.5),(79,.5),(83,1),(81,.5),(79,.5),(78,.5),(76,.5),(74,2),(76,.5),(76,.5),(84,1),(83,.5),(81,.5),(79,1),(81,.5),(83,.5),(81,.5),(76,.5),(74,2)]
PARA=[(4.9,5.85),(19.25,20.0),(27.5,28.68)]; livre=lambda t: not any(a<=t<b for a,b in PARA)
t=0.; c=0
while t<D-1.2:
    b,a=AC[(c//4)%8]; q=c%4
    if livre(t):
        por(mus,t,tuba(b if q%2==0 else b-5),.30); por(mus,t,bumbo(),.35 if q%2==0 else 0)
        for n in a: por(mus,t+B/2,pluck(n,.25),.12)
        for h,g in ((0,.10),(.5,.17),(.75,.10)): por(mus,t+h*B,caixa(),g)
    t+=B; c+=1
t=0.
while t<D-1.5:
    for m_,q in MEL:
        if t<D-1.2 and livre(t): por(mus,t,pifano(m_,q*B*.92),.13)
        t+=q*B
for n in (55,59,62,67,79): por(mus,D-.85,pluck(n,.8),.3)
por(mus,D-.85,bumbo(),.5)
def pop(f=520): t=T(.11); return np.sin(2*np.pi*(f*t+f*3*t*t))*np.exp(-26*t)
def toc(): t=T(.16); return (np.sin(2*np.pi*930*t)+.6*np.sin(2*np.pi*1710*t))*np.exp(-38*t)+.4*rng.standard_normal(len(t))*np.exp(-160*t)
def sino(m,d=1.4): t=T(d); f=hz(m); return (np.sin(2*np.pi*f*t)+.4*np.sin(2*np.pi*2.76*f*t)*np.exp(-5*t))*np.exp(-3*t)
def vum(d=.26): t=T(d); n=rng.standard_normal(len(t)); return lp(n,14)*np.sin(np.pi*t/d)**2
def gota(f=900): t=T(.12); return np.sin(2*np.pi*(f*t+2600*t*t))*np.exp(-24*t)*np.minimum(1,t/.004)
def baque(): return bumbo()+.35*np.pad(toc(),(0,max(0,len(bumbo())-len(toc()))))[:len(bumbo())]
def apito(d=.5): t=T(d); return np.sin(2*np.pi*2350*t+3.2*np.sin(2*np.pi*34*t))*np.minimum(1,t/.02)*np.minimum(1,(d-t)/.08)
def desce(d=.7): t=T(d); return np.sin(2*np.pi*(900*t-430*t*t))*np.minimum(1,t/.02)*np.minimum(1,(d-t)/.1)
def mola(d=.5): t=T(d); return np.sin(2*np.pi*(260*t+45*np.sin(2*np.pi*11*t)/11+120*t*t))*np.exp(-5*t)
def ronco(d): t=T(d); return lp(np.sign(np.sin(2*np.pi*31*t+1.4*np.sin(2*np.pi*3.3*t))),70)*np.minimum(1,t/.1)*np.minimum(1,(d-t)/.15)
def grasna(): t=T(.13); return np.tanh(3*np.sin(2*np.pi*(330*t-600*t*t)))*np.minimum(1,t/.01)*np.minimum(1,(.13-t)/.04)
def tim(): t=T(.3); return (np.sin(2*np.pi*2900*t)+.6*np.sin(2*np.pi*4630*t))*np.exp(-20*t)
CENAS=[3.76,4.9,5.85,8.05,11.35,13.2,17.2,20.0,21.42,23.76,26.8,28.68,32.5,35.24,37.92]
for t0 in CENAS: por(fx,t0-.1,vum(),.55)
por(fx,.1,pop(380),.3); por(fx,2.5,baque(),.9)
for i in range(6): por(fx,3.82+.1*i,pop(420+60*i),.3)
por(fx,4.92,trombone(55,54,.3),.13); por(fx,5.24,trombone(54,47,.6),.15)      # perdeu!
for t0 in (6.32,6.82,7.22): por(fx,t0,pop(560),.4)
for i in range(26): por(fx,8.1+.125*i,bumbo()[:5000],.30+.1*(i%2))            # bando
for i in range(10): por(fx,8.3+.1*i,toc(),.18)
por(fx,12.22,baque(),.6)
for t0 in (13.28,14.85,15.9): por(fx,t0,baque(),.65)
for i in range(6): por(fx,16.0+.06*i,tim(),.10)
por(fx,16.28,baque(),.8)
por(fx,19.3,toc(),1.1); por(fx,19.42,toc(),.7); por(fx,19.5,desce(.5),.10)    # travou
for i in range(9): por(fx,20.1+.14*i,grasna(),.13)
por(fx,21.42,ronco(5.4),.30)
por(fx,24.02,mola(),.30); por(fx,25.38,mola(),.30)
for i in range(6): por(fx,23.9+.45*i,baque(),.30)
por(fx,27.55,desce(.6),.14); por(fx,28.12,baque(),.5)                         # queixo cai
for i in range(9): por(fx,28.95+.22*i,tim(),.13)
por(fx,30.99,baque(),1.0); por(fx,31.02,ronco(1.5),.35)
for t0 in (31.62,32.24): por(fx,t0,bumbo(),.8)
for i in range(10): por(fx,33.05+.075*i,pop(450+35*i),.22)
por(fx,34.15,pop(600),.35); por(fx,34.38,grasna(),.16)
por(fx,35.24,ronco(1.7)*np.linspace(1,.2,int(1.7*SR)),.32)
for i in range(3): por(fx,36.42+.14*i,pop(420+80*i),.28)
por(fx,37.0,grasna(),.15); por(fx,37.18,grasna(),.15)
por(fx,38.75,sino(91),.22); por(fx,38.75,baque(),.6); por(fx,39.42,desce(.5),.10); por(fx,39.95,pop(700),.3)
for i in range(5): por(fx,40.5+.16*i,grasna(),.12)
env=np.convolve(abs(voz),np.ones(4800)/4800,'same'); duck=1-.55*np.clip(env/.06,0,1)
m=voz+.19*mus*duck+.38*fx*(1-.82*np.clip(env/.06,0,1)); m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR)); m*=.89/abs(m).max()
print('pico',abs(m).max().round(3),'| rms voz',np.sqrt((voz[abs(voz)>.02]**2).mean()).round(3),'musica',(.26*np.sqrt((mus**2).mean())).round(3),'efeitos',(.42*np.sqrt((fx**2).mean())).round(3))
o=wave.open(sys.argv[2],'w'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((m*32767).astype(np.int16).tobytes()); o.close()
