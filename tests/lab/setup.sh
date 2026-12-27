#!/bin/bash
# TEST RIG. Makes a clean Ubuntu 26.04 folder on a throwaway Colab machine (CPU). Run there, as root,
# with this repo at /content/lab/repo. Colab does not allow mounts, so commands run under proot, which gives the
# folder a /proc like a real machine has. It makes installs slower: ffmpeg took 76 seconds with it and 57 without.
set -euo pipefail
B=/content/lab; REL=https://cdimage.ubuntu.com/ubuntu-base/releases/26.04/release; F=ubuntu-base-26.04.1-base-amd64.tar.gz
cd "$B"
command -v rsync >/dev/null || { apt-get update -qq; apt-get install -y -qq rsync >/dev/null; }
# proot 5.5.0, because older ones break the coreutils of Ubuntu 26.04
P=https://github.com/proot-me/proot/releases/download/v5.5.0
[ -x proot ] || { curl -sSL -o proot $P/proot; curl -sSL $P/SHA256SUMS | grep ' proot$' | sha256sum -c -; chmod +x proot; }
[ -f $F ] || curl -sSLO $REL/$F
curl -sS $REL/SHA256SUMS | grep " \*$F\$" | sha256sum -c -
rm -rf clean; mkdir clean; tar xzf $F -C clean
cp -L /etc/resolv.conf clean/etc/resolv.conf
for d in "null 1 3" "zero 1 5" "full 1 7" "random 1 8" "urandom 1 9" "tty 5 0"; do set -- $d; rm -f clean/dev/$1; mknod -m 666 clean/dev/$1 c $2 $3; done
ln -sfn /proc/self/fd clean/dev/fd
mkdir -p clean/opt/cant-open; cp -r repo/agent clean/opt/cant-open/agent; rm -rf clean/opt/cant-open/agent/__pycache__
[ -f uv ] || curl -sSL https://github.com/astral-sh/uv/releases/download/0.9.24/uv-x86_64-unknown-linux-gnu.tar.gz | tar xz --strip-components=1
cp uv clean/opt/cant-open/uv
env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root chroot clean sh /opt/cant-open/agent/install.sh
rm clean/opt/cant-open/uv
du -sh clean; grep PRETTY clean/etc/os-release
