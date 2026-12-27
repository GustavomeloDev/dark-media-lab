"""Voz + relógio, coração, graves, viradas e uma cama de tensão, tudo sintetizado."""
import json,wave,numpy as np
from scipy.signal import butter,sosfilt,fftconvolve
R=48000;T=json.load(open('ep/tempo.json'));N=int(T['fim']/24*R);v=np.load('ep/voz.npy')[:N];v=np.pad(v,(0,N-len(v)));t=np.arange(N)/R;rng=np.random.default_rng(3)
CE={c:a/24 for c,a,n in T['cenas']};LE={}
for q,a,b in T['leg']: LE.setdefault(q,a)
f=lambda x,lo,hi:sosfilt(butter(2,[lo/(R/2),hi/(R/2)],'band',output='sos'),x)
def por(o,s,q,g=1):
    i=int(q*R)
    if i<0: s=s[-i:];i=0
    s=s[:max(0,N-i)];o[i:i+len(s)]+=s*g
u=lambda d:np.arange(int(d*R))/R
fx=np.zeros(N);mu=np.zeros(N)
parou=LE['Ele parou no 65.']+.75;volta=CE['H']
# cama: acorde menor que respira
for k,(h,g) in enumerate(((36.7,.5),(73.4,.5),(110,.32),(146.8,.2),(174.6,.16),(220,.08))):
    mu+=g*np.sin(2*np.pi*h*t+2.2*np.sin(2*np.pi*(.07+.01*k)*t+k))*(.7+.3*np.sin(2*np.pi*(.09+.013*k)*t+k*1.7))
mu+=.25*f(rng.normal(0,1,N),180,900)*(.5+.5*np.sin(2*np.pi*.11*t))
# baixo pulsante
for q in np.arange(CE['C'],T['fim']/24-.3,1.0):
    if parou-.1<q<volta: continue
    x=u(.42);por(mu,np.sin(2*np.pi*(46*x+9*(1-np.exp(-x*30))/30*6))*np.exp(-x*9),q,.95);por(mu,np.sin(2*np.pi*44*x)*np.exp(-x*11),q+.24,.55)
# relógio
def tique(a): x=u(.05);return (f(rng.normal(0,1,len(x)),a,a*2.2)*np.exp(-x*130)+.4*np.sin(2*np.pi*a*x)*np.exp(-x*160))
q=0.
while q<T['fim']/24:
    p=.5 if CE['H']<=q<CE['I'] else 1.0
    if CE['H']<=q<CE['I']: p=.125
    if not(parou<q<volta): por(fx,tique(2300 if int(q*2)%2 else 1700),q,.5 if p==1 else .3)
    q+=p
def sopro(d,q,g): x=u(d);por(fx,f(rng.normal(0,1,len(x)),300,5000)*np.sin(np.pi*(x/d)**1.6)**2,q-d*.7,g)
def baque(q,g=1): x=u(.9);por(fx,np.sin(2*np.pi*(38*x+3.2*(1-np.exp(-x*18))))*np.exp(-x*5)+.35*f(rng.normal(0,1,len(x)),60,700)*np.exp(-x*22),q,g)
for c in 'BCDEFGHIJKL': sopro(.42,CE[c],.30)
baque(LE['parou de aceitar.']+.2,1.0);baque(CE['C'],.8);baque(LE['Foram 11 dias acordado.'],.8);baque(LE['fogo'],.4);baque(LE['ou velocidade.'],.4);baque(CE['J']+.35,.5)
# subida até o 65
d=max(1.,parou-LE['tirar 7 de 100,']);x=u(d);por(fx,(np.sin(2*np.pi*(180*x+110*x**2/d))*.10+.16*f(rng.normal(0,1,len(x)),900,6000))*(x/d)**2,parou-d,.8)
s0=LE['tirar 7 de 100,'];ps=(parou-s0)/5
for k in range(6): x=u(.25);por(fx,np.sin(2*np.pi*(880-70*k)*x)*np.exp(-x*22),s0+ps*k,.28)
# zumbido no ouvido quando ele esquece
d=volta-parou;x=u(d);por(fx,np.sin(2*np.pi*3150*x)*np.minimum(1,x*3)*np.minimum(1,(d-x)*4),parou+.1,.035)
mu*=1-.88*((t>parou)&(t<volta-.1));mu=sosfilt(butter(1,6000/(R/2),output='sos'),mu)
env=np.sqrt(fftconvolve(v**2,np.ones(4800)/4800,'same').clip(0));dk=1-.45*np.clip(env/.06,0,1)
ini=np.minimum(1,t/.15)
m=v*1.0+mu*.040*dk*ini+fx*.075*(.55+.45*dk)
m=np.tanh(m*1.6)/1.6;m/=max(1,np.abs(m).max()/.97)
w=wave.open('ep/mix.wav','wb');w.setparams((1,2,R,0,'NONE',''));w.writeframes((m*32767).astype('<i2').tobytes());w.close()
r=lambda y:20*np.log10(np.sqrt((y**2).mean())+1e-9);print('voz',round(r(v),1),'fundo',round(r(m-np.tanh(v*1.6)/1.6),1))
