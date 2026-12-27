"""Complète spr_conv.bin / spr_index.bin (sprites_md.py) avec les couples (motif, palette) des relevés tools/gpgx/couples.py :
sans eux, la Mega Drive convertit ces motifs à la volée (lent, 4 par image au plus : des pièces manquent).
Les motifs convertis identiques ne sont rangés qu'une fois. À lancer ensuite : reduit_md.py puis miroir_conv.py (build.bat).
  ajoute_couples.py dossier_res_crs crs_spr_pal.h releve.txt..."""
import os,struct,sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from reduit_md import EFFACES,lit_conv
from miroir_conv import motifs_retournes
R,pal=sys.argv[1:3]; L=lambda f:open(f'{R}/{f}','rb').read()
pcg,ref,frm,ancien=L('xsp_pcg.bin'),L('xsp_ref.bin'),L('xsp_frm.bin'),L('spr_conv.bin'); conv=[bytes(t) for t in lit_conv(pal)]
idx=[list(struct.unpack_from('>2048H',L('spr_index.bin'),p*4096)) for p in range(16)]
base={(p,m) for p in range(16) for m in range(2048) if idx[p][m]!=0xFFFF}; tous=set(base)
for f in sys.argv[3:]:
    for l in open(f):
        c,a,p=l.split(); a,p=int(a),int(p)
        if c=='S': tous.add((p,a)); continue
        if a*8+8>len(ref): continue
        n,_,o=struct.unpack_from('>HHI',ref,a*8)
        for k in range(n):
            m,at=struct.unpack_from('>HH',frm,(o+k)*8+4); tous.add(((at>>8&15)^p,m&0x7FF))
tous={(p,m) for p,m in tous if m*128+128<=len(pcg)}
ret=motifs_retournes(L('xsp_ref_md.bin'),L('xsp_frm_md.bin'))     # en tête : seuls copiés dans spr_conv_miroir.bin
banque=bytearray(); ou={}; faux=0
for p,m in sorted(tous,key=lambda c:(c[1] not in ret,c[1],c[0])):
    d=pcg[m*128:m*128+128].translate(conv[p])
    if (p,m) in base and ancien[idx[p][m]*128:idx[p][m]*128+128]!=d: faux+=1
    c=(d,m if m in EFFACES else -1)
    if c not in ou: ou[c]=len(banque)//128; banque+=d
    idx[p][m]=ou[c]
open(f'{R}/spr_conv.bin','wb').write(banque); open(f'{R}/spr_index.bin','wb').write(b''.join(struct.pack('>2048H',*i) for i in idx))
print(f'couples {len(base)} -> {len(tous)}, motifs ranges {len(ancien)//128} -> {len(banque)//128} ({len(banque)} octets), anciens differents : {faux}')
