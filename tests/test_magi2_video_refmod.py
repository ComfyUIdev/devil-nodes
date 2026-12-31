"""Devil MAGI-2 Video RefMods: registration, roundtrip, blend, merge, limits, drop/trim."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


refmod = load("devil_magi2_video_refmod", "py/magi2_video_refmod.py")


def _load_pack(name):
    spec = importlib.util.spec_from_file_location(
        name,
        ROOT / "__init__.py",
        submodule_search_locations=[str(ROOT)],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _install_h3_stubs():
    if "comfy_api.latest" in sys.modules:
        return

    class Schema:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class NodeOutput:
        def __init__(self, *args, **kwargs):
            self.args = args

    def _socket(type_name):
        class Socket:
            @staticmethod
            def Input(*args, **kwargs):
                rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket=type_name)
                rec.id = args[0] if args else kwargs.get("id")
                return rec

            @staticmethod
            def Output(*args, **kwargs):
                rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket=type_name)
                return rec

        return Socket

    class Autogrow:
        class TemplatePrefix:
            def __init__(self, input, prefix, min, max):
                self.input = input
                self.prefix = prefix
                self.min = min
                self.max = max

        @staticmethod
        def Input(*args, **kwargs):
            rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket="AUTOGROW")
            rec.id = args[0] if args else kwargs.get("id")
            return rec

    class MultiType:
        @staticmethod
        def Input(*args, **kwargs):
            rec = types.SimpleNamespace(args=args, kwargs=kwargs, socket="MULTI")
            rec.id = args[0] if args else kwargs.get("id")
            return rec

    io_ns = types.SimpleNamespace(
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
    latest.io = io_ns
    latest.ComfyExtension = type("ComfyExtension", (), {})
    api = types.ModuleType("comfy_api")
    api.latest = latest
    sys.modules["comfy_api"] = api
    sys.modules["comfy_api.latest"] = latest


class FakeVideo:
    def __init__(self, frames, fps=12.5, audio=None, source="clip.mp4"):
        self._frames = frames
        self._fps = fps
        self._audio = audio
        self._source = source

    def get_components(self):
        return types.SimpleNamespace(images=self._frames, frame_rate=self._fps, audio=self._audio)

    def get_stream_source(self):
        return self._source


class FakeMedia:
    FUNCTION = "build"
    CATEGORY = "MAGI-2"

    def build(
        self,
        prev_refs=None,
        image=None,
        image_2=None,
        image_3=None,
        image_4=None,
        video=None,
        audio=None,
        image_path="",
        video_path="",
        audio_path="",
        include_video_audio=True,
    ):
        groups = list(prev_refs["groups"]) if prev_refs is not None else []
        if video_path:
            group = {"video_path": str(video_path)}
            if audio is not None:
                group["audio_path"] = "paired.wav"
            elif include_video_audio:
                group["audio_path"] = str(video_path)
            groups.append(group)
        elif video is not None:
            groups.append({"video_path": "inline.mp4"})
        if not groups:
            raise ValueError("Provide at least one reference image, video, or audio.")
        return ({"groups": groups},)


class FakeEncode:
    FUNCTION = "encode"
    CATEGORY = "MAGI-2"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "references": ("MAGI2_REF_SPEC",),
                "vae": (["Wan2.2_VAE.pth"],),
                "audio_decoder": (["ear_vae"],),
            }
        }

    def encode(self, references, vae, audio_decoder, audio_stats_override=""):
        images, videos, audios, parents = [], [], [], []
        for group in references["groups"]:
            if "image_path" in group:
                images.append(torch.zeros(48, 1, 2, 2))
            elif "video_path" in group:
                videos.append(torch.linspace(0, 1, 48 * 3 * 4 * 6).reshape(48, 3, 4, 6))
            if "audio_path" in group:
                audios.append(torch.ones(10, 64) * (len(audios) + 1))
                parents.append(len(videos) - 1 if "video_path" in group else -1)
        return (
            {
                "ref_images": images,
                "ref_videos": videos,
                "ref_audios": audios,
                "audio_parents": parents,
                "groups": list(references["groups"]),
            },
        )


class BrokenEncode(FakeEncode):
    def encode(self, references, vae, audio_decoder, audio_stats_override=""):
        return ({"unexpected": True},)


def _frames(seconds=2.4, fps=12.5, height=64, width=96):
    count = max(1, int(round(seconds * fps)))
    frames = torch.zeros(count, height, width, 3)
    frames[..., 0] = 0.8
    frames[..., 1] = torch.linspace(0, 1, count).view(count, 1, 1)
    return frames


def _latent(seed=0, frames=5, height=4, width=6):
    gen = torch.Generator().manual_seed(seed)
    return torch.randn(48, frames, height, width, generator=gen)


def _audio(seed=1, frames=12):
    gen = torch.Generator().manual_seed(seed)
    return torch.randn(frames, 64, generator=gen)


class Magi2VideoRefModTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.models = Path(self.tmp.name) / "models"
        self.models.mkdir()
        self.input_dir = Path(self.tmp.name) / "input"
        self.output_dir = Path(self.tmp.name) / "output"
        self.input_dir.mkdir()
        self.output_dir.mkdir()
        folders = types.SimpleNamespace(
            models_dir=str(self.models),
            folder_names_and_paths={},
            get_input_directory=lambda: str(self.input_dir),
            get_output_directory=lambda: str(self.output_dir),
            get_temp_directory=lambda: str(Path(self.tmp.name) / "temp"),
            get_filename_list=lambda kind: sorted(
                path.name for path in (self.models / refmod.FOLDER_NAME).glob("*.safetensors")
            )
            if kind == refmod.FOLDER_NAME
            else [],
            get_full_path=lambda kind, name: str(self.models / refmod.FOLDER_NAME / name)
            if kind == refmod.FOLDER_NAME
            else None,
        )
        self.folders = folders
        self.mappings = {
            refmod.MEDIA_NODE_ID: FakeMedia,
            refmod.ENCODE_NODE_ID: FakeEncode,
        }
        refmod.set_test_hooks(folder_paths=folders, node_mappings=self.mappings, models_dir=self.models)
        refmod.register_refmod_folder()

    def tearDown(self):
        refmod.reset_test_hooks()
        self.tmp.cleanup()

    def test_module_ids_category_and_display_names(self):
        expected = {
            refmod.NODE_CREATE_ID: (refmod.DISPLAY_CREATE, refmod.DevilMAGI2VideoRefModCreate),
            refmod.NODE_LOAD_ID: (refmod.DISPLAY_LOAD, refmod.DevilMAGI2VideoRefModLoad),
            refmod.NODE_APPLY_ID: (refmod.DISPLAY_APPLY, refmod.DevilMAGI2VideoRefModApply),
            refmod.NODE_CONTROL_ID: (refmod.DISPLAY_CONTROL, refmod.DevilMAGI2ReferenceControl),
        }
        self.assertEqual(set(refmod.NODE_CLASS_MAPPINGS), set(expected))
        for node_id, (display, cls) in expected.items():
            self.assertIs(refmod.NODE_CLASS_MAPPINGS[node_id], cls)
            self.assertEqual(refmod.NODE_DISPLAY_NAME_MAPPINGS[node_id], display)
            self.assertEqual(cls.CATEGORY, "Devil Nodes/MAGI-2")
        create = refmod.DevilMAGI2VideoRefModCreate
        spec = create.INPUT_TYPES()
        self.assertEqual(spec["required"]["video"][0], "VIDEO")
        self.assertEqual(spec["required"]["size"][0], refmod.SIZE_CHOICES)
        self.assertEqual(spec["required"]["size"][0][0], refmod.SIZE_FULL)
        self.assertEqual(spec["required"]["size"][1]["default"], refmod.SIZE_FULL)
        self.assertIn("aspect ratio is preserved", spec["required"]["size"][1]["tooltip"])
        self.assertEqual(create.RETURN_TYPES, (refmod.TYPE_REFMOD, "STRING"))
        self.assertEqual(create.RETURN_NAMES, ("refmod", "label"))
        self.assertTrue(create.OUTPUT_NODE)
        load_spec = refmod.DevilMAGI2VideoRefModLoad.INPUT_TYPES()["required"]
        self.assertEqual(load_spec["refmod_1"][0][0], "None")
        self.assertEqual(load_spec["strength_4"][1]["max"], 1.0)
        self.assertEqual(refmod.DevilMAGI2VideoRefModLoad.RETURN_TYPES, (refmod.TYPE_REFMODS,))
        apply_spec = refmod.DevilMAGI2VideoRefModApply.INPUT_TYPES()
        self.assertEqual(apply_spec["required"]["refmods"][0], refmod.TYPE_REFMODS)
        self.assertEqual(
            refmod.DevilMAGI2VideoRefModApply.RETURN_TYPES,
            (refmod.TYPE_SPEC, refmod.TYPE_LATENTS, "STRING", "STRING"),
        )
        control = refmod.DevilMAGI2ReferenceControl
        self.assertIn("EXPERIMENTAL", control.DESCRIPTION)
        self.assertIn("causal", control.DESCRIPTION)
        control_spec = control.INPUT_TYPES()
        self.assertEqual(control_spec["required"]["ref_latents"][0], refmod.TYPE_LATENTS)
        self.assertIn("video_1_start", control_spec["optional"])
        self.assertIn("EXPERIMENTAL", control_spec["optional"]["video_1_start"][1]["tooltip"])

    def test_pack_registers_the_nodes_without_an_entrypoint(self):
        _install_h3_stubs()
        module = _load_pack("devil_nodes_magi2_refmod_pack")
        for node_id, display in (
            (refmod.NODE_CREATE_ID, refmod.DISPLAY_CREATE),
            (refmod.NODE_LOAD_ID, refmod.DISPLAY_LOAD),
            (refmod.NODE_APPLY_ID, refmod.DISPLAY_APPLY),
            (refmod.NODE_CONTROL_ID, refmod.DISPLAY_CONTROL),
        ):
            self.assertIn(node_id, module.NODE_CLASS_MAPPINGS)
            self.assertEqual(module.NODE_DISPLAY_NAME_MAPPINGS[node_id], display)
            self.assertEqual(module.NODE_CLASS_MAPPINGS[node_id].CATEGORY, "Devil Nodes/MAGI-2")
        self.assertFalse(hasattr(module, "comfy_entrypoint"))

    def test_pack_imports_without_alisson(self):
        _install_h3_stubs()
        saved = sys.modules.pop("nodes", None)
        try:
            module = _load_pack("devil_nodes_magi2_refmod_no_alisson")
            self.assertIn(refmod.NODE_CREATE_ID, module.NODE_CLASS_MAPPINGS)
            self.assertIn("DevilMAGI2PreviewSampler", module.NODE_CLASS_MAPPINGS)
        finally:
            if saved is not None:
                sys.modules["nodes"] = saved

    def test_missing_alisson_pack_raises_a_clear_error(self):
        refmod.set_test_hooks(folder_paths=self.folders, node_mappings={}, models_dir=self.models)
        video = FakeVideo(_frames())
        with self.assertRaises(refmod.Magi2RefModError) as caught:
            refmod.create_refmod(
                video, "hero", 0.0, 2.4, refmod.SIZE_FULL, False, "Wan2.2_VAE.pth", "ear_vae"
            )
        message = str(caught.exception)
        self.assertIn("MAGI-2-ComfyUI", message)
        self.assertIn(refmod.MEDIA_NODE_ID, message)

    def test_changed_encode_shape_raises_a_clear_error(self):
        self.mappings[refmod.ENCODE_NODE_ID] = BrokenEncode
        refmod.set_test_hooks(folder_paths=self.folders, node_mappings=self.mappings, models_dir=self.models)
        video = FakeVideo(_frames())
        with self.assertRaises(refmod.Magi2RefModError) as caught:
            refmod.create_refmod(
                video, "hero", 0.0, 2.4, refmod.SIZE_FULL, False, "Wan2.2_VAE.pth", "ear_vae"
            )
        self.assertIn("may have changed", str(caught.exception))

    def test_span_limits(self):
        with self.assertRaises(refmod.Magi2RefModError):
            refmod.validate_span(0.0, 1.5)
        with self.assertRaises(refmod.Magi2RefModError):
            refmod.validate_span(0.0, 31.0)
        start, end, span = refmod.validate_span(1.0, 4.0)
        self.assertEqual((start, end, span), (1.0, 4.0, 3.0))

    def test_save_and_load_roundtrip(self):
        video = FakeVideo(_frames(2.4), source="source-clip.mp4")
        created, label = refmod.DevilMAGI2VideoRefModCreate().create(
            video, "hero", 0.0, 2.4, refmod.SIZE_FULL, False, "Wan2.2_VAE.pth", "ear_vae"
        )
        self.assertIn("hero", label)
        path = self.models / refmod.FOLDER_NAME / "hero.safetensors"
        self.assertTrue(path.is_file())
        loaded = refmod.load_refmod_file(path)
        self.assertEqual(loaded["name"], "hero")
        self.assertEqual(loaded["source"], "source-clip.mp4")
        self.assertTrue(torch.equal(loaded["video_latent"], created["video_latent"]))
        self.assertEqual(loaded["mp4_bytes"], created["mp4_bytes"])
        self.assertGreater(len(loaded["mp4_bytes"]), 32)
        self.assertFalse(loaded["has_audio"])
        files = refmod.list_refmod_files()
        self.assertIn("hero.safetensors", files)
        picked = refmod.DevilMAGI2VideoRefModLoad().load(
            refmod_1="hero.safetensors",
            strength_1=0.4,
            refmod_2="None",
            strength_2=1.0,
            refmod_3="None",
            strength_3=1.0,
            refmod_4="None",
            strength_4=1.0,
        )[0]
        self.assertEqual(len(picked), 1)
        self.assertEqual(picked[0]["name"], "hero")
        self.assertAlmostEqual(picked[0]["strength"], 0.4)

    def test_strength_blend_math(self):
        latent = _latent(3)
        full = refmod.soften_video_latent(latent, 1.0)
        self.assertTrue(torch.equal(full, latent))
        soft = refmod.soften_video_latent(latent, 0.0)
        self.assertEqual(tuple(soft.shape), tuple(latent.shape))
        self.assertFalse(torch.equal(soft, latent))
        mid = refmod.soften_video_latent(latent, 0.25)
        expected = latent * 0.25 + soft * 0.75
        self.assertTrue(torch.allclose(mid, expected, atol=1e-5))

    def test_merge_preserves_incoming_refs(self):
        incoming_spec = {
            "groups": [
                {"image_path": "face.png"},
                {"video_path": "walk.mp4", "audio_path": "walk.mp4"},
                {"audio_path": "line.wav"},
            ]
        }
        incoming_latents = {
            "ref_images": [torch.ones(48, 1, 2, 2)],
            "ref_videos": [_latent(1)],
            "ref_audios": [_audio(1), _audio(2)],
            "audio_parents": [0, -1],
            "groups": incoming_spec["groups"],
        }
        item = {
            "name": "hero",
            "video_latent": _latent(9),
            "audio_latent": _audio(9),
            "mp4_bytes": b"fake-mp4-bytes-for-hero-clip",
            "duration": 3.0,
            "fps": 12.5,
            "size": refmod.SIZE_FULL,
            "source": "hero.mp4",
            "width": 96,
            "height": 64,
            "has_audio": True,
            "strength": 1.0,
            "path": "hero.safetensors",
        }
        spec, latents, labels, prompt = refmod.apply_refmods(
            [item], incoming_spec, incoming_latents, "the person from <hero> walks"
        )
        self.assertEqual(spec["groups"][0], {"image_path": "face.png"})
        self.assertEqual(spec["groups"][1]["video_path"], "walk.mp4")
        self.assertEqual(spec["groups"][2], {"audio_path": "line.wav"})
        self.assertEqual(len(spec["groups"]), 4)
        self.assertTrue(torch.equal(latents["ref_images"][0], incoming_latents["ref_images"][0]))
        self.assertTrue(torch.equal(latents["ref_videos"][0], incoming_latents["ref_videos"][0]))
        self.assertEqual(len(latents["ref_videos"]), 2)
        self.assertEqual(latents["audio_parents"][:2], [0, -1])
        self.assertEqual(latents["audio_parents"][-1], 1)
        self.assertIn("hero = video_2", labels)
        self.assertEqual(prompt, "the person from video_2 walks")

    def test_apply_enforces_video_count_and_duration(self):
        items = []
        for index in range(11):
            items.append(
                {
                    "name": f"clip{index}",
                    "video_latent": _latent(index),
                    "audio_latent": None,
                    "mp4_bytes": f"mp4-{index}".encode(),
                    "duration": 2.0,
                    "has_audio": False,
                    "strength": 1.0,
                }
            )
        with self.assertRaises(refmod.Magi2RefModError) as caught:
            refmod.apply_refmods(items)
        self.assertIn("at most 10", str(caught.exception))

        long_items = []
        for index in range(3):
            long_items.append(
                {
                    "name": f"long{index}",
                    "video_latent": _latent(index + 20),
                    "audio_latent": None,
                    "mp4_bytes": f"long-{index}".encode(),
                    "duration": 25.0,
                    "has_audio": False,
                    "strength": 1.0,
                }
            )
        with self.assertRaises(refmod.Magi2RefModError) as caught:
            refmod.apply_refmods(long_items)
        self.assertIn("60", str(caught.exception))

    def test_drop_and_trim_keep_spec_and_latents_consistent(self):
        spec = {
            "groups": [
                {"image_path": "face.png"},
                {"video_path": "one.mp4", "audio_path": "one.mp4"},
                {"video_path": "two.mp4"},
                {"audio_path": "solo.wav"},
            ]
        }
        latents = {
            "ref_images": [torch.zeros(48, 1, 2, 2)],
            "ref_videos": [_latent(1, frames=6), _latent(2, frames=6)],
            "ref_audios": [_audio(1, frames=20), _audio(2, frames=8)],
            "audio_parents": [0, -1],
            "groups": spec["groups"],
        }
        controls = [
            {"strength": 1.0, "drop": True, "start": 0, "end": -1},
            {"strength": 0.5, "drop": False, "start": 1, "end": 4},
        ]
        out_latents, out_spec = refmod.control_references(latents, spec, controls)
        self.assertEqual(
            out_spec["groups"],
            [{"image_path": "face.png"}, {"video_path": "two.mp4"}, {"audio_path": "solo.wav"}],
        )
        self.assertEqual(len(out_latents["ref_videos"]), 1)
        self.assertEqual(int(out_latents["ref_videos"][0].shape[1]), 3)
        self.assertEqual(len(out_latents["ref_images"]), 1)
        self.assertEqual(out_latents["audio_parents"], [-1])
        self.assertEqual(len(out_latents["ref_audios"]), 1)
        self.assertTrue(torch.equal(out_latents["ref_audios"][0], latents["ref_audios"][1]))
        self.assertEqual(out_latents["groups"], out_spec["groups"])

        paired = {
            "ref_images": [],
            "ref_videos": [_latent(4, frames=6)],
            "ref_audios": [_audio(4, frames=18)],
            "audio_parents": [0],
            "groups": [{"video_path": "keep.mp4", "audio_path": "keep.mp4"}],
        }
        trimmed, trimmed_spec = refmod.control_references(
            paired,
            {"groups": paired["groups"]},
            [{"strength": 1.0, "drop": False, "start": 2, "end": 5}],
        )
        self.assertEqual(int(trimmed["ref_videos"][0].shape[1]), 3)
        self.assertEqual(trimmed["audio_parents"], [0])
        self.assertLess(int(trimmed["ref_audios"][0].shape[0]), 18)
        self.assertEqual(len(trimmed_spec["groups"]), 1)
        self.assertIn("video_path", trimmed_spec["groups"][0])

    def test_example_workflow_wires_create_load_apply_and_control(self):
        import json

        path = ROOT / "example_workflows" / "devil_magi2_video_refmod.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        types = {node["type"] for node in data["nodes"]}
        self.assertTrue(
            {
                "DevilMAGI2VideoRefModCreate",
                "DevilMAGI2VideoRefModLoad",
                "DevilMAGI2VideoRefModApply",
                "DevilMAGI2ReferenceControl",
                "MAGI2W4A8TextEncode",
                "MAGI2W4A8EncodeReferences",
                "MAGI2Sampler",
            }.issubset(types)
        )
        links = {link[0]: link for link in data["links"]}
        apply_node = next(node for node in data["nodes"] if node["type"] == "DevilMAGI2VideoRefModApply")
        control = next(node for node in data["nodes"] if node["type"] == "DevilMAGI2ReferenceControl")
        self.assertEqual(links[2][1:5], [3, 0, apply_node["id"], 0])
        self.assertEqual(links[8][3:5], [control["id"], 0])
        self.assertEqual(links[10][1:3], [control["id"], 0])
        create_node = next(node for node in data["nodes"] if node["type"] == "DevilMAGI2VideoRefModCreate")
        self.assertEqual(create_node["outputs"][0]["links"], [])
        self.assertEqual(create_node["outputs"][1]["links"], [])
        self.assertEqual(create_node["widgets_values"][3], refmod.SIZE_COMPRESSED)

    def test_create_is_an_output_node_and_keeps_its_outputs(self):
        create = refmod.DevilMAGI2VideoRefModCreate
        self.assertTrue(getattr(create, "OUTPUT_NODE", False))
        self.assertEqual(create.RETURN_TYPES, (refmod.TYPE_REFMOD, "STRING"))
        self.assertEqual(create.FUNCTION, "create")
        video = FakeVideo(_frames(2.4), source="solo.mp4")
        payload, label = create().create(
            video, "solo", 0.0, 2.4, refmod.SIZE_FULL, False, "Wan2.2_VAE.pth", "ear_vae"
        )
        self.assertEqual(payload["name"], "solo")
        self.assertIn("solo", label)
        self.assertTrue((self.models / refmod.FOLDER_NAME / "solo.safetensors").is_file())

    def test_size_labels_are_orientation_neutral_budgets(self):
        self.assertEqual(
            refmod.SIZE_CHOICES,
            [
                "Full (0.46 MP)",
                "Compressed (0.23 MP)",
                "Compressed (0.11 MP)",
                "Compressed (0.06 MP)",
            ],
        )
        self.assertEqual(refmod.SIZE_FULL, "Full (0.46 MP)")
        self.assertEqual(refmod.SIZE_PIXELS["Full (0.46 MP)"], 896 * 512)
        self.assertEqual(refmod.SIZE_PIXELS["Compressed (0.23 MP)"], 640 * 352)
        self.assertEqual(refmod.SIZE_PIXELS["Compressed (0.11 MP)"], 448 * 256)
        self.assertEqual(refmod.SIZE_PIXELS["Compressed (0.06 MP)"], 320 * 192)
        for old, new in refmod.LEGACY_SIZE_LABELS.items():
            self.assertEqual(refmod.canonical_size(old), new)
            self.assertEqual(refmod.SIZE_PIXELS[new], {
                "Full ~896x512 area": 896 * 512,
                "Compressed ~640x352 area": 640 * 352,
                "Compressed ~448x256 area": 448 * 256,
                "Compressed ~320x192 area": 320 * 192,
            }[old])
            self.assertNotIn(old, refmod.SIZE_CHOICES)
        portrait_w, portrait_h = refmod.area_resize(512, 896, refmod.SIZE_PIXELS[refmod.SIZE_FULL])
        self.assertGreater(portrait_h, portrait_w)
        landscape_w, landscape_h = refmod.area_resize(896, 512, refmod.SIZE_PIXELS[refmod.SIZE_FULL])
        self.assertGreater(landscape_w, landscape_h)

    def test_old_size_labels_validate_and_create(self):
        create = refmod.DevilMAGI2VideoRefModCreate
        for old in refmod.LEGACY_SIZE_LABELS:
            self.assertIs(create.VALIDATE_INPUTS(old), True)
        for new in refmod.SIZE_CHOICES:
            self.assertIs(create.VALIDATE_INPUTS(new), True)
        refused = create.VALIDATE_INPUTS("Huge 4K")
        self.assertIsInstance(refused, str)
        self.assertIn("Unknown size", refused)

        video = FakeVideo(_frames(2.4, height=96, width=64), source="portrait.mp4")
        created_new, _label = create().create(
            video, "port_new", 0.0, 2.4, refmod.SIZE_COMPRESSED, False, "Wan2.2_VAE.pth", "ear_vae"
        )
        created_old, _label = create().create(
            video,
            "port_old",
            0.0,
            2.4,
            "Compressed ~640x352 area",
            False,
            "Wan2.2_VAE.pth",
            "ear_vae",
        )
        self.assertEqual(created_new["width"], created_old["width"])
        self.assertEqual(created_new["height"], created_old["height"])
        self.assertGreater(created_old["height"], created_old["width"])
        self.assertEqual(created_old["size"], refmod.SIZE_COMPRESSED)

        legacy_path = self.models / refmod.FOLDER_NAME / "legacy.safetensors"
        payload = dict(created_old)
        payload["name"] = "legacy"
        payload["size"] = "Compressed ~640x352 area"
        refmod.save_refmod(legacy_path, payload)
        loaded = refmod.load_refmod_file(legacy_path)
        self.assertEqual(loaded["name"], "legacy")
        self.assertEqual(loaded["size"], "Compressed ~640x352 area")
        self.assertTrue(torch.equal(loaded["video_latent"], created_old["video_latent"]))

    def test_readme_describes_the_two_step_create_load_flow(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Full (0.46 MP)", readme)
        self.assertIn("Compressed (0.23 MP)", readme)
        self.assertIn("aspect ratio is preserved", readme)
        self.assertIn("Refresh node definitions", readme)
        self.assertIn("Bypass Create afterwards", readme)
        self.assertIn("1.5.0 labels", readme)

    def test_media_paths_must_stay_inside_allowed_roots(self):
        inside = self.input_dir / "clip.mp4"
        inside.write_bytes(b"not-a-real-video")
        allowed = refmod.require_allowed_media_path(inside, "VIDEO")
        self.assertEqual(allowed, Path(os.path.realpath(inside)))

        outside = Path(self.tmp.name) / "outside.mp4"
        outside.write_bytes(b"secret")
        with self.assertRaises(refmod.Magi2RefModError) as caught:
            refmod.require_allowed_media_path(outside, "VIDEO")
        self.assertIn("must stay inside", str(caught.exception))

        escaped = self.input_dir / "escape.mp4"
        escaped.symlink_to(outside)
        with self.assertRaises(refmod.Magi2RefModError):
            refmod.require_allowed_media_path(escaped, "VIDEO")

        with self.assertRaises(refmod.Magi2RefModError):
            refmod._frames_from_video(str(outside))

        kept = refmod.validate_spec(
            {"groups": [{"image_path": "face.png"}, {"video_path": "video_1"}, {"audio_path": "solo.wav"}]}
        )
        self.assertEqual(kept["groups"][1], {"video_path": "video_1"})

        sneaky = self.input_dir / "ok-name.mp4"
        sneaky.symlink_to(outside)
        with self.assertRaises(refmod.Magi2RefModError):
            refmod.validate_spec({"groups": [{"video_path": str(sneaky)}]})
        with self.assertRaises(refmod.Magi2RefModError):
            refmod.validate_spec({"groups": [{"video_path": str(outside)}]})
        with self.assertRaises(refmod.Magi2RefModError):
            refmod._probe_seconds(str(outside))
        self.assertIsNone(refmod._probe_seconds("video_1"))

        allowed_spec = refmod.validate_spec({"groups": [{"video_path": str(inside)}]})
        self.assertEqual(allowed_spec["groups"][0]["video_path"], str(inside))

    def test_resolve_refmod_path_stays_in_the_refmod_folder(self):
        video = FakeVideo(_frames(2.4), source="source-clip.mp4")
        refmod.DevilMAGI2VideoRefModCreate().create(
            video, "hero", 0.0, 2.4, refmod.SIZE_FULL, False, "Wan2.2_VAE.pth", "ear_vae"
        )
        resolved = refmod.resolve_refmod_path("../hero.safetensors")
        self.assertEqual(resolved.name, "hero.safetensors")
        root = os.path.realpath(self.models / refmod.FOLDER_NAME)
        self.assertEqual(os.path.commonpath([root, os.path.realpath(resolved)]), root)

        outsider = Path(self.tmp.name) / "stolen.safetensors"
        outsider.write_bytes(b"nope")
        self.folders.get_full_path = lambda kind, name: str(outsider)
        with self.assertRaises(refmod.Magi2RefModError) as caught:
            refmod.resolve_refmod_path("hero.safetensors")
        self.assertIn("must stay inside", str(caught.exception))

        link = self.models / refmod.FOLDER_NAME / "alias.safetensors"
        link.symlink_to(outsider)
        self.folders.get_full_path = lambda kind, name: str(self.models / refmod.FOLDER_NAME / name)
        with self.assertRaises(refmod.Magi2RefModError):
            refmod.resolve_refmod_path("alias.safetensors")

    def test_source_does_not_import_magi2_pack(self):
        text = (ROOT / "py" / "magi2_video_refmod.py").read_text(encoding="utf-8")
        self.assertNotIn("backend.pipeline", text)
        self.assertNotIn("from .backend", text)
        self.assertIn("NODE_CLASS_MAPPINGS", text)
        self.assertIn(refmod.MEDIA_NODE_ID, text)
        self.assertIn(refmod.ENCODE_NODE_ID, text)
        init = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("magi2_video_refmod", init)
        self.assertNotIn("def comfy_entrypoint", init)
        for needle in (".bind(", "os.environ", "getenv", "aiohttp.ClientSession", "innerHTML", "eval("):
            self.assertNotIn(needle, text)


if __name__ == "__main__":
    unittest.main()
