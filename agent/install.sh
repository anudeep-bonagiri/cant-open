#!/bin/sh
# Puts the hands and the checker on a machine: a plain user for strange files, and a Python of our own
# under /opt/cant-open, so nothing here depends on, or helps with, what the agent installs later.
# Run as root, with this repo's agent folder at /opt/cant-open/agent.
set -eu
UV=0.9.24
id reader >/dev/null 2>&1 || useradd --uid 61000 --no-create-home --home-dir /case/tmp --shell /usr/sbin/nologin reader
mkdir -p /tools /opt/cant-open
cd /opt/cant-open
export UV_PYTHON_INSTALL_DIR=/opt/cant-open/python UV_CACHE_DIR=/opt/cant-open/cache UV_LINK_MODE=copy
./uv --version | grep -q "$UV" || { echo "expected uv $UV at /opt/cant-open/uv"; exit 1; }
./uv venv -q --python 3.13 venv
./uv pip install -q --python venv/bin/python 'pypdfium2==5.16.1' 'pillow==13.0.0' 'av>=14'
rm -rf cache
chmod -R a+rX,go-w /opt/cant-open
T=$(mktemp -d); TMPDIR=$T venv/bin/python -I agent/check.py /etc/hostname | grep -q '^{"check"' && echo "checker ready"; rm -r "$T"
