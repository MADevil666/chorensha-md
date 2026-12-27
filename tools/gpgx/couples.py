"""Relevé des objets et sprites demandés (numéro ou motif, palette) pendant une partie automatique, pour convertir d'avance leurs
motifs (tools/ajoute_couples.py).   couples.py stage tour boss trames sortie.txt"""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import gpgx, numpy as np
P=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../megadrive/proto/out')); S={}
for l in open(P+'/symbol.txt',errors='replace'):
    p=l.split()
    if len(p)>=3: S[p[2].split('.lto')[0]]=int(p[0],16)&0xFFFFFF
st,tour,boss,N=map(int,sys.argv[1:5]); j=gpgx.Jeu(P+'/rom.bin',cd=False,sauve='cp%d%d%d'%(st,tour,boss)); O=S['crs_options']; j.trames(400)
for k,v in ((0,1),(2,4),(3,0),(4,0),(9,boss),(10,0),(11,0),(12,tour<<5|st),(13,tour),(14,boss),(18,0)): j.w(O+2*k,v)
j.w(S['crs_auto'],240); j.presse('DOWN'); j.presse('A'); j.trames(60)
V=set(); n0=j.r32(S['crs_profil_n'])
L=[('O','crs_obj_tampon','crs_obj_ptr'),('O','crs_obje_tampon','crs_obje_ptr'),('S','crs_spr_tampon','crs_spr_ptr'),('S','crs_spre_tampon','crs_spre_ptr'),('S','crs_sprt_tampon','crs_sprt_ptr')]
for t in range(N):
    j.trames()
    for c,b,p in L:
        a=S[b]&0xFFFF; e=j.r32(S[p])&0xFFFF
        if not a<e<=a+0x900: continue
        m=np.array(j.ram[a>>1:e>>1]).reshape(-1,4)
        V.update((c,int(x)&(0x1FFF if c=='O' else 0x7FF),int(y)>>8&15) for x,y in m[:,2:4])
open(sys.argv[5],'w').write('\n'.join('%s %d %d'%v for v in sorted(V))+'\n')
print(st,tour,boss,'etapes',j.r32(S['crs_profil_n'])-n0,'stage atteint',hex(j.r(S['crs_ram']+0x4a)),'couples',len(V),'conversions',j.r32(S['crs_spr_compte']+8),flush=True); os._exit(0)
