#!/bin/bash
# After build.sh: the second stage this kernel runs on, by ref-loader build: the installed aura's second stage
# (/usr/lib/asahi-boot/m1n1.bin of the aura package, the file the stock bundle starts with), this build's own six
# device trees, the installed U-Boot. So the stock loader with this kernel's device trees in place of aurora14's.
set -eu
L=$HOME/.local/share/sleep-drain
D=$L/pr6454-20261216
cd "$D"
A=/usr/lib/asahi-boot/m1n1.bin
echo "second stage: $(sha256sum < "$A" | cut -d' ' -f1) $(stat -c %s "$A") $A, of $(pacman -Qo "$A" | sed 's/.* is owned by //')"
# The six T600x device trees, in the order the stock bundle has them (bundle.txt).
printf 'dtbs/%s.dtb\n' t6000-j314s t6000-j316s t6001-j314c t6001-j316c t6001-j375c t6002-j375d > dtbs-t600x.list
rm -f boot.bin.aura-b20-6454
"$HOME/src/sleep-drain/ref-loader" build "$A" dtbs-t600x.list boot.bin.aura-b20-6454
echo "package $(sha256sum < linux-s2r6454-7.3.0-s2r6454.pkg.tar.zst | cut -d' ' -f1) $(stat -c %s linux-s2r6454-7.3.0-s2r6454.pkg.tar.zst)"
echo "bundle  $(sha256sum < boot.bin.aura-b20-6454 | cut -d' ' -f1) $(stat -c %s boot.bin.aura-b20-6454)"
sha256sum dtbs/*.dtb
for f in dtbs/*.dtb; do cmp -s "$f" "$L/mn-20261208/$f" && echo "same as feebf517's: $f" || echo "DIFFERS from feebf517's: $f"; done
pacman -Q uboot-aurora
stat -c '%s %n' /usr/lib/asahi-boot/u-boot-nodtb.bin
