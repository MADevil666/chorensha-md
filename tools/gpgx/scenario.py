"""Enchaînements avec / sans Mega-CD : python scenario.py nom cd(0|1) dossier. Une ligne d'état par point, photo à chaque point."""
import sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import gpgx,zlib
P=os.path.abspath(os.path.dirname(os.path.abspath(__file__))+'/../../megadrive/proto'); nom,cd,D=sys.argv[1],sys.argv[2]=='1',sys.argv[3]
S={}
for l in open(P+'/out/symbol.txt',errors='replace'):
    p=l.split()
    if len(p)>=3: S[p[2].split('.lto')[0]]=int(p[0],16)&0xFFFFFF
j=gpgx.Jeu(P+'/out/rom.bin',cd=cd,sauve=f'sc_{nom}_{int(cd)}'); R=S['crs_ram']; k=0
def pt(t):
    global k; k+=1; f=f'{D}/sc_{nom}_{int(cd)}_{k:02d}.png'; r=j.photo(f)
    print(f"{nom:8} cd={int(cd)} {t:22} la={j.r(S['crs_cd']&~1)>>8} n={j.r32(S['crs_profil_n']):5} image={j.r(R+0x4a):5} stage={j.r(R+0x6e)} score={j.r32(R+0x6a)} vies={j.r(R+0x7008)} pannes={j.r(S['crs_cd_etat']+6)} inconnu={j.r(S['crs_inconnu_nombre'])}",flush=True)
def jusqua(c,m):
    for t in range(m):
        if c(): return t
        j.trames()
    print('  DELAI DEPASSE',nom,cd); return m
def presse(b): j.presse(b); j.trames(6)
def passe_intro():
    for _ in range(100): j.w(S['crs_sans_intro'],1); j.trames()
if nom=='c_tenu':
    j.joy.add(gpgx.B['C']); passe_intro(); j.trames(100); j.joy.clear(); j.trames(200); pt('titre, C tenu')
else: passe_intro(); j.trames(300); pt('titre')
img=lambda: j.r(R+0x4a)
if nom in('fin','c_tenu'):
    presse('START'); jusqua(lambda:img()>300,2000); pt('jeu')
    presse('START'); j.trames(30); a=img(); pt('pause'); j.trames(60); assert a==img(),'la pause ne tient pas'; pt('pause +60'); presse('START'); jusqua(lambda:img()>a+60,400); pt('repris')
    jusqua(lambda:j.r(R+0x44)!=0,20000); pt('game over'); j.trames(300); pt('scores'); 
    for _ in range(14): presse('A'); j.trames(20)
    j.trames(200); pt('apres scores'); presse('START'); j.trames(200); pt('titre ?')
    presse('DOWN'); presse('A'); j.trames(400); pt('continue')
if nom=='demo':
    jusqua(lambda:j.r32(S['crs_profil_n'])>5,6000); jusqua(lambda:img()>900,3000); pt('demo'); presse('START'); j.trames(150); pt('retour titre')
    presse('A'); jusqua(lambda:50<img()<900,1500); j.trames(200); pt('partie apres demo'); presse('START'); j.trames(20); pt('pause')
if nom=='reset':
    presse('START'); jusqua(lambda:img()>200,2000); pt('jeu'); j.L.retro_reset(); passe_intro(); j.trames(300); pt('titre apres reset'); presse('START'); j.trames(400); pt('jeu apres reset')
if nom=='panne':
    presse('START'); jusqua(lambda:img()>200,2000); pt('jeu')
    j.w(S['der'],0x7777); j.trames(400); pt('panne provoquee'); j.trames(200); presse('START'); j.trames(400); pt('titre sans lui'); presse('START'); j.trames(400); pt('jeu sans lui')
os._exit(0)
