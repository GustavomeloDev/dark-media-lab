# Trilha e efeitos feitos por codigo (sem amostras de terceiros). Uso: som.py narracao.wav saida.wav
import sys, wave, numpy as np
SR=48000; D=31.6; N=int(SR*D); rng=np.random.default_rng(7)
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
def teremim(ms,d,vib=6): t=T(d); f=hz(np.interp(t,np.linspace(0,d,len(ms)),ms)); p=2*np.pi*np.cumsum(f*(1+.018*np.sin(2*np.pi*vib*t)))/SR; return (np.sin(p)+.25*np.sin(2*p)+.08*np.sin(3*p))*np.minimum(1,t/.08)*np.minimum(1,(d-t)/.12)
def shaker(): t=T(.07); n=rng.standard_normal(len(t)); return (n-lp(n,4))*np.exp(-55*t)*np.minimum(1,t/.012)
def estalo(): t=T(.09); return np.sin(2*np.pi*1500*t)*np.exp(-90*t)+.3*rng.standard_normal(len(t))*np.exp(-120*t)
B=60/120  # tique-taque: 2 batidas por segundo
def tique(f): t=T(.05); return np.sin(2*np.pi*f*t)*np.exp(-110*t)+.25*rng.standard_normal(len(t))*np.exp(-200*t)
def flauta(m_,d): t=T(d); f=hz(m_)*(1+.007*np.sin(2*np.pi*5.5*t)); p=2*np.pi*np.cumsum(f)/SR; return (np.sin(p)+.22*np.sin(2*p)+.06*rng.standard_normal(len(t)))*np.minimum(1,t/.03)*np.minimum(1,(d-t)/.05)
def caixinha(m_,d=1.1): t=T(d); f=hz(m_); return (np.sin(2*np.pi*f*t)+.35*np.sin(2*np.pi*3*f*t)*np.exp(-9*t))*np.exp(-4.5*t)*np.minimum(1,t/.003)
def tambor(f=95): t=T(.3); return np.sin(2*np.pi*(f*t+6*(1-np.exp(-22*t))))*np.exp(-11*t)
SEC=[(0,12.38,'egito'),(12.38,15.45,'gelo'),(15.45,20.6,'selva'),(20.6,26.42,'mar'),(26.42,31.6,'fim')]
sec=lambda t:[n for a,b,n in SEC if a<=t<b][0]
MELS={'egito':[62,63,66,67,69,67,66,63,62,66,67,69,70,69,66,67],'gelo':[74,81,78,86,85,81,78,74],'selva':[62,0,65,62,67,0,65,62,60,0,62,65,62,0,57,60],'mar':[74,77,81,0,79,77,74,0,72,76,79,0,77,76,72,0],'fim':[74,78,81,86,85,81,78,81,74,78,81,83,81,78,76,74]}
BXS={'egito':[38,38,39,38],'gelo':[38,45,43,45],'selva':[38,38,36,33],'mar':[38,45,36,43],'fim':[38,43,45,38]}
n=0; t=0.
while t<D-1.1:
    s=sec(t); a=MELS[s][n%len(MELS[s])]; por(mus,t,tique(1900 if n%2==0 else 1450),.20 if n%2==0 else .14)
    if n%2==0: por(mus,t,baixo(BXS[s][(n//4)%4],.45),.55)
    if a:
        if s=='egito': por(mus,t,flauta(a+12,B*.45),.12); por(mus,t,pluck(a,.3),.12)
        elif s=='gelo': por(mus,t,caixinha(a+12),.13)
        elif s=='selva': por(mus,t,pluck(a+12,.35),.26)
        else: por(mus,t,pluck(a,.5),.22); por(mus,t+B/4,pluck(a+7 if s=='mar' else a+4,.3),.08)
    if s=='selva': por(mus,t,tambor(95 if n%4 else 70),.42); por(mus,t+B/4,tambor(140),.16)
    if s in('egito','fim','mar') and n%4==2: por(mus,t,estalo(),.26)
    t+=B/2; n+=1
for q in (38,62,66,69,74,86): por(mus,D-.95,pluck(q,.9),.3)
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
def mola(d=.5): t=T(d); return np.sin(2*np.pi*(240*t+45*np.sin(2*np.pi*10*t)/10+120*t*t))*np.exp(-5*t)
def slurp(d): t=T(d); n=rng.standard_normal(len(t)); f=300+1500*(t/d)**2; return (.6*np.sin(2*np.pi*np.cumsum(f)/SR)*(.5+.5*np.sign(np.sin(2*np.pi*38*t)))+.5*(lp(n,5)-lp(n,30)))*np.sin(np.pi*t/d)**.6
def bip(f,d): t=T(d); return np.sin(2*np.pi*f*t)*np.minimum(1,t/.004)*np.minimum(1,(d-t)/.01)
def batida(): b=bumbo(); o=np.zeros(int(.4*SR)); o[:len(b)]+=b; i=int(.15*SR); o[i:i+len(b)]+=.7*b; return o
def zap(): t=T(.09); return np.sin(2*np.pi*(2400*t-9000*t*t))*np.exp(-30*t)
def agua(d): t=T(d); n=rng.standard_normal(len(t)); return (lp(n,8)-lp(n,60))*2*np.sin(np.pi*t/d)
def corre(d): t=T(d); n=rng.standard_normal(len(t)); return (lp(n,25)-lp(n,140))*3*(.6+.4*np.sin(2*np.pi*4*t))*np.minimum(1,t/.1)*np.minimum(1,(d-t)/.15)
def barrido(d=.95): t=T(d); f=np.interp(t,[0,.18,.6,d],[210,430,470,260])*(1+.02*np.sin(2*np.pi*19*t)); p=2*np.pi*np.cumsum(f)/SR; return np.tanh(2.2*(np.sin(p)+.5*np.sin(2*p)+.33*np.sin(3*p)))*np.minimum(1,t/.05)*np.minimum(1,(d-t)/.15)
def duvida(): t=T(.42); f=np.interp(t,[0,.2,.42],[300,250,420]); p=2*np.pi*np.cumsum(f)/SR; return np.tanh(1.8*np.sin(p))*np.minimum(1,t/.03)*np.minimum(1,(.42-t)/.06)
def camera(): o=np.zeros(int(.2*SR)); a=toc()[:3500]; o[:len(a)]+=a; i=int(.09*SR); o[i:i+len(a)]+=.7*a; return o
CENAS=[3.4,5.62,10.35,12.38,15.45,17.8,19.05,20.6,23.65,26.42]
for t0 in CENAS: por(fx,t0-.1,vum(),.5)
por(fx,.12,sino(86,.9),.2); por(fx,2.76,camera(),1.1); por(fx,2.8,sino(95,.6),.15)
por(fx,3.8,pop(480),.45); por(fx,4.55,pop(330),.45); por(fx,4.65,baque(),.6)
por(fx,6.4,pop(620),.4)
for i in range(15): por(fx,7.55+.112*i,tique(1100+50*i),.45)
por(fx,9.28,baque(),.8)
for i in range(5): por(fx,9.3+.09*i,sino(81+[0,4,7,12,16][i],.8),.13)
por(fx,10.4,corre(1.95),.9)
for i in range(3): por(fx,10.6+.6*i,baque(),.35)
por(fx,12.4,corre(3.0),.35)
for i in range(4): por(fx,12.5+.2*i,tambor(60),.7)
por(fx,13.25,barrido(),.20); por(fx,14.3,barrido(.5)[::1],.09)
for i in range(4): por(fx,15.5+.15*i,tambor(52),1.0)
por(fx,15.96,pop(500),.35); por(fx,16.45,mola(),.18); por(fx,17.2,pop(640),.45)
por(fx,17.9,pop(480),.45); por(fx,18.25,pop(330),.45); por(fx,18.42,baque(),.6)
por(fx,19.12,pop(420),.4); por(fx,19.8,duvida(),.22)
por(fx,20.55,agua(.8),.8); por(fx,21.3,pop(380),.4)
por(fx,22.55,pop(620),.5); por(fx,22.82,sino(93,.7),.18)
por(fx,23.6,agua(.8),.9); por(fx,24.76,baque(),.8)
for i in range(4): por(fx,26.48+.16*i,pop(380+90*i),.5)
por(fx,29.12,baque(),.8); por(fx,29.2,sino(93,.9),.2)
env=np.convolve(abs(voz),np.ones(4800)/4800,'same'); duck=1-.55*np.clip(env/.06,0,1)
m=voz+.19*mus*duck+.38*fx*(1-.82*np.clip(env/.06,0,1)); m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR)); m*=.89/abs(m).max()
print('pico',abs(m).max().round(3),'| rms voz',np.sqrt((voz[abs(voz)>.02]**2).mean()).round(3),'musica',(.26*np.sqrt((mus**2).mean())).round(3),'efeitos',(.42*np.sqrt((fx**2).mean())).round(3))
o=wave.open(sys.argv[2],'w'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((m*32767).astype(np.int16).tobytes()); o.close()
