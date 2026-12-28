"""Short: tirar tudo da tomada economiza quanto?  Estilo gráfico, 1080x1920."""
from motor import *
T = tempos(); I = [f['ini'] for f in T]
CORTES=[0,I[2],I[3],I[4],I[5],I[6],I[7],I[8],1e9]
FONTES={0:"Fonte: Revista do Idec, julho de 2008",1:"Idec, 2008 (0,29 kWh por mês) · conta com R$ 1 por kWh",2:"Sony: 0,3 a 0,4 W em repouso · conta com R$ 1 por kWh",3:"Conta com R$ 1 por kWh. Veja o preço na sua fatura",4:"Fonte: Revista do Idec, julho de 2008",5:"Medição do Idec, 2008 · os modelos atuais variam",6:"Idec, 2008 (5,52 kWh por mês) · conta com R$ 1 por kWh",7:""}
def valor(d,v,y,px=300,sub="por ano",cas=0):
    s=("R$ %.2f"%v).replace(".",",") if cas else f"R$ {v:.0f}"; texto(d,(W/2,y),s,px); texto(d,(W/2,y+px*.62),sub,72,M,700)
def quadro(t):
    n=max(i for i,c in enumerate(CORTES[:-1]) if t>=c); q=t-CORTES[n]; claro=n in(3,7); fundo=P if claro else G
    im=Image.new("RGB",(W,H),fundo); d=ImageDraw.Draw(im); e=pulo(.12+.88*prog(q,0,.35)) if n else 1
    pisca=C if int(t*2.5)%2==0 else (110,50,38)
    if n==0:
        cola(im,forma("tv",luz=pisca),540,560,1.25); k=suave(prog(q,1.1,.9)); 
        if k>0: texto(d,(540,535),f"{15*k:.0f}%",250,P)
        cola(im,carimbo("DE 2008",92),650,720,pulo(prog(t,I[1]+.55,.3)))
        texto(d,(540,1010),"da conta de luz?",84,M,700)
    elif n==1:
        cola(im,forma("tv",luz=pisca),540,430,e); valor(d,3.5*suave(prog(q,1.6,1.2)),850,250,cas=1)
    elif n==2:
        cola(im,forma("console",luz=pisca),540,430,e); valor(d,3*suave(prog(q,.9,.8)),850)
    elif n==3:
        cola(im,forma("tv",G,P,pisca),330,390,.62*e); cola(im,forma("console",G,P,pisca),770,390,.62*e); texto(d,(560,390),"+",120,G)
        texto(d,(540,790),f"R$ {7*suave(prog(q,.3,.9)):.0f}",380,G); texto(d,(540,1010),"no ano inteiro",84,K,700); cola(im,carimbo("ECONOMIA DE PALITO",72),540,1150,pulo(prog(t,T[4]['leg'][-1][0],.3)))
    elif n==4:
        cola(im,forma("deco",luz=pisca),540,640,1.3*e); cola(im,carimbo("O VILÃO",92,C,-5),540,300,pulo(prog(q,.7,.3)))
    elif n==5:
        texto(d,(540,260),"Decodificador antigo",80,M,700)
        for x,v,nome,c,a in((330,11.5,"ligado",P,.1),(750,9.2,"“desligado”",C,.7)):
            h=int(600*v/11.5*suave(prog(q,a,.8))); d.rounded_rectangle((x-130,1050-h,x+130,1050),18,fill=c)
            if h>60: texto(d,(x,1050-h-60),(f"{v*h/(600*v/11.5):.1f} W").replace(".",","),88)
            texto(d,(x,1110),nome,64,M,700)
    elif n==6:
        cola(im,forma("deco",luz=pisca),540,380,.95*e); valor(d,66*suave(prog(q,.2,1.1)),830,340,"por ano, só esperando"); cola(im,carimbo("ESSE VALE",92),540,1190,pulo(prog(t,T[7]["leg"][2][0],.3)))
    else:
        texto(d,(540,480),"Qual aparelho",120,G); texto(d,(540,620),"nunca desliga",120,G); texto(d,(540,760),"na sua casa?",120,G); cola(im,carimbo("COMENTA AQUI",80),540,960,pulo(prog(q,.5,.3)))
        texto(d,(540,1180),"Economizou Quanto?",70,G)
    legenda(d,T,t,G if claro else None)
    fonte(d,FONTES[n],K if claro else M)
    return im
EVENTOS = [(I[1] + .6, 'carimbo'), (I[2] + 1.9, 'moeda'), (I[3] + 1.5, 'moeda'), (I[4] + .85, 'moeda'), (T[4]['leg'][-1][0], 'carimbo'), (I[5] + .7, 'carimbo'), (I[6] + 1.1, 'pop'), (I[7] + .7, 'moeda'), (T[7]['leg'][2][0], 'carimbo'), (I[8] + .5, 'pop')]
