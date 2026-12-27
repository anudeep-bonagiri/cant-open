#!/bin/sh
# Prints the command that starts the hands on the lab machine, on its own fresh copy of the clean Ubuntu.
# usage: hands.sh SESSION NAME
echo "colab ssh -s $1 -i $HOME/.ssh/colab_ed25519 -- 'cd /content/lab && { [ -d live-$2 ] || cp -a clean live-$2; } && exec python3 -I -u repo/agent/hands.py --root /content/lab/live-$2 --proot /content/lab/proot --snapshots /content/lab/saves-$2'"
