"""voyants.py STAGE [TOUR] : voyants du Mega-CD à la destruction du boss (BOSS ONLY, MUTEKI, boss affaibli ici) ; FINAL=1 voyants.py 7 1 : boss final ; MINI=1 : stage entier, mini-boss compris (1 et 5) ;
voyants.py 0 : vaisseau touché (bouclier posé ici, puis vies), avec une pause pendant un clignotement. Lit sub_voyants (sub.c), la valeur envoyée en $FF8000, que
l'émulateur ne montre pas : bit 1 READY, bit 0 ACCESS."""
import sys,os,time,ctypes as C
from itertools import groupby
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import gpgx
P=os.path.abspath(os.path.dirname(os.path.abspath(__file__))+'/../../megadrive/proto'); st=int(sys.argv[1]); tour=int(sys.argv[2]) if len(sys.argv)>2 else 0; DUREE=float(os.environ.get('DUREE','55')); t0=time.time()
S={}
for l in open(P+'/out/symbol.txt',errors='replace'):
    p=l.split()
    if len(p)>=3: S[p[2].split('.lto')[0]]=int(p[0],16)&0xFFFFFF
T={l.split()[2]:int(l.split()[0],16) for l in open(P+'/out/sub/sub.sym') if len(l.split())==3}
H=dict((l.split()[1][8:],int(l.split()[2],16)) for l in open(P+'/src/crs/crs_carte.h',encoding='utf-8') if l.startswith('#define CRS_OFF_'))
j=gpgx.Jeu(P+'/out/rom.bin',cd=True,sauve=f'voy{st}_{tour}'); R=S['crs_ram']; O=S['crs_options']; Q=T['crs_ram']
for _ in range(100): j.w(S['crs_sans_intro'],1); j.trames()
j.trames(260)
pr=open(P+'/out/sub/prog.bin','rb').read(); b=[x-0x10000 for x in gpgx.memoire_sub(pr[0x1000:0x1100])]; b=[x-0x1000 for x in b]
def o(ad,bb=None): return C.string_at((bb or B)+(ad^1),1)[0]
b=[x for x in b if o(T['sub_voyants']+1,x)==3 and o(T['sub_voyants'],x)==0]; assert len(b)==1,b; B=b[0]
m=lambda a:o(a)<<8|o(a+1)
def w(a,v): C.memset(B+(a^1),v>>8&255,1); C.memset(B+((a+1)^1),v&255,1)
voy=lambda:m(T['sub_voyants']); g=lambda n:j.r(R+H[n]); bou,mor=Q+H['bombes']-6,Q+H['bombes']+4
print('au titre : voyants',voy())
boss=int(st>0); MINI=int(os.environ.get('MINI','0'))
for k,v in ((0,boss),(2,4),(3,3),(4,0),(9,boss*(not MINI)),(10,0),(11,0),(12,tour<<5|max(st,1)),(13,tour),(14,boss*(not MINI)),(18,0)): j.w(O+2*k,v)
j.w(S['crs_auto'],240 if boss else 0); j.presse('DOWN'); j.presse('A')
while not j.r(S['crs_mode_jeu']&~1): j.trames()
ROUT={0x188d0:1,0x21a80:5,0x193f8:1,0x19dc8:2,0x1b318:3,0x1d29c:4,0x1f8c8:6,0x209c0:6,0x22b3a:5,0x263b0:7,0x2862e:8,0x29ff0:8,0x2ae1a:8}; TX=int(T['crs_texte'])
L=[]; ev=[]; im=-1; age={}; ps=0; pm=pb=0; fait=0; pause=0; fin=0
while time.time()-t0<DUREE and not(fin and len(L)>fin+250):
    j.trames(); n=m(Q+H['image_jeu'])
    if n==im: continue
    im=n; L.append((im,voy()))
    if os.environ.get('FINAL') and len(L)==230: w(Q+H['phase'],0x300); w(Q+H['minuterie'],0)        # stage 7 : boss final du 2-7 tout de suite
    if boss:
        sc=j.r32(R+H['score'])+j.r32(R+H['score_ajout'])
        if len(L)>5 and sc-ps>=4000 and g('phase')<0x300: ev.append((im,f'prime {sc-ps}'))
        ps=sc
        for k in range(128):
            a=Q+H['pool_premier']+k*128
            if st==7 and m(a+0x22)==0x221 and 1<m(a+0x5c)<0x8000: w(a+0x5c,1)      # bras et autres parties
            if m(a+0x22) and ((m(a+0x24)<<16|m(a+0x26))-TX) in ROUT:
                if os.environ.get('SUIVI') and len(L)%200==0: print(im,f'{(m(a+0x24)<<16|m(a+0x26))-TX:x} pv',m(a+0x5c),'7e',m(a+0x7e),'7a',m(a+0x7a),'7c',m(a+0x7c),'xy',m(a),m(a+2),flush=True)
                f=(m(a+0x24)<<16|m(a+0x26))-TX; c=(k,f); age[c]=age.get(c,0)+1
                if age[c]==1: ev.append((im,f'boss {f:x}'))
                if age[c]>60 and 1<m(a+0x5c)<0x8000 and (f!=0x263b0 or m(a+0x7e)) and (f<0x2862e or m(a+0x7e)==1): w(a+0x5c,1)
                w(Q+H['vaisseau_x'],max(0x800,min(0x3C00,(m(a)+(len(L)>>2&15)*128-960)&0xFFFF)) if m(a)<0x8000 else 0x2200)      # vaisseau sous le boss
            else: [age.pop(c) for c in list(age) if c[0]==k]
        if not MINI and not age and any('prime' in e[1] for e in ev) and st!=4 and not fin and (st!=7 or g('phase')>=0x400 or not tour) : fin=len(L)
    else:
        d,e=m(mor),m(bou)
        if d and not pm: ev.append((im,'vaisseau detruit'))
        if e<pb: ev.append((im,'bouclier perdu'))
        pm,pb=d,e
        if not fait and len(L)>120: fait=1; w(bou,1); pb=1
        if not pause and voy()==2:
            pause=1; j.presse('START',3); j.trames(30); V=set()
            for _ in range(60): j.trames(); V.add((m(Q+H['image_jeu']),voy()))
            ev.append((im,f'PAUSE : image, voyants {V}')); j.presse('START',3)
        if len(L)>100 and g('fin_partie'): break
R2=[(x[0][0],x[-1][0],k) for k,x in ((k,list(x)) for k,x in groupby(L,lambda e:e[1]))]; i=0
while i<len(R2):
    if R2[i][2]==3: i+=1; continue
    d=R2[i][0]; q=0; u=3
    while i<len(R2) and (R2[i][2]!=3 or R2[i][1]-R2[i][0]<5): q+=R2[i][2]!=3; u&=R2[i][2]; f=R2[i][1]; i+=1
    ev.append((d,f"  -> {({2:'ACCESS',1:'READY',0:'les deux'})[u]} : {q} clignotements jusqu'à l'image {f}"))
for e in sorted(ev,key=lambda e:e[0]): print(*e)
print('fin : image',im,'voyants',voy(),'phase',hex(g('phase')),'secondes',round(time.time()-t0))
