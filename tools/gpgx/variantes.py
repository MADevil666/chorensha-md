"""variantes.py ROM : les ROM de tools/variantes.py face à l'originale, un processus par cas. Mega-CD actif ou non (crs_cd), partie
identique (pilote automatique, mémoire du jeu toutes les 500 étapes), scores relus de la SRAM remplie ici ; VIDE=1 : SRAM vierge."""
import sys,os,struct,zlib,ctypes as C,subprocess,zipfile,glob,tempfile
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
P=os.path.abspath(os.path.dirname(os.path.abspath(__file__))+'/../../megadrive/proto')
if len(sys.argv)>3:
    import gpgx
    S={}
    for l in open(P+'/out/symbol.txt',errors='replace'):
        p=l.split()
        if len(p)>=3: S[p[2].split('.lto')[0]]=int(p[0],16)&0xFFFFFF
    H=dict((l.split()[1][8:],int(l.split()[2],16)) for l in open(P+'/src/crs/crs_carte.h',encoding='utf-8') if l.startswith('#define CRS_OFF_'))
    rom,mode,n=sys.argv[1:4]; j=gpgx.Jeu(rom,cd=mode.encode(),sauve='var'+n); L=j.L; L.retro_get_memory_size.restype=C.c_size_t
    s=L.retro_get_memory_data(0); t=L.retro_get_memory_size(0)
    b=b'CRS1'+b''.join(struct.pack('>Ih12s',9876540-i*1000,3,b'ESSAI') for i in range(10)); k=0x5A17
    for v in b: k=((k<<1|k>>15)&0xFFFF)+v&0xFFFF
    b+=struct.pack('>H',k)
    if s and not os.environ.get('VIDE'):
        for i,v in enumerate(b): C.memset(s+2*i+1,v,1)
    R=S['crs_ram']; O=S['crs_options']; N=S['crs_profil_n']
    for _ in range(100): j.w(S['crs_sans_intro'],1); j.trames()
    j.trames(300); relu=j.r32(S['rangs'])==9876540; actif=j.r8(S['crs_cd'])
    for k,v in ((0,1),(2,4),(3,3),(4,0),(9,0),(10,0),(11,0),(12,1),(13,0),(14,0),(18,1)): j.w(O+2*k,v)
    j.w(S['crs_auto'],240); j.presse('DOWN'); j.presse('A'); i=0
    while not j.r(S['crs_mode_jeu']&~1) and i<1500: j.trames(); i+=1
    h=[]; n0=j.r32(N); vu=0; i=0
    while len(h)<6 and i<5000:
        j.trames(); i+=1; im=j.r(R+H['image_jeu'])
        if im>=500*(len(h)+1):        # score, stage, puis décor, script du stage et vaisseau (pas le meilleur score, qui dépend de la SRAM)
            z=[j.r(R+H[x]+2*k) for x,c in (('score',7),('decor_cible0',58)) for k in range(c)]; h.append('%d:%08x'%(im,zlib.crc32(repr(z).encode())))
    print('%-16s Mega-CD %d  SRAM %6d  scores relus %-5s  %d trames  %s'%(n,actif,t,relu,i,' '.join(h)),flush=True); os._exit(0)
V=sys.argv[1]; d=tempfile.mkdtemp(); zipfile.ZipFile(V[:-4]+'_megasd.zip').extractall(d); m=glob.glob(d+'/*/*.md')[0]; e=V[:-4]+'_everdrive_pro.bin'
cas=[(V,'none','orig_sans'),(V,'auto','orig_auto'),(V,'sega/mega cd','orig_cd'),(e,'auto','everdrive_auto'),(e,'none','everdrive_none'),(e,'sega/mega cd','everdrive_cd'),(m,'auto','megasd_auto'),(m,'sega/mega cd','megasd_cd')]
q=[subprocess.Popen([sys.executable,os.path.abspath(__file__),*c],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) for c in cas]
for c,x in zip(cas,q): print(x.communicate()[0].strip()[-600:] or c)
