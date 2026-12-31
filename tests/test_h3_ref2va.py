"""Devil H3 Ref2VA Encode + LoRA: registration, LoRA skip, missing codec reader."""

from __future__ import annotations

import asyncio
import builtins
import importlib.util
import io
import json
import re
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

# Values from the CodecOPSD YAML files (yaml.safe_load), frozen after the
# files were converted to dicts.
CODEC_PRUNING = {
    "token_px": 32,
    "min_kept_tokens": 1,
    "encode": {
        "fps": 16,
        "pix_fmt": "yuv444p",
        "x264_params": "scenecut=0:bframes=0:ref=1:aq-mode=0",
        "threads": "one per two 16-px macroblock rows",
    },
    "decide": {
        "motion_scale": "sqrt(H * W / (480 * 640))",
        "residual_scale": "sqrt(s0 / max(s0, min(H, W)))",
    },
    "kinds": {
        "video": {
            "preset": "ultrafast",
            "crf": 33,
            "gop": 250,
            "motion_px": 5.0,
            "residual": 1.0,
            "residual_short_side": None,
        },
        "image": {
            "preset": "superfast",
            "crf": 35,
            "gop": 1,
            "motion_px": 4.0,
            "residual": 1.5,
            "residual_short_side": 1024,
        },
    },
    "conditions": {
        "motion_track": {"motion_px": 1.0, "residual": 0.5},
        "bbox": {"motion_px": 1.0, "residual": 0.1},
        "degradation": {"preset": "veryfast"},
    },
    "priority_drop": {"lam": 1.0, "video_default": 0.7, "select": "max"},
    "vlm_drop": {"picture_threshold_scale": 0.25},
}
LINUX_X86_64_INSTALL = (
    "pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.0/"
    "codecopsd_codec-0.1.0-cp310-abi3-linux_x86_64.whl"
)


class _Rec:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.id = args[0] if args else kwargs.get("id")


def _socket(type_name):
    class Socket:
        @staticmethod
        def Input(*args, **kwargs):
            rec = _Rec(*args, **kwargs)
            rec.socket = type_name
            return rec

        @staticmethod
        def Output(*args, **kwargs):
            rec = _Rec(*args, **kwargs)
            rec.socket = type_name
            return rec

    return Socket


def _install_comfy_api():
    class Schema:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class NodeOutput:
        def __init__(self, *args, **kwargs):
            self.args = args

    class Autogrow:
        class TemplatePrefix:
            def __init__(self, input, prefix, min, max):
                self.input = input
                self.prefix = prefix
                self.min = min
                self.max = max

        @staticmethod
        def Input(*args, **kwargs):
            rec = _Rec(*args, **kwargs)
            rec.socket = "AUTOGROW"
            return rec

    class MultiType:
        @staticmethod
        def Input(*args, **kwargs):
            rec = _Rec(*args, **kwargs)
            rec.socket = "MULTI"
            return rec

    io = types.SimpleNamespace(
        Schema=Schema,
        ComfyNode=type("ComfyNode", (), {}),
        NodeOutput=NodeOutput,
        Autogrow=Autogrow,
        MultiType=MultiType,
        Model=_socket("MODEL"),
        Clip=_socket("CLIP"),
        Vae=_socket("VAE"),
        String=_socket("STRING"),
        Int=_socket("INT"),
        Float=_socket("FLOAT"),
        Boolean=_socket("BOOLEAN"),
        Combo=_socket("COMBO"),
        Image=_socket("IMAGE"),
        Audio=_socket("AUDIO"),
        Video=_socket("VIDEO"),
        Conditioning=_socket("CONDITIONING"),
        Latent=_socket("LATENT"),
    )
    latest = types.ModuleType("comfy_api.latest")
    latest.io = io
    latest.ComfyExtension = type("ComfyExtension", (), {})
    api = types.ModuleType("comfy_api")
    api.latest = latest
    sys.modules["comfy_api"] = api
    sys.modules["comfy_api.latest"] = latest


