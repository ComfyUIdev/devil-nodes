"""Python-side nodes for the Devil Nodes pack.

Each module exports ``NODE_CLASS_MAPPINGS`` and ``NODE_DISPLAY_NAME_MAPPINGS``.
The pack entry point merges those dicts. Frontend-only nodes, such as
Favorite, export empty mappings and register themselves from ``web/``.
Workflow Helper registers a real node plus the download routes.
Devil H3 Ref2VA Encode + LoRA is a V3 ``io.ComfyNode``. The pack entry
adds that class to the same mappings under its schema node id. Loading
this package does not import the codec reader.
Devil MAGI-2 Preview Sampler, Devil MAGI-2 Resolution Selector, and the
Devil MAGI-2 Video RefMod nodes are classic nodes registered the same way.
"""
