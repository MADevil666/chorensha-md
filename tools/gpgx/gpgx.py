"""gpgx.py : fait tourner une ROM dans Genesis Plus GX (cœur libretro), avec un Mega-CD et un faux BIOS (en-tete seul, aucun code de Sega), ou sans."""
import ctypes as C,sys,os,struct
import numpy as np
D=os.path.dirname(os.path.abspath(__file__))+'/gpgx'
class V(C.Structure): _fields_=[('k',C.c_char_p),('v',C.c_char_p)]
class G(C.Structure): _fields_=[('p',C.c_char_p),('d',C.c_char_p),('n',C.c_size_t),('m',C.c_char_p)]
B=dict(B=0,A=1,START=3,UP=4,DOWN=5,LEFT=6,RIGHT=7,C=8)     # bouton de la manette -> numero libretro
class Jeu:
    def __init__(s,rom,cd=True,sauve='s'):
        s.joy=set(); s.img=None; s.son=[]; s.garde_son=False; s.cles=set(); sy=f'{D}/sys_{sauve}'; os.makedirs(sy,exist_ok=True); SY=sy.encode()
        b=bytearray(b'\xff'*0x20000); b[0:8]=struct.pack('>II',0xFFFD00,0x200); b[0x100:0x110]=b'SEGA MEGA DRIVE '; b[0x120:0x150]=b'FAUX BIOS'.ljust(48); b[0x1F0:0x200]=b'JUE'.ljust(16); b[0x200:0x202]=b'\x60\xfe'
        for r in 'UEJ': open(f'{sy}/bios_CD_{r}.bin','wb').write(b)
        OPT={b'genesis_plus_gx_add_on':cd if isinstance(cd,bytes) else b'sega/mega cd' if cd else b'none',b'genesis_plus_gx_region_detect':b'ntsc-j',b'genesis_plus_gx_system_hw':b'mega drive / genesis',b'genesis_plus_gx_no_sprite_limit':os.environ.get('SANSLIMITE','disabled').encode()}
        @C.CFUNCTYPE(None,C.c_int,C.c_char_p)
        def log(l,t): pass
        @C.CFUNCTYPE(C.c_bool,C.c_uint,C.c_void_p)
        def env(c,d):
            c&=0xFFFF
            if c==10: return True
            if c in(9,31): C.cast(d,C.POINTER(C.c_char_p))[0]=SY; return True
            if c==15:
                v=C.cast(d,C.POINTER(V))[0]
                s.cles.add(v.k)
                if v.k.endswith((b'_volume',b'_preamp',b'_eq_low',b'_eq_mid',b'_eq_high')): C.cast(d,C.POINTER(V))[0].v=b'100'; return True   # sans reponse : voies muettes
                if v.k in OPT: C.cast(d,C.POINTER(V))[0].v=OPT[v.k]; return True
                return False
            if c==27: C.cast(d,C.POINTER(C.c_void_p))[0]=C.cast(log,C.c_void_p).value; return True
            return False
        @C.CFUNCTYPE(None,C.c_void_p,C.c_uint,C.c_uint,C.c_size_t)
        def vid(p,w,h,pi):
            s.dernier=(p,w,h,pi)
            if p and s.veut: s.img=(C.string_at(p,pi*h),w,h,pi)
        @C.CFUNCTYPE(None,C.c_int16,C.c_int16)
        def a1(x,y): pass
        @C.CFUNCTYPE(C.c_size_t,C.c_void_p,C.c_size_t)
        def a2(p,n):
            if s.garde_son: s.son.append(C.string_at(p,n*4))
            return n
        @C.CFUNCTYPE(None)
        def poll(): pass
        @C.CFUNCTYPE(C.c_int16,C.c_uint,C.c_uint,C.c_uint,C.c_uint)
        def inp(p,d,i,k): return int(p==0 and k in s.joy)
        s.garde=[log,env,vid,a1,a2,poll,inp]; s.veut=False; L=s.L=C.CDLL(D+'/genesis_plus_gx_libretro.dll')
        L.retro_set_environment(env); L.retro_set_video_refresh(vid); L.retro_set_audio_sample(a1); L.retro_set_audio_sample_batch(a2); L.retro_set_input_poll(poll); L.retro_set_input_state(inp); L.retro_init()
        s.rom=open(rom,'rb').read(); assert L.retro_load_game(C.byref(G(rom.encode(),s.rom,len(s.rom),None)))
        L.retro_get_memory_data.restype=C.c_void_p; s.ram=(C.c_uint16*32768).from_address(L.retro_get_memory_data(2))
    def r(s,a): return s.ram[(a&0xFFFF)>>1]
    def w(s,a,v): s.ram[(a&0xFFFF)>>1]=v&0xFFFF
    def r32(s,a): return s.r(a)<<16|s.r(a+2)
    def r8(s,a): v=s.r(a); return v&255 if a&1 else v>>8
    def trames(s,n=1):
        for _ in range(n): s.L.retro_run()
    def presse(s,b,n=4): s.joy.add(B[b]); s.trames(n); s.joy.discard(B[b]); s.trames(n)
    def photo(s,f=None):
        from PIL import Image
        s.veut=True; s.img=None
        while s.img is None: s.trames()
        s.veut=False; d,W,H,p=s.img; a=np.frombuffer(d,'<u2').reshape(H,p//2)[:,:W]; r=np.stack([(a>>11)*8,(a>>5&63)*4,(a&31)*8],2).astype('u1')
        if f: Image.fromarray(r).save(f)
        return r
def symboles(P):
    S={}
    for l in open(P+'/out/symbol.txt',errors='replace'):
        p=l.split()
        if len(p)>=3 and p[1] in 'bBdD': S[p[2].split('.lto')[0]]=int(p[0],16)
    return S
def memoire_sub(motif):
    """adresse (dans ce processus) de la memoire du deuxieme processeur : cherche le debut de sub.bin (mots echanges)"""
    import ctypes.wintypes as W
    class M(C.Structure): _fields_=[('b',C.c_void_p),('ab',C.c_void_p),('ap',W.DWORD),('p',W.WORD),('r',C.c_size_t),('s',W.DWORD),('pr',W.DWORD),('t',W.DWORD)]
    k=C.windll.kernel32; k.VirtualQuery.argtypes=[C.c_void_p,C.POINTER(M),C.c_size_t]; m=M(); a=0; R=[]; mo=np.frombuffer(motif,'>u2').astype('<u2').tobytes()
    while k.VirtualQuery(a,C.byref(m),C.sizeof(m)):
        if m.s==0x1000 and m.pr in(4,0x40,8,0x80) and m.r>=0x80000:
            d=C.string_at(m.b or 0,m.r); i=d.find(mo)
            while i>=0: R.append((m.b or 0)+i); i=d.find(mo,i+2)
        a=(m.b or 0)+m.r
    return R