def _load_h3():
    _install_comfy_api()
    spec = importlib.util.spec_from_file_location("devil_h3_ref2va", ROOT / "py" / "h3_ref2va.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["devil_h3_ref2va"] = module
    spec.loader.exec_module(module)
    return module


h3 = _load_h3()


def _load_pack(name):
    """Import the pack the way ComfyUI does: exec the package ``__init__.py``."""
    spec = importlib.util.spec_from_file_location(
        name,
        ROOT / "__init__.py",
        submodule_search_locations=[str(ROOT)],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _register_like_comfyui(module):
    """Stub of ComfyUI ``nodes.py`` ``load_custom_node`` (master).

    The mappings branch returns before the entry-point branch, matching
    ``if NODE_CLASS_MAPPINGS ... elif comfy_entrypoint``.
    """
    classes = {}
    display = {}
    if hasattr(module, "NODE_CLASS_MAPPINGS") and getattr(module, "NODE_CLASS_MAPPINGS") is not None:
        for name, node_cls in module.NODE_CLASS_MAPPINGS.items():
            classes[name] = node_cls
        if (
            hasattr(module, "NODE_DISPLAY_NAME_MAPPINGS")
            and getattr(module, "NODE_DISPLAY_NAME_MAPPINGS") is not None
        ):
            for name, display_name in module.NODE_DISPLAY_NAME_MAPPINGS.items():
                display[name] = display_name
        return "NODE_CLASS_MAPPINGS", classes, display
    elif hasattr(module, "comfy_entrypoint"):
        return "comfy_entrypoint", classes, display
    return "skipped", classes, display


class _Result:
    def __init__(self, *args):
        self.args = args


class _Lora:
    def __init__(self, calls):
        self.calls = calls

    def execute(self, model, lora_name, strength=1.0, sage_attention=False):
        self.calls.append(("lora", model, lora_name, strength, sage_attention))
        return _Result("patched-model")


class _Encode:
    def __init__(self, calls):
        self.calls = calls

    def execute(self, *args):
        self.calls.append(("encode", args))
        return _Result("positive", "latent")


def _run(module, calls, **overrides):
    kwargs = {
        "model": "base-model",
        "clip": "clip",
        "prompt": "prompt",
        "width": 864,
        "height": 480,
        "length": 124,
        "codec_pruning": "off",
        "lora_name": "None",
    }
    kwargs.update(overrides)
    lora = _Lora(calls)
    encode = _Encode(calls)
    with patch.object(module, "_classes", return_value=(lora, encode)):
        return module.DevilH3Ref2VAEncodeLoRA.execute(**kwargs)


class H3NodeTests(unittest.TestCase):
    def test_registration_id_category_and_sockets(self):
        folders = types.ModuleType("folder_paths")
        folders.get_filename_list = lambda kind: ["other.safetensors", h3.DEFAULT_LORA]
        comfy_nodes = types.ModuleType("nodes")
        comfy_nodes.MAX_RESOLUTION = 8192
        with patch.dict(sys.modules, {"folder_paths": folders, "nodes": comfy_nodes}):
            schema = h3.DevilH3Ref2VAEncodeLoRA.define_schema()
        self.assertEqual(schema.node_id, "DevilH3Ref2VAEncodeLoRA")
        self.assertEqual(schema.display_name, "Devil H3 Ref2VA Encode + LoRA (CodecOPSD)")
        self.assertEqual(schema.category, "Devil Nodes/H3")
        self.assertNotEqual(schema.node_id, "CodecOPSDRef2VAEncode")
        self.assertNotEqual(schema.node_id, "CodecOPSDLoRA")
        ids = [item.id for item in schema.inputs]
        self.assertEqual(
            ids,
            [
                "model",
                "clip",
                "vae",
                "audio_vae",
                "prompt",
                "width",
                "height",
                "length",
                "codec_pruning",
                "drop_rate",
                "vlm_drop",
                "picture_size",
                "video_size",
                "vlm_precision",
                "ref_images",
                "ref_videos",
                "ref_video_audios",
                "ref_audios",
                "lora_name",
                "strength",
                "sage_attention",
            ],
        )
        lora = schema.inputs[-3]
        self.assertEqual(lora.kwargs["options"][0], "None")
        self.assertIn(h3.DEFAULT_LORA, lora.kwargs["options"])
        self.assertEqual(lora.kwargs["default"], h3.DEFAULT_LORA)
        strength = schema.inputs[-2]
        self.assertEqual(strength.kwargs["default"], 1.0)
        self.assertEqual(strength.kwargs["min"], 0.0)
        self.assertEqual(strength.kwargs["max"], 2.0)
        self.assertEqual(schema.outputs[0].kwargs["display_name"], "MODEL")
        self.assertEqual(schema.outputs[0].socket, "MODEL")
        self.assertEqual(schema.outputs[1].kwargs["display_name"], "positive")
        self.assertEqual(schema.outputs[1].socket, "CONDITIONING")
        self.assertEqual(schema.outputs[2].socket, "LATENT")
        extension = asyncio.run(h3.comfy_entrypoint())
        listed = asyncio.run(extension.get_node_list())
        self.assertEqual(listed, [h3.DevilH3Ref2VAEncodeLoRA])

    def test_none_lora_skips_patching_and_returns_the_model(self):
        calls = []
        for name in (None, "", "None"):
            calls.clear()
            out = _run(h3, calls, lora_name=name)
            self.assertEqual([item[0] for item in calls], ["encode"])
            self.assertEqual(out.args, ("base-model", "positive", "latent"))

    def test_lora_runs_before_encode_and_the_patched_model_is_returned(self):
        calls = []
        out = _run(
            h3,
            calls,
            lora_name=h3.DEFAULT_LORA,
            strength=0.25,
            sage_attention=True,
        )
        self.assertEqual([item[0] for item in calls], ["lora", "encode"])
        self.assertEqual(calls[0][1:], ("base-model", h3.DEFAULT_LORA, 0.25, True))
        self.assertEqual(out.args[0], "patched-model")
        self.assertEqual(out.args[1:], ("positive", "latent"))
        calls.clear()
        _run(h3, calls, lora_name=h3.DEFAULT_LORA, strength=0)
        self.assertEqual(calls[0][0], "lora")
        self.assertEqual(calls[0][3], 0)

    def test_missing_codec_reader_raises_before_the_vendored_stack_loads(self):
        real_import = builtins.__import__

        def refuse_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "codecopsd_codec":
                raise ImportError("no wheel")
            return real_import(name, globals, locals, fromlist, level)

        with patch("builtins.__import__", refuse_import), patch.object(h3.sys, "platform", "linux"):
            message = h3.codec_reader_problem()
            self.assertIn("codecopsd-codec", message)
            self.assertIn("not installed", message)
            self.assertIn(LINUX_X86_64_INSTALL, message)
            self.assertIn("aarch64", message)
            self.assertIn("codecopsd_codec-0.1.0-cp310-abi3-linux_aarch64.whl", message)
            with patch.object(h3, "_classes", side_effect=AssertionError("vendored stack imported")):
                with self.assertRaises(RuntimeError) as caught:
                    h3.DevilH3Ref2VAEncodeLoRA.execute(
                        model="base-model",
                        clip="clip",
                        prompt="prompt",
                        width=864,
                        height=480,
                        length=124,
                        codec_pruning="default",
                        lora_name="None",
                        ref_images={"ref_image_1": object()},
                    )
        text = str(caught.exception)
        self.assertIn("codecopsd-codec", text)
        self.assertIn("not installed", text)
        self.assertIn(LINUX_X86_64_INSTALL, text)
        with patch.object(h3.sys, "platform", "darwin"):
            mac = h3.codec_reader_problem()
        self.assertIn("codecopsd-codec", mac)
        self.assertIn("macOS", mac)
        self.assertIn("not supported", mac)

    def test_pruning_off_does_not_ask_for_the_codec_reader(self):
        calls = []
        with patch.object(h3, "codec_reader_problem", side_effect=AssertionError("reader checked")):
            out = _run(
                h3,
                calls,
                codec_pruning="off",
                lora_name="None",
                ref_images={"ref_image_1": object()},
            )
        self.assertEqual(out.args[0], "base-model")
        self.assertEqual(calls[0][0], "encode")

    def test_config_dicts_match_the_released_yaml_values(self):
        spec = importlib.util.spec_from_file_location(
            "devil_codec_configs",
            ROOT / "py" / "codecopsd" / "codecopsd_lib" / "configs" / "__init__.py",
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.load("codec_pruning"), CODEC_PRUNING)
        ref = module.load("minimax_h3_ref2va")
        self.assertEqual(ref["fps"], 24)
        self.assertEqual(ref["vlm_video_fps"], 2.0)
        self.assertEqual(ref["references"]["picture_short_edge"], [1024, 2048])
        self.assertEqual(
            ref["references"]["video_tiers"],
            [[320, 184320], [480, 399360], [544, 522240], [576, 589824], [768, 1032192]],
        )
        self.assertEqual(ref["references"]["prune_kinds"], {"image": "image", "video": "video"})
        self.assertEqual(ref["references"]["video_drop"], 0.7)
        self.assertIs(ref["references"]["vlm_drop"], True)
        self.assertEqual(ref["references"]["noise_t"], 0.999)
        self.assertEqual(ref["audio"], "silent")
        self.assertEqual(ref["default_num_frames"], 124)
        image = module.load("minimax_h3_image")
        self.assertEqual(image["references"]["prune_kind"], "image")
        self.assertEqual(
            image["sigmas"],
            [1.0, 0.9675236940383911, 0.8875485062599182, 0.75, 0.5327739119529724, 0.23200887441635132, 0.0],
        )
        names = set(module.load.__code__.co_names)
        self.assertIn("_CONFIGS", names)
        self.assertNotIn("open", names)
        self.assertNotIn("files", names)
        self.assertNotIn("read_text", names)
        with self.assertRaises(ValueError):
            module.load("not_a_config")
        config_dir = ROOT / "py" / "codecopsd" / "codecopsd_lib" / "configs"
        self.assertEqual(list(config_dir.glob("*.yaml")), [])
        self.assertEqual(list(config_dir.glob("*.yml")), [])

    def test_upstream_notice_and_node_split(self):
        text = (ROOT / "py" / "codecopsd" / "ref2va_nodes.py").read_text(encoding="utf-8")
        self.assertNotIn("save_video", text)
        self.assertNotIn("FastSaveVideo", text)
        notice = (ROOT / "py" / "codecopsd" / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("2611.31184", notice)
        self.assertIn("Wang", notice)
        self.assertIn("Blackburn-Matzen", notice)
        self.assertIn("research use only", notice.lower())
        self.assertIn("PyAV", notice)
        self.assertIn("comfyuidev.com in 2026", notice)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(LINUX_X86_64_INSTALL, readme)
        self.assertIn("linux_aarch64", readme)
        project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = "1.5.1"', project)
        self.assertNotIn("codecopsd-codec @", project)
        self.assertNotIn("pyyaml", project.lower())
        self.assertIn('"av"', project)

    def test_codecopsd_sources_omit_flagged_calls(self):
        forbidden = ("subprocess", "os.system", "os.popen", "importlib", "os.environ", "getenv", "eval(", "exec(")
        hits = []
        root = ROOT / "py" / "codecopsd"
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".md"} and path.name != "NOTICE":
                continue
            text = path.read_text(encoding="utf-8")
            for token in forbidden:
                if token in text:
                    hits.append(f"{path.relative_to(ROOT)} contains {token}")
        self.assertEqual(hits, [])
        wheels = set(re.findall(r"codecopsd_codec-0\.1\.0-cp310-abi3-[A-Za-z0-9_]+\.whl", (ROOT / "py" / "h3_ref2va.py").read_text()))
        codec = (ROOT / "py" / "codecopsd" / "codecopsd_lib" / "codec_pruning" / "codec.py").read_text(encoding="utf-8")
        self.assertEqual(wheels, set(re.findall(r"codecopsd_codec-0\.1\.0-cp310-abi3-[A-Za-z0-9_]+\.whl", codec)))

    def test_example_workflow_uses_the_merged_node_and_core_save_video(self):
        path = ROOT / "example_workflows" / "devil_h3_anime_karate_turbo4.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        types = {node["type"] for node in data["nodes"]}
        self.assertIn("DevilH3Ref2VAEncodeLoRA", types)
        self.assertIn("SaveVideo", types)
        self.assertNotIn("CodecOPSDLoRA", types)
        self.assertNotIn("CodecOPSDRef2VAEncode", types)
        self.assertNotIn("FastSaveVideoCodecOPSD", types)
        allowed = {
            "DevilH3Ref2VAEncodeLoRA",
            "UNETLoader",
            "CLIPLoader",
            "VAELoader",
            "BasicGuider",
            "RandomNoise",
            "SamplerCustomAdvanced",
            "VAEDecode",
            "VAEDecodeAudio",
            "CreateVideo",
            "SaveVideo",
            "LoadVideo",
            "LoraLoaderModelOnly",
            "MiniMaxH3SigmaShift",
            "KSamplerSelect",
            "BasicScheduler",
            "LoadImage",
        }
        self.assertTrue(types <= allowed)
        devil = next(node for node in data["nodes"] if node["type"] == "DevilH3Ref2VAEncodeLoRA")
        self.assertEqual(devil["inputs"][0]["name"], "model")
        self.assertEqual(devil["outputs"][0]["name"], "MODEL")
        self.assertEqual(devil["outputs"][1]["name"], "positive")
        self.assertEqual(devil["outputs"][2]["name"], "LATENT")
        self.assertEqual(devil["widgets_values_named"]["lora_name"], h3.DEFAULT_LORA)
        links = {link[0]: link for link in data["links"]}
        self.assertEqual(links[22][3:5], [devil["id"], 0])
        self.assertEqual(links[20][1:3], [devil["id"], 0])
        self.assertEqual(links[6][1:3], [devil["id"], 1])
        self.assertEqual(links[11][1:3], [devil["id"], 2])

    def test_pack_import_does_not_load_the_codec_reader(self):
        module = _load_pack("devil_nodes_pack_under_test")
        self.assertIn("WorkflowHelper", module.NODE_CLASS_MAPPINGS)
        self.assertIn("WorkflowNote", module.NODE_CLASS_MAPPINGS)
        self.assertIn("DevilH3Ref2VAEncodeLoRA", module.NODE_CLASS_MAPPINGS)
        self.assertFalse(hasattr(module, "comfy_entrypoint"))
        loaded = [key for key in sys.modules if "codecopsd_lib" in key or key == "codecopsd_codec"]
        self.assertEqual(loaded, [])
        text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("h3_ref2va", text)
        self.assertNotIn("def comfy_entrypoint", text)

    def test_comfy_load_registers_ref2va_with_the_other_nodes(self):
        """ComfyUI load_custom_node uses mappings and never reaches the entry point."""
        module = _load_pack("devil_nodes_comfy_load")
        branch, classes, display = _register_like_comfyui(module)
        self.assertEqual(branch, "NODE_CLASS_MAPPINGS")
        self.assertEqual(
            set(classes),
            {
                "WorkflowHelper",
                "WorkflowNote",
                "WorkflowNoteTile",
                "DevilH3Ref2VAEncodeLoRA",
                "DevilMAGI2PreviewSampler",
                "DevilMAGI2ResolutionSelector",
                "DevilMAGI2VideoRefModCreate",
                "DevilMAGI2VideoRefModLoad",
                "DevilMAGI2VideoRefModApply",
                "DevilMAGI2ReferenceControl",
            },
        )
        # Favorite is a frontend node. A Python class under that id would hide it.
        self.assertNotIn("Favorite", classes)
        self.assertEqual(display["WorkflowHelper"], "Workflow Helper")
        self.assertEqual(display["WorkflowNote"], "Workflow Note")
        self.assertEqual(display["WorkflowNoteTile"], "Workflow Note Tile")
        folders = types.ModuleType("folder_paths")
        folders.get_filename_list = lambda kind: []
        comfy_nodes = types.ModuleType("nodes")
        comfy_nodes.MAX_RESOLUTION = 8192
        with patch.dict(sys.modules, {"folder_paths": folders, "nodes": comfy_nodes}):
            schema = classes["DevilH3Ref2VAEncodeLoRA"].define_schema()
        self.assertEqual(schema.node_id, "DevilH3Ref2VAEncodeLoRA")
        self.assertEqual(display["DevilH3Ref2VAEncodeLoRA"], schema.display_name)
        self.assertEqual(schema.display_name, "Devil H3 Ref2VA Encode + LoRA (CodecOPSD)")
        self.assertIs(classes["DevilH3Ref2VAEncodeLoRA"], module.NODE_CLASS_MAPPINGS["DevilH3Ref2VAEncodeLoRA"])
        loaded = [key for key in sys.modules if "codecopsd_lib" in key or key == "codecopsd_codec"]
        self.assertEqual(loaded, [])

    def test_ref2va_import_failure_keeps_the_other_nodes(self):
        real_import = builtins.__import__

        def refuse(name, globals=None, locals=None, fromlist=(), level=0):
            if name == "py.h3_ref2va" or name.endswith(".h3_ref2va"):
                raise ImportError("codecopsd_codec is not installed")
            return real_import(name, globals, locals, fromlist, level)

        buffer = io.StringIO()
        with patch("builtins.__import__", refuse):
            with patch("sys.stdout", buffer):
                module = _load_pack("devil_nodes_ref2va_import_fails")
        self.assertEqual(
            set(module.NODE_CLASS_MAPPINGS),
            {
                "WorkflowHelper",
                "WorkflowNote",
                "WorkflowNoteTile",
                "DevilMAGI2PreviewSampler",
                "DevilMAGI2ResolutionSelector",
                "DevilMAGI2VideoRefModCreate",
                "DevilMAGI2VideoRefModLoad",
                "DevilMAGI2VideoRefModApply",
                "DevilMAGI2ReferenceControl",
            },
        )
        self.assertNotIn("DevilH3Ref2VAEncodeLoRA", module.NODE_CLASS_MAPPINGS)
        self.assertEqual(module.NODE_DISPLAY_NAME_MAPPINGS["WorkflowHelper"], "Workflow Helper")
        ref2va_lines = [line for line in buffer.getvalue().splitlines() if "Ref2VA" in line]
        self.assertEqual(ref2va_lines, [
            "[devil-nodes] Devil H3 Ref2VA Encode + LoRA was not registered: codecopsd_codec is not installed",
        ])


if __name__ == "__main__":
    unittest.main()
