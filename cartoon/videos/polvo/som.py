# Trilha e efeitos feitos por codigo (sem amostras de terceiros). Uso: som.py narracao.wav saida.wav
import sys, wave, numpy as np
SR=48000; D=35.4; N=int(SR*D); rng=np.random.default_rng(7)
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
B=60/112  # suspense submarino, com balanco
SW=.62    # segunda colcheia atrasada
AC=[(45,[57,60,64,67]),(45,[57,60,64,67]),(50,[57,60,65,69]),(45,[57,60,64,67]),(41,[57,60,65,69]),(40,[56,59,62,68])]
BX=[0,7,10,12]
MEL=[[(0,76),(.62,79),(1,81),(2,79),(2.62,76)],[(0,74),(.62,76),(2,72),(3.62,69)],[(0,77),(1,81),(1.62,84),(3,81)],[(0,79),(.62,76),(1,74),(2,76)],[(0,77),(1,76),(2,72),(2.62,74)],[(0,71),(1,74),(2,80),(3,83)]]
PARA=[(9.99,10.72),(30.55,30.9)]; livre=lambda t: not any(a<=t<b for a,b in PARA)
t=0.; c=0
while t<D-1.6:
    b,a=AC[c%6]
    for q in range(4):
        x=t+q*B
        if x>D-1.2 or not livre(x): continue
        por(mus,x,baixo(b+BX[q],.42),.55)
        if q%2: por(mus,x,estalo(),.28)
        for h in (0,SW): por(mus,x+h*B,shaker(),.10)
        if x>2.4:
            for n in a: por(mus,x+SW*B,pluck(n,.22),.085)
    if t>2.4:
        for h,n in MEL[c%6]:
            if t+h*B<D-1.2 and livre(t+h*B): por(mus,t+h*B,pluck(n,.6),.24)
    t+=4*B; c+=1
por(mus,.05,teremim([69,76,75,77,72,76],2.4),.20)
por(mus,31.75,teremim([76,72,75,69],1.9),.13)
for n in (45,57,60,64,69,76): por(mus,D-.95,pluck(n,.9),.3)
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
CENAS=[2.5,4.24,4.95,7.99,10.72,12.74,14.88,18.33,20.2,22.71,24.5,27.3,29.72,30.6,31.65]
for t0 in CENAS: por(fx,t0-.1,vum(),.5)
d=T(2.4); por(fx,.05,np.sin(2*np.pi*(95*d+3*np.sin(2*np.pi*5*d)))*(.6+.4*np.sin(2*np.pi*10*d))*np.minimum(1,(2.4-d)/.3),.16)
for t0 in (1.36,1.52): por(fx,t0,pop(520),.4)
for i in range(3): por(fx,2.93+.22*i,pop(400+110*i),.45); por(fx,2.95+.22*i,batida(),.45)
por(fx,4.33,pop(560),.4)
for i in range(9): por(fx,5.1+.13*i,gota(420+90*(i%4)),.2)
por(fx,6.45,sino(84,.8),.22); por(fx,7.2,toc(),.7)
for i in range(4): por(fx,8.0+.667*i,agua(.45),.5)
for i in range(3): por(fx,8.6+.526*i,bip(980,.09),.17)
por(fx,9.99,bip(880,.72),.12)                                   # pausa do coracao
for i in range(12): por(fx,10.78+.16*i,toc()[:3500]*(.8 if i%2 else 1),.22)
for i,t0 in enumerate((13.94,14.14,14.34)): por(fx,t0,pop(450+130*i),.45)
for i in range(14): por(fx,15.0+.11*i,zap(),.10)
por(fx,16.43,baque(),.7); por(fx,17.28,pop(480),.45)
for i in range(3): por(fx,18.88+.3*i,slurp(.26),.30)
por(fx,20.7,slurp(.75),.38); por(fx,21.05,baque(),.5); por(fx,21.8,baque(),.8)
for i in range(3): por(fx,22.72+.75*i,mola(),.26)
por(fx,23.43,pop(600),.4)
for i in range(9): por(fx,24.98+.11*i,bip(500+90*i+60*(i%2),.07),.10)
por(fx,25.75,pop(240),1.0); por(fx,26.0,pop(330),.8)            # plop
for i in range(7): por(fx,27.5+.16*i,pluck(57+(i*3)%7,.2),.32)
por(fx,28.8,baque(),.9)
for i in range(4): por(fx,28.85+.2*i,bip(760 if i%2 else 980,.18),.10)
por(fx,29.72,desce(.8),.13); por(fx,29.72,agua(.9),.8)
por(fx,30.58,agua(.7),1.0); por(fx,30.9,sino(88),.2)
por(fx,32.15,pop(420),.4); por(fx,32.65,pop(620),.4); por(fx,33.65,baque(),.7); por(fx,34.0,sino(93,.9),.22)
env=np.convolve(abs(voz),np.ones(4800)/4800,'same'); duck=1-.55*np.clip(env/.06,0,1)
m=voz+.19*mus*duck+.38*fx*(1-.82*np.clip(env/.06,0,1)); m[-int(.25*SR):]*=np.linspace(1,0,int(.25*SR)); m*=.89/abs(m).max()
print('pico',abs(m).max().round(3),'| rms voz',np.sqrt((voz[abs(voz)>.02]**2).mean()).round(3),'musica',(.26*np.sqrt((mus**2).mean())).round(3),'efeitos',(.42*np.sqrt((fx**2).mean())).round(3))
o=wave.open(sys.argv[2],'w'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((m*32767).astype(np.int16).tobytes()); o.close()
