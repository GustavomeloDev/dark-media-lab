import json,subprocess,numpy as np
R=48000
def ler(i):
    d=subprocess.run(['ffmpeg','-v','error','-i',f'ep/f{i}_{ESC.get(i,1)}.wav','-af','atempo=1.09,silenceremove=start_periods=1:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_threshold=-42dB,areverse','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True,check=True).stdout
    x=np.frombuffer(d,'float32').copy();k=len(x)//2400;e=np.sqrt((x[:k*2400].reshape(k,-1)**2).mean(1));u=int(np.where(e>e.max()*.07)[0].max());x=x[:min(len(x),(u+1)*2400+int(.07*R))];q=min(len(x),int(.05*R));x[-q:]*=np.linspace(1,0,q)
    return x*(.09/np.sqrt((x[np.abs(x)>.01]**2).mean()))
ESC=json.load(open('ep/esc.json')) if __import__('os').path.exists('ep/esc.json') else {};ESC={int(k):v for k,v in ESC.items()}
P=[["Existe um recorde","que o Guinness","parou de aceitar."],["E ele não tem nada a ver","com altura,","fogo","ou velocidade."],["É ficar sem dormir."],["No fim de 1963,","um estudante de 17 anos","resolveu testar o limite."],["No terceiro dia,","veio o enjoo,","e a memória","começou a falhar."],["No quinto,","ele olhou para um quarto","e viu uma floresta."],["No décimo primeiro dia,","pediram","uma conta simples:","tirar 7 de 100,","várias vezes."],["Ele parou no 65.","Tinha esquecido","o que estava fazendo."],["Foram 11 dias acordado."],["E o cérebro","não aguenta calado."],["Sem sono, ele começa","a apagar sozinho,","por alguns segundos."],["Às vezes,","com os olhos abertos."],["E você não precisa","de 11 dias","para sentir isso."],["Com 17 horas acordado,","seu cérebro já reage","como se você","tivesse bebido."],["É por isso que"]]
CENA={0:'A',1:'B',2:'C',3:'D',4:'E',5:'F',6:'G',8:'H',9:'I',11:'J',12:'K',14:'L'}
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
    for k,s in enumerate(q): leg.append([s,round(t+c[k],3),round(t+c[k+1]+(.1 if k==len(q)-1 else 0),3)])
    pos.append(round(t,3));faixas.append(x);prox=i+1 in CENA
    t+=len(x)/R+(.24 if prox else .14)
fim=round((t-.36+.1 if False else t-.1)*24)
for k,c in enumerate(cenas): c.append((cenas[k+1][1] if k+1<len(cenas) else fim)-c[1])
v=np.zeros(int(fim/24*R)+R)
for p,x in zip(pos,faixas): i=int(p*R);v[i:i+len(x)]+=x
np.save('ep/voz.npy',v[:int(fim/24*R)].astype('float32'));json.dump(dict(cenas=cenas,leg=leg,fim=fim,pos=pos),open('ep/tempo.json','w'),ensure_ascii=False)
for c in cenas: print(c[0],round(c[1]/24,2),round(c[2]/24,2))
print('total',fim/24);[print(l) for l in leg]
