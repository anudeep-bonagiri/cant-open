"""Once, when the Box connector is connected: make the two Box folders and put the first old files in. NOT TESTED YET.

  python -m agent box FILE...       prints the settings the agent needs, one NAME=value on each line

Everything goes through the Sprites connector, so no Box key is here. Running it again changes nothing: a folder
that is there is used, and a file whose name is there is left alone.
"""
import os

from .gateway import connector
from .inbox import Box

INBOX, LOG = "Can't Open", "Can't Open log"


def setup(box, paths, inbox_id=None, log_id=None):
    inbox_id, log_id = inbox_id or box.make_folder(0, INBOX), log_id or box.make_folder(0, LOG)
    have = {i["name"].lower() for i in box.list_folder(inbox_id)}
    for p in paths:
        name = os.path.basename(p)
        if name.lower() not in have:
            with open(p, "rb") as f:
                box.upload(inbox_id, name, f.read())
    found = {"BOX_INBOX_FOLDER": inbox_id, "BOX_LOG_FOLDER": log_id, "BOX_API": box.api}
    if box.upload_api:
        found["BOX_UPLOAD_API"] = box.upload_api
    return found


def main(paths):
    box = Box(connector("box"), os.environ.get("BOX_API") or "/2.0", os.environ.get("BOX_UPLOAD_API"))
    for k, v in setup(box, paths, os.environ.get("BOX_INBOX_FOLDER"), os.environ.get("BOX_LOG_FOLDER")).items():
        print(f"{k}={v}")
