# Trilha e efeitos feitos por codigo (sem amostras de terceiros). Uso: som.py narracao.wav saida.wav
import sys, wave, numpy as np
SR=48000; D=34.8; N=int(SR*D); rng=np.random.default_rng(7)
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
B=60/112  # ragtime de 1900
def piano(m_,d=.55): t=T(d); f=hz(m_); return sum(np.sin(2*np.pi*k*f*(1+.0004*k*k)*t)/k**1.3*np.exp(-(3+1.6*k)*t) for k in range(1,7))*np.minimum(1,t/.002)+.12*np.sin(2*np.pi*f*1.006*t)*np.exp(-5*t)
def escova(): t=T(.1); n=rng.standard_normal(len(t)); return (n-lp(n,5))*np.exp(-34*t)*np.minimum(1,t/.006)
def tuba(m_,d=.32): t=T(d); f=hz(m_); return np.tanh(1.4*(np.sin(2*np.pi*f*t)+.5*np.sin(4*np.pi*f*t)))*np.minimum(1,t/.02)*np.minimum(1,(d-t)/.08)
# acordes por compasso (baixo, quinta, triade) e melodia sincopada em colcheias
C=(36,43,(60,64,67)); F_=(41,36,(60,65,69)); G=(43,38,(59,62,67)); A7=(45,40,(61,64,67)); D7=(38,45,(60,62,66)); Am=(45,40,(60,64,69)); Dm=(38,45,(62,65,69)); E7=(40,47,(59,62,68))
ALEGRE=[(C,[76,0,79,76,0,79,84,0]),(A7,[81,0,79,76,0,73,76,0]),(D7,[78,0,81,78,0,81,86,84]),(G,[83,0,79,0,74,76,77,0]),(C,[76,0,79,76,0,79,84,0]),(F_,[81,0,84,81,0,77,81,0]),(G,[79,0,77,74,0,71,74,0]),(C,[72,0,76,79,84,0,0,0])]
TRISTE=[(Am,[72,0,69,0,76,0,72,0]),(Dm,[77,0,74,0,69,0,74,0]),(E7,[76,0,74,0,71,0,68,0]),(Am,[69,0,72,0,76,0,0,0])]
def toca(ini,fim,seq,vel=1.,mel=1.,bat=1.):
    n=0
    while ini+n*B/2<fim-.04:
        t=ini+n*B/2; (b1,b2,tri),me=seq[(n//8)%len(seq)]; q=n%8
        if q in(0,4): por(mus,t,tuba(b1 if q==0 else b2),.42*vel)
        if q in(2,6):
            for x_ in tri: por(mus,t,piano(x_,.3),.13*vel)
            por(mus,t,escova(),.17*bat)
        if q%2 and bat>.8: por(mus,t,escova(),.06)
        if me[q]: por(mus,t,piano(me[q]),.21*mel); por(mus,t,piano(me[q]-12),.10*mel)
        n+=1
def tensao(ini,fim):
    n=0
    while ini+n*.125<fim: por(mus,ini+n*.125,piano(50+(n//4)%3+(12 if n%2 else 0),.2),.16+.012*n); n+=1
tensao(0,2.1); toca(2.26,12.4,ALEGRE); toca(12.52,16.4,TRISTE,.8,.9,.4)
for q,a in ((16.52,48),(17.05,47),(17.58,46),(18.0,45)): por(mus,q,tuba(a-7,.45),.5); por(mus,q,piano(a+12),.2)
tensao(18.3,19.6); toca(19.8,D-1.3,ALEGRE[4:]+ALEGRE[:4],1,1,1)
for q,ms in ((D-1.25,(43,67,71,77)),(D-.85,(36,60,64,72,84))):
    for a in ms: por(mus,q,piano(a,.85),.26)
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
def rolar(d): t=T(d); n=rng.standard_normal(len(t)); return (lp(n,10)-lp(n,50))*2.2*(.55+.45*np.sin(2*np.pi*7*t))*np.minimum(1,t/.08)*np.minimum(1,(d-t)/.12)
def povao(d): t=T(d); return sum(np.tanh(2*np.sin(2*np.pi*np.cumsum(f*(1+.05*np.sin(2*np.pi*(3+.7*i)*t+i)))/SR))*(.6+.4*np.sin(2*np.pi*(4+i*.9)*t+i)) for i,f in enumerate((170,205,248,300,365,420)))/6*np.minimum(1,t/.1)*np.minimum(1,(d-t)/.2)
def navio(d=.8): t=T(d); return np.tanh(2*(np.sin(2*np.pi*110*t)+.7*np.sin(2*np.pi*138.6*t)))*np.minimum(1,t/.05)*np.minimum(1,(d-t)/.15)
def carimbo(): return np.tanh(1.8*baque())
def freio(): t=T(.4); f=np.interp(t,[0,.4],[1900,700]); return np.sin(2*np.pi*np.cumsum(f)/SR+3*np.sin(2*np.pi*70*t))*np.exp(-5*t)
CENAS=[2.26,4.12,7.36,9.16,12.52,16.52,19.8,22.08,26.16,29.68]
for t0 in CENAS: por(fx,t0-.1,vum(),.5)
por(fx,0,rolar(2.1),.35); por(fx,.55,carimbo(),.3); por(fx,.6,freio(),.10)
por(fx,2.4,sino(88,1.2),.2); por(fx,2.55,sino(95,1.),.14); por(fx,3.12,pop(520),.4)
por(fx,4.7,navio(),.10); por(fx,5.47,pop(460),.4); por(fx,6.2,navio(.5),.08)
por(fx,7.9,tim(),.15); por(fx,8.22,pop(560),.4)
por(fx,9.7,vum(.4),.5); por(fx,9.95,pop(420),.35); por(fx,10.98,tim(),.6); por(fx,11.0,baque(),.35); por(fx,11.48,tim(),.6); por(fx,11.5,baque(),.35); por(fx,11.6,pop(620),.4)
por(fx,12.55,agua(1.3),.7)
for i in range(16): por(fx,12.6+.07*i,gota(700+500*rng.random()),.12)
por(fx,13.45,vum(1.0),1.0); por(fx,14.1,agua(1.7),.8)
for i in range(8): por(fx,14.7+.2*i,sino(72+2*i,.5),.07)
por(fx,16.62,pop(380),.4); por(fx,17.4,baque(),.5); por(fx,18.2,carimbo(),.8); por(fx,18.27,sino(81,.7),.14)
por(fx,19.8,povao(.5),.10); por(fx,21.9,povao(.5),.10)
for i in range(3): por(fx,19.95+.14*i,pop(400+80*i),.35)
por(fx,21.05,pop(300),.2)
por(fx,22.1,agua(.7),.6); por(fx,22.72,baque(),.7); por(fx,22.75,sino(69,1.3),.24); por(fx,23.05,pop(520),.35)
for i in range(22): por(fx,23.0+.14*i,toc(),.07+.05*rng.random())
por(fx,24.4,pop(420),.4)
por(fx,26.7,navio(.6),.07); por(fx,27.8,carimbo(),.8)
for i in range(2): por(fx,29.78+.12*i,pop(440+90*i),.45)
por(fx,31.5,pop(520),.5); por(fx,31.92,pop(700),.5); por(fx,32.72,baque(),.7); por(fx,32.8,sino(93,.9),.2)
env=np.convolve(abs(voz),np.ones(4800)/4800,'same'); duck=1-.84*np.clip(env/.06,0,1)
m=voz+.19*mus*duck+.38*fx*(1-.82*np.clip(env/.06,0,1)); m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR)); m*=.89/abs(m).max()
print('pico',abs(m).max().round(3),'| rms voz',np.sqrt((voz[abs(voz)>.02]**2).mean()).round(3),'musica',(.26*np.sqrt((mus**2).mean())).round(3),'efeitos',(.42*np.sqrt((fx**2).mean())).round(3))
o=wave.open(sys.argv[2],'w'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((m*32767).astype(np.int16).tobytes()); o.close()
