"""Programme du deuxième processeur du Mega-CD -> res/crs/sub.bin (8 octets de départ, puis le programme en $10000) et
res/crs/sub_reloc.bin ; après « relogeur.py prepare », avant la compilation de la ROM.   python -I sub/mk.py"""
import os
import subprocess
import sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
P = os.path.abspath("../..").replace("\\", "/")
S = P + "/outils_dev/sgdk"
B, O = S + "/bin", "out/sub"
os.makedirs(O, exist_ok=True)
env = dict(os.environ, PATH=B.replace("/", os.sep) + os.pathsep + os.environ["PATH"])
C = [B + "/gcc.exe", "-B" + B + "/", "-m68000", "-c", "-DSUB", "-DSGDK_GCC", "-O2", "-fomit-frame-pointer", "-ffreestanding",
     "-fno-builtin", "-fms-extensions", "-fno-web", "-fno-gcse", "-fno-common", "-ffunction-sections", "-fdata-sections",
     "-Wall", "-Wextra", "-Wno-unused-parameter", "-Isrc", "-Ires", f"-I{S}/inc", f"-I{S}/res"]


def suite(*cmds):
    p = [subprocess.Popen(c, env=env, **k) for c, k in cmds]
    if any([q.wait() for q in p]):
        sys.exit("ECHEC : programme du deuxième processeur")


suite((C + ["sub/sub.c", "-o", O + "/sub.o"], {}), (C + ["src/crs/crs.c", "-o", O + "/crs.o"], {}),
      ([B + "/gcc.exe", "-B" + B + "/", "-m68000", "-c", "-DSUB", "-x", "assembler-with-cpp", "src/crs/crs_talons.s", "-o", O + "/talons.o"], {}),
      ([B + "/gcc.exe", "-B" + B + "/", "-m68000", "-c", "-x", "assembler-with-cpp", "-DCDM_REF=0xA000", "-DCDM_REF_N=2968", "-DCDM_REDUIT=0xD000", "sub/prep.s", "-o", O + "/prep.o"], {}),
      ([B + "/as.exe", "-m68000", "sub/debut.s", "-o", O + "/debut.o"], {}))
suite(([B + "/ld.exe", "-T", "sub/sub.ld", "-e", "debut"] + [f"{O}/{n}.o" for n in ("debut", "sub", "crs", "talons", "prep")]
       + [S + "/lib/libgcc.a", "-o", O + "/sub.elf", "-Map", O + "/sub.map"], {}))
with open(O + "/sub.sym", "w") as f:
    suite(([B + "/nm.exe", O + "/sub.elf"], {"stdout": f}))
suite(*(([B + "/objcopy.exe", "-O", "binary", "-j", s, O + "/sub.elf", O + "/" + n], {}) for s, n in ((".debut", "debut.bin"), (".text", "prog.bin"))))
b = open(O + "/debut.bin", "rb").read() + open(O + "/prog.bin", "rb").read()
open("res/crs/sub.bin", "wb").write(b)
suite(([sys.executable, "-I", P + "/tools/recomp/relogeur.py", "sub", P + "/tools/recomp/config_proto.json", O + "/sub.sym", "res/crs/sub_reloc.bin"], {}))
print(f"deuxième processeur : programme {len(b)} octets")
