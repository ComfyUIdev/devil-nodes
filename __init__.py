"""Devil Nodes — ComfyUI custom nodes by ComfyUIdev.

Add a node by dropping a module in ``py/`` that exports
``NODE_CLASS_MAPPINGS`` and ``NODE_DISPLAY_NAME_MAPPINGS``, then merging
it here. Frontend scripts go in ``web/`` and load because of
``WEB_DIRECTORY``.

Every node registers through those mappings. ComfyUI's loader
(``nodes.py`` ``load_custom_node``) takes that dict and does not call a
V3 entry point when the dict is present. A V3 ``io.ComfyNode`` is a valid
value: the key is the schema node id, and ``server.node_info`` reads the
menu title from the schema.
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

# Devil H3 is a V3 io.ComfyNode. It joins the same dict so ComfyUI lists it
# with Favorite, Workflow Helper, and Workflow Note. The import stays after
# those merges: a missing codec reader, or any other Ref2VA import error,
# must not drop the nodes above. The codec reader itself is imported only
# when a run needs codec pruning (see py/h3_ref2va.py).
try:
    from .py.h3_ref2va import DISPLAY_NAME as _H3_DISPLAY_NAME
    from .py.h3_ref2va import NODE_ID as _H3_NODE_ID
    from .py.h3_ref2va import DevilH3Ref2VAEncodeLoRA as _H3_NODE
except Exception as exc:
    print(f"[devil-nodes] Devil H3 Ref2VA Encode + LoRA was not registered: {exc}", flush=True)
else:
    NODE_CLASS_MAPPINGS[_H3_NODE_ID] = _H3_NODE
    NODE_DISPLAY_NAME_MAPPINGS[_H3_NODE_ID] = _H3_DISPLAY_NAME
    print("[devil-nodes] Devil H3 Ref2VA Encode + LoRA ready", flush=True)

# Devil MAGI-2 Preview Sampler is a classic node. It joins the same dict.
# The import stays after the merges above so a failure here cannot drop
# Favorite, Workflow Helper, Workflow Note, or the H3 node.
try:
    from .py.magi2_preview import DISPLAY_NAME as _MAGI2_DISPLAY_NAME
    from .py.magi2_preview import NODE_ID as _MAGI2_NODE_ID
    from .py.magi2_preview import DevilMAGI2PreviewSampler as _MAGI2_NODE
except Exception as exc:
    print(f"[devil-nodes] Devil MAGI-2 Preview Sampler was not registered: {exc}", flush=True)
else:
    NODE_CLASS_MAPPINGS[_MAGI2_NODE_ID] = _MAGI2_NODE
    NODE_DISPLAY_NAME_MAPPINGS[_MAGI2_NODE_ID] = _MAGI2_DISPLAY_NAME
    print("[devil-nodes] Devil MAGI-2 Preview Sampler ready", flush=True)

# Devil MAGI-2 Resolution Selector is a classic node. It joins the same dict.
# The import stays after the preview sampler so a failure here cannot drop
# Favorite, Workflow Helper, Workflow Note, the H3 node, or the preview sampler.
try:
    from .py.magi2_resolution import DISPLAY_NAME as _MAGI2_RES_DISPLAY_NAME
    from .py.magi2_resolution import NODE_ID as _MAGI2_RES_NODE_ID
    from .py.magi2_resolution import DevilMAGI2ResolutionSelector as _MAGI2_RES_NODE
except Exception as exc:
    print(f"[devil-nodes] Devil MAGI-2 Resolution Selector was not registered: {exc}", flush=True)
else:
    NODE_CLASS_MAPPINGS[_MAGI2_RES_NODE_ID] = _MAGI2_RES_NODE
    NODE_DISPLAY_NAME_MAPPINGS[_MAGI2_RES_NODE_ID] = _MAGI2_RES_DISPLAY_NAME
    print("[devil-nodes] Devil MAGI-2 Resolution Selector ready", flush=True)

# Devil MAGI-2 Video RefMods are classic nodes. They join the same dict.
# The MAGI-2-ComfyUI pack is looked up only when a RefMod node runs, so a
# missing pack cannot drop Favorite, Workflow Helper, Workflow Note, the H3
# node, the preview sampler, or the resolution selector.
try:
    from .py.magi2_video_refmod import NODE_CLASS_MAPPINGS as _MAGI2_REFMOD_CLASS_MAPPINGS
    from .py.magi2_video_refmod import NODE_DISPLAY_NAME_MAPPINGS as _MAGI2_REFMOD_DISPLAY_NAME_MAPPINGS
except Exception as exc:
    print(f"[devil-nodes] Devil MAGI-2 Video RefMods were not registered: {exc}", flush=True)
else:
    NODE_CLASS_MAPPINGS.update(_MAGI2_REFMOD_CLASS_MAPPINGS)
    NODE_DISPLAY_NAME_MAPPINGS.update(_MAGI2_REFMOD_DISPLAY_NAME_MAPPINGS)
    print("[devil-nodes] Devil MAGI-2 Video RefMods ready", flush=True)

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


__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "WEB_DIRECTORY",
]
