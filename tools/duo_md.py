"""Réductions à deux opérateurs des instruments joués à deux sur la voie FM 3 (mode spécial, opm2md.py --plan ... --duo).

Par morceau : (FB et CON de l'instrument OPM, multiples de ses opérateurs M1, M2, C1, C2) -> pour la 1re puis la 2e voix
(sans feedback possible) : (FB, multiple, TL, opérateur dont l'enveloppe est reprise) du modulateur, opérateur OPM repris
comme porteuse, correction de son TL. Cherché sur des rendus MAME comparés au YM2151 (2026-12-24).
"""
DUO = {
    "sz2_s4": {
        (0x3C, (7, 2, 2, 4)): ((0, 2, 20, 1, 3, 0), (0, 2, 20, 1, 3, 0)),
    },
    "sz2_s2": {
        (0x24, (1, 5, 4, 1)): ((5, 1, 12, 1, 3, -14), (0, 1, 6, 1, 2, -1)),
        (0x34, (1, 1, 3, 2)): ((7, 1, 18, 0, 3, -6), (0, 1, 12, 0, 2, -3)),
        (0x31, (8, 1, 0, 0)): ((7, 5, 18, 1, 3, 1), (0, 2, 6, 1, 3, 1)),
        (0x3D, (2, 1, 1, 2)): ((5, 1, 12, 0, 3, -3), (0, 1, 6, 1, 3, -2)),
        (0x38, (2, 2, 2, 1)): ((7, 2, 30, 1, 3, -1), (0, 4, 42, 0, 3, -3)),
        (0x05, (1, 1, 1, 1)): ((5, 2, 30, 0, 2, -20), (0, 3, 30, 0, 2, -15)),
        (0x29, (11, 1, 12, 7)): ((7, 1, 6, 1, 3, 3), (0, 1, 6, 1, 3, 5)),
        (0x35, (1, 1, 1, 1)): ((7, 3, 12, 1, 3, -12), (0, 3, 6, 1, 3, -10)),
        (0x31, (1, 1, 0, 0)): ((7, 0, 24, 1, 3, -9), (0, 0, 6, 0, 3, 0)),
    },
    "sz2_end": {
        (0x3D, (2, 1, 1, 2)): ((5, 1, 12, 0, 3, -2), (0, 1, 6, 0, 3, -1)),
        (0x3D, (2, 2, 1, 4)): ((5, 1, 12, 0, 3, -11), (0, 1, 6, 0, 1, -4)),
        (0x05, (1, 1, 1, 1)): ((0, 1, 18, 1, 1, -13), (0, 1, 18, 1, 1, -13)),
    },
}
