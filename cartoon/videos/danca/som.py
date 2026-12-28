# Trilha e efeitos feitos por codigo (sem amostras de terceiros). Uso: som.py narracao.wav saida.wav
import sys, wave, numpy as np
SR=48000; D=37.6; N=int(SR*D); rng=np.random.default_rng(7)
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
B=60/132  # danca medieval; o mesmo compasso move os bonecos
def flauta(m_,d): t=T(d); f=hz(m_)*(1+.006*np.sin(2*np.pi*5.5*t)); p=2*np.pi*np.cumsum(f)/SR; return (np.sin(p)+.28*np.sin(2*p)+.1*np.sin(3*p)+.07*rng.standard_normal(len(t)))*np.minimum(1,t/.018)*np.minimum(1,(d-t)/.04)
def alaude(m_,d=.6): t=T(d); f=hz(m_); return sum(np.sin(2*np.pi*k*f*t)/k*np.exp(-(3.5+2.2*k)*t) for k in range(1,7))*np.minimum(1,t/.003)
def tambor(f=95): t=T(.3); return np.sin(2*np.pi*(f*t+6*(1-np.exp(-22*t))))*np.exp(-11*t)
def orgao(ms,d): t=T(d); return sum(np.sin(2*np.pi*hz(m_)*h*t)/h**1.6 for m_ in ms for h in (1,2,4))/len(ms)*np.minimum(1,t/.35)*np.minimum(1,(d-t)/.5)
def grilo(): t=T(.16); return np.sin(2*np.pi*4300*t)*(.5+.5*np.sign(np.sin(2*np.pi*38*t)))*np.sin(np.pi*t/.16)
A=[74,77,76,74,72,74,76,72, 74,77,79,77,76,72,74,0]; A2=[81,79,77,79,77,76,74,76, 77,76,74,72,74,76,74,0]
PARA=23.17  # a musica para no carimbo do decreto
def danca(ini,fim,cheia):
    n=0
    while ini+n*B/2<fim-.04:
        t=ini+n*B/2; a=(A if (n//16)%2==0 else A2)[n%16]; c_=cheia(t)
        if a: por(mus,t,flauta(a+12,B*.46),.13+.05*c_); por(mus,t,alaude(a),.12+.14*c_)
        if n%2==0: por(mus,t,tambor(78 if n%4==0 else 105),.75 if n%4==0 else .5); por(mus,t,alaude([50,50,48,50][(n//4)%4]),.42)
        if n%4==3 or (c_>.6 and n%2): por(mus,t,tambor(150),.24)
        if c_>.4: por(mus,t,shaker(),.10 if n%2 else .18)
        if c_>.8 and n%4==0: por(mus,t,estalo(),.22)
        n+=1
danca(0,PARA,lambda t: .1 if t<5.1 else min(.7,.3+(t-5.1)*.09) if t<10.6 else .3 if t<16.5 else 1.)
for g in range(6): por(mus,23.62+.13*g,grilo(),.05)
n=0  # carroca: so um tamborzinho teimoso
while 24.15+n*B<26.6: por(mus,24.15+n*B,tambor(88 if n%2==0 else 120),.42); por(mus,24.15+n*B,alaude([62,65,64,60,62][n%5]),.22); n+=1
por(mus,26.72,orgao([50,57,62,65],1.75),.42)
for i,(q,a) in enumerate(((26.8,86),(27.22,84),(27.72,81),(28.34,74))): por(mus,q,alaude(a-12,.9),.26-.03*i)
por(mus,28.45,orgao([45,52,57,60],2.85),.30)
for i,a in enumerate((69,72,71,68,69,64)): por(mus,28.55+.45*i,alaude(a,.9),.26)
danca(31.36,D-.95,lambda t: .15 if t<35.1 else 1.)
for q in (38,50,62,69,74,86): por(mus,D-.9,alaude(q,.9),.3)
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
def cai(): b=bumbo(); return b+.5*lp(rng.standard_normal(len(b)),20)*np.exp(-14*T(len(b)/SR+1e-9)[:len(b)])
def bolha(): t=T(.14); return np.sin(2*np.pi*(300*t+1500*t*t))*np.exp(-18*t)*np.minimum(1,t/.01)
def carimbo(): b=baque(); return np.tanh(1.8*b)
def rufo(d): o=np.zeros(int(d*SR)+9000); [o.__setitem__(slice(i_,i_+len(b)),o[i_:i_+len(b)]+b*(.3+.7*i_/(d*SR))) for q in np.arange(0,d,.055) for i_,b in [(int(q*SR),.5*choc())]]; return o
CENAS=[5.1,10.62,14.58,18.05,21.95,24.15,26.72,28.3,31.18]
for t0 in CENAS: por(fx,t0-.1,vum(),.5)
por(fx,.6,pop(420),.35); por(fx,.8,pop(560),.35)
for q in (3.7,4.2,4.7): por(fx,q,vum(.35),.35)
por(fx,5.3,pop(460),.45)
for i,q in enumerate((6.6,6.8,7.1,7.25,7.4)): por(fx,q,pop(420+60*i),.4)
for i in range(9): por(fx,8.5+.1*i,pop(430+45*i),.36)
por(fx,9.46,baque(),.8)
for i in range(8): por(fx,11.9+.13*i,bolha(),.28)
por(fx,12.02,mola(),.18); por(fx,13.5,baque(),.3); por(fx,13.62,sino(88,.8),.2)
for i,q in enumerate((14.95,15.2,15.5,15.7,15.95,16.1)): por(fx,q,toc(),.5)
por(fx,15.35,baque(),.7); por(fx,16.4,rufo(.45),.5)
for i in range(3): por(fx,16.6+.16*i,pop(480+80*i),.45)
for q in (18.9,19.4,19.9): por(fx,q,vum(.4),.3)
for i,q in enumerate((20.72,20.82,20.95,21.0,21.12,21.18,21.26)): por(fx,q,cai(),.6+.05*i)
por(fx,21.05,desce(.6),.09)
por(fx,22.2,pop(360),.2); por(fx,23.12,carimbo(),.7)
for i in range(7): por(fx,24.3+.333*i,toc(),.3); por(fx,24.42+.333*i,toc(),.22)
por(fx,24.2,corre(2.4),.3)
por(fx,26.75,sino(62,2.4),.3); por(fx,27.8,vum(.6),.4)
por(fx,28.35,pop(330),.5)
for i in range(8): por(fx,28.66+.08*i,pop(500+40*i),.2)
for i in range(3): por(fx,31.25+.1*i,pop(420+60*i),.4)
for i,q in enumerate((32.54,33.44,34.28)): por(fx,q,vum(.25),.5); por(fx,q+.13,pop(520+90*i),.5)
por(fx,34.55,cai(),.7); por(fx,35.18,baque(),.8); por(fx,35.26,sino(93,.9),.2)
env=np.convolve(abs(voz),np.ones(4800)/4800,'same'); duck=1-.72*np.clip(env/.06,0,1)
m=voz+.19*mus*duck+.38*fx*(1-.82*np.clip(env/.06,0,1)); m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR)); m*=.89/abs(m).max()
print('pico',abs(m).max().round(3),'| rms voz',np.sqrt((voz[abs(voz)>.02]**2).mean()).round(3),'musica',(.26*np.sqrt((mus**2).mean())).round(3),'efeitos',(.42*np.sqrt((fx**2).mean())).round(3))
o=wave.open(sys.argv[2],'w'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((m*32767).astype(np.int16).tobytes()); o.close()
