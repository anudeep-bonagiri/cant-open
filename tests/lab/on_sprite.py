"""Runs the agent on the Sprite itself, with plain folders standing in for Box. Everything else is the real thing:
the Sprite's own save points, and Claude through the connector with no key on the machine.

  cd /opt/cant-open && brain/bin/python on_sprite.py FOLDER          opens every new file in FOLDER/in, one at a time
"""
import json, os, sys

from agent.checkpoint import SpriteCheckpoint
from agent.gateway import connector
from agent.inbox import LocalFolderInbox
from agent.machine import on_this_computer
from agent.memory import LocalFolderMemory
from agent.model import Budget, Claude
from agent.worker import Limits, Worker

top = os.path.realpath(sys.argv[1])
os.environ["ANTHROPIC_BASE_URL"], os.environ["ANTHROPIC_API_KEY"] = connector("claude"), "sprites"     # a placeholder, not a key
m, mem = on_this_computer(), LocalFolderMemory(top + "/memory")
print(m.connect(), flush=True)
w = Worker(m, SpriteCheckpoint("cant-open"), LocalFolderInbox(top + "/in"), mem, Claude(Budget(mem, 0.75, 2.0)), Limits(),
           say=lambda t: print("    " + t, flush=True))
for end in w.once():
    print("END", json.dumps(end), flush=True)
