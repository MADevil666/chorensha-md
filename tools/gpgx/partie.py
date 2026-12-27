"""Joue la même partie (pilote automatique crs_auto) avec et sans Mega-CD dans Genesis Plus GX et compare.
  python partie.py --pas N --stages 1,2,.. [--boss] [--effets 0 FULL 1 LIGHT 2 MIN 3 AUTO] [--sans | --avec] [--photo pas,pas --dossier d] [--img]
Une ligne par trame : étapes de logique affichées (crs_profil_n) ; l'état comparé est relevé à chaque étape nouvelle."""
import argparse,os,sys,subprocess,json,hashlib
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
P=os.path.abspath(os.path.dirname(os.path.abspath(__file__))+'/../../megadrive/proto')
a=argparse.ArgumentParser(); a.add_argument('--pas',type=int,default=2000); a.add_argument('--stages',default='1'); a.add_argument('--boss',action='store_true'); a.add_argument('--effets',type=int,default=1)
a.add_argument('--tour',type=int,default=0); a.add_argument('--tourelles',type=int,default=0); a.add_argument('--un',default=''); a.add_argument('--poke',default='',help='symbole=valeur,...'); a.add_argument('--photo',default=''); a.add_argument('--dossier',default='.'); a.add_argument('--sortie',default='.'); a.add_argument('--demo',action='store_true'); a.add_argument('--img',action='store_true'); a.add_argument('--rom',default=P+'/out/rom.bin'); a.add_argument('--sym',default=P+'/out/symbol.txt')
o=a.parse_args()
def un(st,cd):
    import gpgx,zlib,numpy as np,time
    S={}
    for l in open(o.sym,errors='replace'):
        p=l.split()
        if len(p)>=3: S[p[2].split('.lto')[0]]=int(p[0],16)&0xFFFFFF
    H=dict((l.split()[1][8:],int(l.split()[2],16)) for l in open(P+'/src/crs/crs_carte.h',encoding='utf-8') if l.startswith('#define CRS_OFF_'))
    j=gpgx.Jeu(o.rom,cd=cd,sauve=f'{st}_{int(cd)}_{os.getpid()}'); R=S['crs_ram']; O=S['crs_options']; N=S['crs_profil_n']
    X=lambda x:R+H['hi_score']+x-0x4a0a6
    j.w(S['crs_sans_intro'],1)
    for _ in range(100): j.w(S['crs_sans_intro'],1); j.trames()
    if o.demo: j.w(S['crs_sans_titre'],1)
    else:
        # au titre : options écrites directement (MUTEKI, CONTINUE au stage voulu, tir max)
        j.trames(260)
        for k,v in ((0,1),(2,4),(3,o.effets),(4,0),(9,int(o.boss)),(10,0),(11,0),(12,o.tour<<5|st),(13,o.tour),(14,int(o.boss)),(18,o.tourelles)): j.w(O+2*k,v)
        j.w(S['crs_auto'],240); j.presse('DOWN'); j.presse('A')
    for q in o.poke.split(','):
        if q: j.w(S[q.split('=')[0]],int(q.split('=')[1]))
    t=0
    while j.r(X(0x4a0ca))>3 or j.r32(N)==0 or (not o.demo and not j.r(S['crs_mode_jeu']&~1)):
        j.trames(); t+=1
        if t>1500: j.photo(f'{o.dossier}/bloque_{st}_{int(cd)}.png'); return dict(err='partie pas lancee',cd=j.r(S['crs_cd']&~1),etat=[j.r(S['crs_cd_etat']+2*k) for k in range(4)])
    n0=j.r32(N); der=n0; fr=0; E=[]; V=[]; I=[]; ph=[int(x) for x in o.photo.split(',') if x]; durees=[]; c0=None; vu=-1
    ZS=[(R+H['hi_score'],0x70),(R+H['decor_cible0']-12,0x80),(R+H['decor_curseur0'],0x24)]
    while der-n0<o.pas and fr<o.pas*4+600:
        if o.img:
            j.veut=True; j.trames(); d,W,HH,pi=j.img
            c=zlib.crc32(np.frombuffer(d,'<u2').reshape(HH,pi//2)[:224,:256].tobytes())
            if not I or I[-1][1]!=c:
                I.append((j.r32(N)-n0,c))
                if os.environ.get('IMGS') and any(abs(I[-1][0]-int(q))<4 for q in os.environ['IMGS'].split(',')): np.save(f"{o.sortie}/im_{int(cd)}_{len(I)-1}_{I[-1][0]}.npy",np.frombuffer(d,'<u2').reshape(HH,pi//2)[:224,:320])
        else: j.trames()
        fr+=1; n=j.r32(N); V.append(n-n0)
        # instant stable : la logique de l'etape est finie (compteur d'images en avance d'un sur les etapes affichees)
        im=j.r(X(0x4a0ca))
        if c0 is None and im: c0=min((im-n)&0xFFFF,(im-n-1)&0xFFFF)
        if c0 is not None and (im-n-c0)&0xFFFF==1 and im!=vu:
            vu=im; E.append((im,j.r32(R+H['score']),[v for b,l in ZS for v in j.ram[(b&0xFFFF)>>1:((b&0xFFFF)>>1)+l//2]]))
        if n!=der:
            der=n; durees.append(j.r(S['crs_cd_etat']))
            if ph and n-n0>=ph[0]: j.photo(f'{o.dossier}/p{st}{"b" if o.boss else ""}_{ph.pop(0)}_{"cd" if cd else "sans"}.png'); 
    return dict(ne=[j.r(S['crs_adapt_ne']),j.r(S['crs_adapt_ne']+2)],I=I,cd=cd,trames=fr,pas=der-n0,v=100*(der-n0)/fr,E=E,score=j.r32(R+H['score']),etat=[j.r(S['crs_cd_etat']+2*k) for k in range(4)],la=j.r(S['crs_cd']&~1),dur=(sum(durees)/max(1,len(durees))/2.07,max(durees or [0])/2.07),inconnu=j.r(S['crs_inconnu_nombre']),mem=j.r(S['crs_mem_libre']),sat=[j.r32(S['crs_spr_sature']+4*k) for k in range(4)])
if o.un:
    st,cd,f=o.un.split(','); json.dump(un(int(st),cd=='1'),open(f,'w')); os._exit(0)
sts=[int(x) for x in o.stages.split(',')]; os.makedirs(o.sortie,exist_ok=True); T=[]; arg=[x for x in sys.argv[1:]]
file=[(s,c) for s in sts for c in (1,0)]; en=[]; res={}
M=max(1,(os.cpu_count() or 4)*3//4); M=min(M,8)
import time
while file or en:
    while file and len(en)<M:
        s,c=file.pop(0); f=f'{o.sortie}/r{s}_{c}{"b" if o.boss else ""}.json'
        if os.path.exists(f): os.remove(f)
        en.append((s,c,f,subprocess.Popen([sys.executable]+[os.path.abspath(__file__)]+arg+['--un',f'{s},{c},{f}'])))
    for x in en[:]:
        if x[3].poll() is not None: en.remove(x); res[x[0],x[1]]=json.load(open(x[2])) if os.path.exists(x[2]) else dict(err='plante')
    time.sleep(.1)
for s in sts:
    A,B=res[s,1],res[s,0]
    if 'err' in A or 'err' in B: print('stage',s,'avec',{k:v for k,v in A.items() if k not in 'EI'},'sans',{k:v for k,v in B.items() if k not in 'EI'}); continue
    b={e[0]:e for e in B['E']}; com=[(e,b[e[0]]) for e in A['E'] if e[0] in b]
    dif={}
    for x,y in com:
        for k,(p,q) in enumerate(zip(x[2],y[2])):
            if k in(56,57): continue   # D_05931e : pointeur
            if p!=q: dif.setdefault(k,[]).append((x[0],p,q))
    NOM=[(0x4a0a6,0x70),(0x5931e,0x80),(0x9025e,0x24)]
    def nom(k):
        k*=2
        for a_,l in NOM:
            if k<l: return '%06x'%(a_+k if a_!=0x9025e or k<4 else 0x90462+k-8)
            k-=l
    ec=[(nom(k),len(v),v[0]) for k,v in dif.items()]
    print(f"stage {s} avec {A['v']:5.1f} % ({A['trames']} trames, cd={A['la']}) sans {B['v']:5.1f} % ({B['trames']}) | {len(com)} etapes comparees, variables differentes : {ec if ec else 'aucune'} | scores {A['score']} {B['score']} | etat cd {A['etat']} calcul moy/max {A['dur'][0]:.0f}/{A['dur'][1]:.0f} lignes | inconnu {A['inconnu']} {B['inconnu']} mem {A['mem']} | sat {A['sat']} {B['sat']} | effets complets/alleges {A['ne']} {B['ne']}")
    if o.img:
        import difflib
        x,y=[e[1] for e in A['I']],[e[1] for e in B['I']]; op=[q for q in difflib.SequenceMatcher(None,y,x,autojunk=False).get_opcodes() if q[0]!='equal']
        print(f"   images distinctes {len(x)} / {len(y)}, {len(op)} ecarts",[(q[0],B['I'][min(q[1],len(y)-1)][0],q[2]-q[1],q[4]-q[3]) for q in op[:12]])
