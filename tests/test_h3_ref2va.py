"""Devil H3 Ref2VA Encode + LoRA: registration, LoRA skip, missing codec reader."""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

# sha256 of the upstream CodecOPSD files vendored byte-for-byte
# (Kiteretsu77/CodecOPSD main, comfyui/codecopsd_lib).
UPSTREAM_SHA256 = {
    "py/codecopsd/codecopsd_lib/codec_pruning/codec.py":
        "298ee9a18d784a2ed57d6ebf999e4c4f305bf7aeaa8555e13da13dfecd2816c0",
    "py/codecopsd/codecopsd_lib/configs/codec_pruning.yaml":
        "da7c1b02ebee4b82775469d4976949dae9057b8680b4c6c233e882d5ba8c4c77",
    "py/codecopsd/codecopsd_lib/configs/minimax_h3_ref2va.yaml":
        "3a241e3fd1d324e0163d639b5b1427b4cbb814d91e2bbeb533941bc9a6801852",
    "py/codecopsd/codecopsd_lib/configs/minimax_h3_image.yaml":
        "905f0c072fd426d461f2710c28c7819776b423f28ab71fed4b689912b1c2234c",
}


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
        def refuse_spec(name):
            if name == "codecopsd_codec":
                return None
            raise AssertionError(name)

        with patch.object(h3.importlib.util, "find_spec", refuse_spec), patch.object(h3.sys, "platform", "linux"):
            message = h3.codec_reader_problem()
            self.assertIn("codecopsd-codec", message)
            self.assertIn("not installed", message)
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
        self.assertIn("codecopsd-codec", str(caught.exception))
        self.assertIn("not installed", str(caught.exception))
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

    def test_upstream_codec_and_yaml_hashes(self):
        for relative, expected in UPSTREAM_SHA256.items():
            path = ROOT / relative
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, expected, relative)
        text = (ROOT / "py" / "codecopsd" / "ref2va_nodes.py").read_text(encoding="utf-8")
        self.assertNotIn("save_video", text)
        self.assertNotIn("FastSaveVideo", text)
        notice = (ROOT / "py" / "codecopsd" / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("2611.31184", notice)
        self.assertIn("Wang", notice)
        self.assertIn("Blackburn-Matzen", notice)
        self.assertIn("research use only", notice.lower())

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
        name = "devil_nodes_pack_under_test"
        spec = importlib.util.spec_from_file_location(
            name,
            ROOT / "__init__.py",
            submodule_search_locations=[str(ROOT)],
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        self.assertIn("WorkflowHelper", module.NODE_CLASS_MAPPINGS)
        self.assertIn("WorkflowNote", module.NODE_CLASS_MAPPINGS)
        self.assertTrue(asyncio.iscoroutinefunction(module.comfy_entrypoint))
        loaded = [key for key in sys.modules if "codecopsd_lib" in key or key == "codecopsd_codec"]
        self.assertEqual(loaded, [])
        text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("h3_ref2va", text)


if __name__ == "__main__":
    unittest.main()
