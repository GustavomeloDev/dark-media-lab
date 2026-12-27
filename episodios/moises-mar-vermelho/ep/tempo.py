import json,subprocess,numpy as np
R=48000
def ler(i):
    d=subprocess.run(['ffmpeg','-v','error','-i',f'ep/f{i}_{ESC.get(i,1)}.wav','-af','silenceremove=start_periods=1:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_threshold=-42dB,areverse','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True,check=True).stdout
    x=np.frombuffer(d,'float32');return x*(.09/np.sqrt((x[np.abs(x)>.01]**2).mean()))
ESC=json.load(open('ep/esc.json')) if __import__('os').path.exists('ep/esc.json') else {};ESC={int(k):v for k,v in ESC.items()}
P=[["Atrás, um exército."],["Na frente, o mar."],["E nenhuma saída."],["O povo de Israel tinha","acabado de deixar o Egito,","e os carros de guerra","de Faraó vinham atrás."],["O medo tomou conta."],["Mas Moisés disse:","“Não temais.”"],["“O Senhor pelejará por vós.”"],["Então veio uma ordem","que parecia impossível:","diga ao povo que marche."],["Moisés estendeu a mão","sobre o mar."],["E um forte vento oriental","soprou a noite toda."],["As águas se partiram."],["O chão secou."],["E o mar virou um muro,","à direita e à esquerda."],["E o povo atravessou a pé,","pelo meio do mar,","em terra seca."],["Repare:","quando eles chegaram,","não havia caminho nenhum."],["Ele se abriu","durante a noite."],["Então, se hoje","você não vê saída,","lembre daquela noite:"]]
CENA={0:'A1',1:'A2',4:'C1',5:'C2',7:'D',8:'E',10:'F',13:'G',14:'H',16:'I'}
def cortes(x,partes):
    """Fronteiras das legendas: o trecho mais quieto perto da proporção de letras."""
    n=len(x);e=np.convolve(np.abs(x),np.ones(2400)/2400,'same');tot=sum(map(len,partes));c=0;out=[0]
    for q in partes[:-1]:
        c+=len(q);k=int(n*c/tot);j=int(.38*R);a,b=max(out[-1]+R//4,k-j),min(n,k+j);out.append(a+int(np.argmin(e[a:b]+np.abs(np.arange(a,b)-k)/R*.02)))
    return [v/R for v in out]+[n/R]
t=.12;cenas=[];leg=[];pos=[];faixas=[]
for i,q in enumerate(P):
    x=ler(i);c=cortes(x,q)
    if i in CENA:
        ini=0 if i==0 else t-.16;cenas.append([CENA[i],round(ini*24)])
    if i==3: cenas+= [['B1',round((t-.16)*24)],['B2',round((t+c[2]-.05)*24)]]
    for k,s in enumerate(q): leg.append([s,round(t+c[k],3),round(t+c[k+1]+(.1 if k==len(q)-1 else 0),3)])
    pos.append(round(t,3));faixas.append(x);prox=i+1 in CENA or i+1==3
    t+=len(x)/R+(.36 if prox else .2)
fim=round((t-.36+.1 if False else t-.1)*24)
for k,c in enumerate(cenas): c.append((cenas[k+1][1] if k+1<len(cenas) else fim)-c[1])
v=np.zeros(int(fim/24*R)+R)
for p,x in zip(pos,faixas): i=int(p*R);v[i:i+len(x)]+=x
np.save('ep/voz.npy',v[:int(fim/24*R)].astype('float32'));json.dump(dict(cenas=cenas,leg=leg,fim=fim,pos=pos),open('ep/tempo.json','w'),ensure_ascii=False)
for c in cenas: print(c[0],round(c[1]/24,2),round(c[2]/24,2))
print('total',fim/24);[print(l) for l in leg]
