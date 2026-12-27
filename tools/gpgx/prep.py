"""Contrôle des sprites préparés par le Mega-CD : même partie avec et sans (crs_sans_prep), tables des sprites comparées image par
image.   prep.py stage tourelles boss images"""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import gpgx, numpy as np, subprocess
P=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../megadrive/proto/out')); S={}
for l in open(P+'/symbol.txt',errors='replace'):
    p=l.split()
    if len(p)>=3: S[p[2].split('.lto')[0]]=int(p[0],16)&0xFFFFFF
def une(st,tour,boss,N,sans,f):
    j=gpgx.Jeu(P+'/rom.bin',cd=True,sauve='pr%d%d%d%d'%(st,tour,boss,sans)); O=S['crs_options']; [(j.w(S['crs_sans_intro'],1),j.trames()) for _ in range(100)]; j.trames(300)
    for k,v in ((0,1),(2,4),(3,int(os.environ.get('EFFETS','1'))),(4,0),(9,boss),(10,0),(11,0),(12,st),(13,0),(14,boss),(18,tour)): j.w(O+2*k,v)
    j.w(S['crs_auto'],240); j.w(S[os.environ.get('DRAPEAU','crs_sans_prep')],sans); j.presse('DOWN'); j.presse('A')
    while not j.r(S['crs_mode_jeu']&~1): j.trames()
    T={}; t=0; n0=j.r32(S['crs_profil_n']); v=0; cp=set()
    while j.r32(S['crs_profil_n'])-n0<N and t<N*3:
        j.trames(); t+=1
        n=j.r32(S['crs_profil_n']); im=j.r(S['crs_spr_image'])
        a=(j.r32(S['crs_spr_table'])&0xFFFF)>>1
        if j.r(S['crs_table_pret'])==im:                 # table complète, pas en cours d'écriture
            T[im]=(np.array(j.ram[a:a+320],dtype='<u2').tobytes(), tuple(j.r32(S['crs_spr_sature']+4*i) for i in range(4)))
    import pickle; pickle.dump((T,j.r32(S['crs_profil_n'])-n0,t,j.r32(S['crs_prep']),j.r(S['crs_cd_etat']+6),sum(len(set(np.frombuffer(v[0],'<u2')))for v in T.values())),open(f,'wb')); os._exit(0)
if __name__=='__main__':
    st,tour,boss,N=map(int,sys.argv[1:5])
    if len(sys.argv)>5: une(st,tour,boss,N,int(sys.argv[5]),sys.argv[6])
    import tempfile,pickle; d=tempfile.mkdtemp(); q=[subprocess.Popen([sys.executable,__file__,*sys.argv[1:5],str(s),f'{d}/{s}']) for s in (0,1)]; [x.wait() for x in q]
    A,B=[pickle.load(open(f'{d}/{s}','rb')) for s in (0,1)]; c=sorted(set(A[0])&set(B[0])); 
    def liste(b):
        w=np.frombuffer(b,'<u2').reshape(80,4); r=[]
        for k in range(80):
            r.append((int(w[k,0]),int(w[k,1])>>8,int(w[k,2]),int(w[k,3])))
            if not w[k,1]&0x7F: break
        return r
    D=[i for i in c if liste(A[0][i][0])!=liste(B[0][i][0])]
    print(f'stage {st} tourelles {tour} boss {boss}: {len(c)} images comparees, differentes {len(D)} {D[:5]} | vitesse prepare {100*A[1]/A[2]:.1f} / refait {100*B[1]/B[2]:.1f} | prep {A[3]:x}/{B[3]:x} pannes {A[4]},{B[4]} | empreinte {A[5]} mode',flush=True)
    if D: i=D[0]; a,b=liste(A[0][i][0]),liste(B[0][i][0]); print(len(a),len(b),[(k,x,y) for k,(x,y) in enumerate(zip(a,b)) if x!=y][:6])
