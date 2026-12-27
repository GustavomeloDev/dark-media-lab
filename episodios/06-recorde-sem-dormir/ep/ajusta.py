import json,re
T=json.load(open('ep/tempo.json'));W=json.load(open('ep/pal.json'));L=T['leg'];i=0;n=lambda s:re.sub(r'[^0-9a-zà-ú]','',s.lower())
for k,(q,a,b) in enumerate(L):
    ps=[n(x) for x in q.split()]
    assert [n(w[0]) for w in W[i:i+len(ps)]]==ps,(q,W[i:i+len(ps)])
    ini=W[i][1]-.05
    if k and abs(L[k-1][2]-a)<.02:
        ini=max(ini,W[i-1][2]-.12);L[k-1][2]=L[k][1]=round(ini,3)
    i+=len(ps)
json.dump(T,open('ep/tempo.json','w'),ensure_ascii=False)
for q,a,b in L: print(f'{a:.2f}-{b:.2f} {b-a:.2f} {q}')
for c in T['cenas']: print(c[0],round(c[1]/24,2),round(c[2]/24,2),end=' | ')
print(T['fim']/24)
