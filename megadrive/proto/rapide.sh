#!/bin/bash
# compile le code seulement (relogeur, deuxieme processeur, ROM) ; build.bat refait aussi toutes les donnees
cd "$(dirname "$0")"; P=../..; export GDK=$(cygpath -m "$PWD/$P/outils_dev/sgdk"); export PATH="$PWD/$P/outils_dev/sgdk/bin:$PATH"; G=$P/tools/recomp; J=$G/config_proto.json
python -I $G/relogeur.py prepare $J > out_relogeur.txt || exit 1
python -I sub/mk.py || exit 1
rm -f out/src/crs/crs_bin.o
"$GDK/bin/make.exe" -f "$GDK/makefile.gen" -j6 > out/make.txt 2>&1 || { sed 's/\x1b\[[0-9;]*[mK]//g' out/make.txt | grep -E "error|undefined|Error" | head -30; exit 1; }
sed 's/\x1b\[[0-9;]*[mK]//g' out/make.txt | grep "src/.*warning" | head
[ $(stat -c %s out/rom.bin) -le 4194304 ] || { echo "ROM trop grande"; exit 1; }
python -I $G/relogeur.py patch $J out/rom.bin out/symbol.txt
