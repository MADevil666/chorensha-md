"""Bilan de la file DMA vidée au retour de trame (sonde crs_dma_mesure de main.c, lignes V de releve_appelants).
   analyse_dma.py releve.txt [...]
Capacité de référence : 7200 octets par retour de trame en NTSC (DMA_TRANSFER_CAPACITY_NTSC de SGDK)."""
import sys
CAP = 7200
for f in sys.argv[1:]:
    vus = {}
    for l in open(f):
        if l.startswith('V '):
            v = [int(x) & 0xFFFFFFFF for x in l.split()[1:5]]
            vus[v[0]] = v
    m = [v for k, v in sorted(vus.items()) if k > 0]
    oc = sorted(v[1] >> 16 for v in m); nb = sorted(v[1] & 0xFFFF for v in m)
    mo = sorted(v[2] >> 16 for v in m); refus = [v[3] >> 16 for v in m]
    q = lambda a, p: a[min(len(a) - 1, int(p * len(a)))]
    print(f)
    print('  images %d' % len(m))
    print('  octets/image   : médiane %5d  90 %% %5d  99 %% %5d  max %5d   (capacité %d)' % (q(oc, .5), q(oc, .9), q(oc, .99), oc[-1], CAP))
    print('  marge          : médiane %5d  au 90e centile %5d  au 99e %5d  au pire %5d octets = %d / %d / %d / %d tuiles' % (
        CAP - q(oc, .5), CAP - q(oc, .9), CAP - q(oc, .99), CAP - oc[-1],
        (CAP - q(oc, .5)) // 32, (CAP - q(oc, .9)) // 32, (CAP - q(oc, .99)) // 32, (CAP - oc[-1]) // 32))
    print('  transferts     : médiane %3d  90 %% %3d  max %3d   (file SGDK : 80)' % (q(nb, .5), q(nb, .9), nb[-1]))
    print('  motifs du cache: médiane %3d  90 %% %3d  max %3d   (limite MAX_ENVOIS 32) ; images au plafond : %.1f %%' % (
        q(mo, .5), q(mo, .9), mo[-1], 100 * sum(1 for x in mo if x >= 31) / len(m)))
    print('  images avec chargements refusés : %.1f %% (total %d)' % (100 * sum(1 for x in refus if x) / len(m), sum(refus)))
