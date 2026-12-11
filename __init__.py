"""Devil Nodes — ComfyUI custom nodes by ComfyUIdev.

Add a node by dropping a module in ``py/`` that exports
``NODE_CLASS_MAPPINGS`` and ``NODE_DISPLAY_NAME_MAPPINGS``, then merging
it here. Frontend scripts go in ``web/`` and load because of
``WEB_DIRECTORY``.
"""

from .py.favorite import NODE_CLASS_MAPPINGS as _FAVORITE_CLASS_MAPPINGS
from .py.favorite import NODE_DISPLAY_NAME_MAPPINGS as _FAVORITE_DISPLAY_NAME_MAPPINGS
from .py.workflow_helper import NODE_CLASS_MAPPINGS as _HELPER_CLASS_MAPPINGS
from .py.workflow_helper import NODE_DISPLAY_NAME_MAPPINGS as _HELPER_DISPLAY_NAME_MAPPINGS
from .py.workflow_note import NODE_CLASS_MAPPINGS as _NOTE_CLASS_MAPPINGS
from .py.workflow_note import NODE_DISPLAY_NAME_MAPPINGS as _NOTE_DISPLAY_NAME_MAPPINGS
from .py.workflow_note import setup_routes as setup_note_routes

NODE_CLASS_MAPPINGS = {}
NODE_CLASS_MAPPINGS.update(_FAVORITE_CLASS_MAPPINGS)
NODE_CLASS_MAPPINGS.update(_HELPER_CLASS_MAPPINGS)
NODE_CLASS_MAPPINGS.update(_NOTE_CLASS_MAPPINGS)

NODE_DISPLAY_NAME_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS.update(_FAVORITE_DISPLAY_NAME_MAPPINGS)
NODE_DISPLAY_NAME_MAPPINGS.update(_HELPER_DISPLAY_NAME_MAPPINGS)
NODE_DISPLAY_NAME_MAPPINGS.update(_NOTE_DISPLAY_NAME_MAPPINGS)

# Every .js file under this directory is served to the ComfyUI frontend.
WEB_DIRECTORY = "./web"

try:
    from .py.helper_download import setup_routes

    setup_routes()
except Exception as exc:
    # Favorite still loads when the download routes cannot register
    # (for example while this file is imported outside ComfyUI).
    print(f"[devil-nodes] Workflow Helper downloads were not registered: {exc}")

try:
    setup_note_routes()
except Exception as exc:
    print(f"[devil-nodes] Workflow Note paths were not registered: {exc}")


async def comfy_entrypoint():
    """V3 nodes. Favorite, Workflow Helper, and Workflow Note stay on the classic mappings."""
    from .py.h3_ref2va import comfy_entrypoint as h3_entrypoint

    return await h3_entrypoint()


__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "WEB_DIRECTORY",
    "comfy_entrypoint",
]
