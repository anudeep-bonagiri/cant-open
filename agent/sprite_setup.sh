#!/bin/sh
# Sets up a fresh Sprite. NOT TESTED YET as one script.
# From the laptop, in this repo (ORG is your Fly organization's short name):
#   fly sprites create -o ORG cant-open --skip-console
#   scp -r agent cant-open--default--ORG@sprites.dev:/tmp/agent
#   ssh cant-open--default--ORG@sprites.dev 'sudo sh /tmp/agent/sprite_setup.sh'
set -eu
mkdir -p /opt/cant-open
rm -rf /opt/cant-open/agent; cp -r /tmp/agent /opt/cant-open/agent
cd /opt/cant-open
curl -fsSL https://github.com/astral-sh/uv/releases/download/0.9.24/uv-x86_64-unknown-linux-gnu.tar.gz | tar xz --strip-components=1
sh agent/install.sh                                             # the hands and the checker
UV_PYTHON_INSTALL_DIR=/opt/cant-open/python ./uv venv -q --python 3.13 brain    # the agent's own loop
./uv pip install -q --python brain/bin/python 'anthropic==2.25.0'
echo "Set up. Next, as the sprite user:"
echo "  cd /opt/cant-open && BOX_INBOX_FOLDER=<id from the folder's web address> brain/bin/python -m agent first"
# When that works, from the laptop, the clock that wakes the Sprite and looks at the Box folder every minute:
#   sh scripts/timer.sh on
