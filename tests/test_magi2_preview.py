"""Devil MAGI-2 Preview Sampler: registration, unpacking, pass-through, identity."""

from __future__ import annotations

import importlib.util
import io
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import torch

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


preview = load("devil_magi2_preview", "py/magi2_preview.py")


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
    """H3 is a V3 node; pack import needs a stub comfy_api when ComfyUI is absent."""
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


class FakeModel:
    def __init__(self, vid_shape, n_vid=None, inner_model=None):
        self.vid_shape = vid_shape
        self.n_vid = _prod(vid_shape) if n_vid is None else n_vid
        if inner_model is not None:
            self.inner_model = inner_model


class BareModel:
    """MAGI-2 wrap shape without preview attributes."""

    def __init__(self):
        self.inner_model = types.SimpleNamespace(model_sampling=None)


class InnerSampler:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def sample(
        self,
        model_wrap,
        sigmas,
        extra_args,
        callback,
        noise,
        latent_image=None,
        denoise_mask=None,
        disable_pbar=False,
    ):
        self.calls.append(
            {
                "model_wrap": model_wrap,
                "sigmas": sigmas,
                "extra_args": extra_args,
                "callback": callback,
                "noise": noise,
                "latent_image": latent_image,
                "denoise_mask": denoise_mask,
                "disable_pbar": disable_pbar,
            }
        )
        total = max(1, int(sigmas.numel()) - 1)
        if callback is not None:
            callback(0, self.result, noise, total)
        return self.result


def _prod(shape):
    total = 1
    for dim in shape:
        total *= int(dim)
    return total


def pack_latent(video, audio):
    batch = video.shape[0]
    flat_v = video.reshape(batch, -1)
    flat_a = audio.reshape(batch, -1)
    packed = torch.cat([flat_v, flat_a], dim=1)
    return packed.reshape(batch, 1, 1, packed.shape[1])


class Magi2PreviewTests(unittest.TestCase):
    def setUp(self):
        preview.reset_preview_state()

    def test_module_id_category_and_display_name(self):
        self.assertEqual(preview.NODE_ID, "DevilMAGI2PreviewSampler")
        self.assertEqual(preview.DISPLAY_NAME, "Devil MAGI-2 Preview Sampler")
        self.assertEqual(preview.CATEGORY, "Devil Nodes/MAGI-2")
        node = preview.NODE_CLASS_MAPPINGS["DevilMAGI2PreviewSampler"]
        self.assertIs(node, preview.DevilMAGI2PreviewSampler)
        self.assertEqual(node.CATEGORY, "Devil Nodes/MAGI-2")
        self.assertEqual(
            preview.NODE_DISPLAY_NAME_MAPPINGS["DevilMAGI2PreviewSampler"],
            "Devil MAGI-2 Preview Sampler",
        )
        spec = node.INPUT_TYPES()["required"]
        self.assertEqual(spec["sampler"][0], "SAMPLER")
        self.assertEqual(spec["preview"][0], ["Auto", "Tiny VAE", "Latent2RGB", "Off"])
        self.assertEqual(spec["preview_every"][1]["default"], 1)
        self.assertEqual(spec["preview_every"][1]["min"], 1)
        self.assertEqual(spec["frame"][0], ["Middle", "First", "Last"])
        self.assertEqual(spec["max_size"][1]["default"], 512)
        self.assertEqual(node.RETURN_TYPES, ("SAMPLER",))
        self.assertEqual(spec["tiny_vae"][0][0], "Auto")

    def test_tiny_vae_combo_prefers_taew2_2(self):
        names = preview.tiny_vae_choices(
            ["taesdxl.safetensors", "lighttaew2_2.safetensors", "taew2_2.safetensors"]
        )
        self.assertEqual(names[0], "Auto")
        self.assertEqual(names[1], "lighttaew2_2.safetensors")
        self.assertEqual(names[2], "taew2_2.safetensors")
        self.assertEqual(
            preview.resolve_tiny_vae_name("Auto", ["other.safetensors", "taew2_2_decoder.safetensors"]),
            "taew2_2_decoder.safetensors",
        )

    def test_pack_registers_the_node_without_an_entrypoint(self):
        _install_h3_stubs()
        module = _load_pack("devil_nodes_magi2_pack")
        self.assertIn("DevilMAGI2PreviewSampler", module.NODE_CLASS_MAPPINGS)
        self.assertEqual(
            module.NODE_DISPLAY_NAME_MAPPINGS["DevilMAGI2PreviewSampler"],
            "Devil MAGI-2 Preview Sampler",
        )
        self.assertFalse(hasattr(module, "comfy_entrypoint"))
        cls = module.NODE_CLASS_MAPPINGS["DevilMAGI2PreviewSampler"]
        self.assertEqual(cls.CATEGORY, "Devil Nodes/MAGI-2")

    def test_unpacking_math(self):
        vid_shape = (48, 3, 2, 2)
        n_vid = _prod(vid_shape)
        video = torch.arange(2 * n_vid, dtype=torch.float32).reshape(2, *vid_shape)
        audio = torch.arange(2 * 4 * 64, dtype=torch.float32).reshape(2, 4, 64) + 1000
        packed = pack_latent(video, audio)
        self.assertEqual(tuple(packed.shape), (2, 1, 1, n_vid + 4 * 64))
        unpacked = preview.unpack_video_latent(packed, n_vid, vid_shape)
        self.assertEqual(tuple(unpacked.shape), (2, 48, 3, 2, 2))
        self.assertTrue(torch.equal(unpacked, video))
        self.assertTrue(torch.equal(packed[0, 0, 0, :n_vid], video[0].reshape(-1)))
        self.assertTrue(torch.equal(packed[1, 0, 0, n_vid:], audio[1].reshape(-1)))

    def test_layout_reads_wrap_and_inner_model(self):
        shape = (48, 2, 4, 4)
        wrap = FakeModel(shape)
        self.assertEqual(preview.magi2_layout(wrap), (shape, _prod(shape)))
        outer = types.SimpleNamespace(inner_model=FakeModel(shape))
        self.assertEqual(preview.magi2_layout(outer), (shape, _prod(shape)))
        self.assertIsNone(preview.magi2_layout(BareModel()))

    def test_missing_attributes_pass_through_with_one_warning(self):
        result = torch.tensor([1.0, 2.0, 3.0])
        inner = InnerSampler(result)
        wrapped = preview.wrap_sampler(inner, preview="Latent2RGB")
        model = BareModel()
        sigmas = torch.tensor([1.0, 0.0])
        noise = torch.zeros(1, 1, 1, 4)
        seen = []

        def callback(step, x0, x, total_steps):
            seen.append((step, total_steps))

        buffer = io.StringIO()
        with patch("sys.stdout", buffer):
            out = wrapped.sample(model, sigmas, {"seed": 7}, callback, noise, noise, None, True)
            again = wrapped.sample(model, sigmas, {"seed": 7}, callback, noise, noise, None, True)
        self.assertIs(out, result)
        self.assertIs(again, result)
        self.assertEqual(seen, [(0, 1), (0, 1)])
        self.assertIs(inner.calls[0]["callback"], callback)
        lines = [line for line in buffer.getvalue().splitlines() if "vid_shape" in line]
        self.assertEqual(len(lines), 1)

    def test_preview_errors_are_non_fatal(self):
        vid_shape = (48, 2, 2, 2)
        n_vid = _prod(vid_shape)
        video = torch.zeros(1, *vid_shape)
        audio = torch.zeros(1, 2, 64)
        packed = pack_latent(video, audio)
        inner = InnerSampler(packed)
        wrapped = preview.wrap_sampler(inner, preview="Latent2RGB")
        model = FakeModel(vid_shape)
        sigmas = torch.tensor([1.0, 0.5, 0.0])
        forwarded = []

        def callback(step, x0, x, total_steps):
            forwarded.append(step)

        def boom(*args, **kwargs):
            raise RuntimeError("decode exploded")

        buffer = io.StringIO()
        with patch.object(preview, "render_preview", boom):
            with patch("sys.stdout", buffer):
                out = wrapped.sample(model, sigmas, {"seed": 1}, callback, packed)
        self.assertIs(out, packed)
        self.assertEqual(forwarded, [0])
        lines = [line for line in buffer.getvalue().splitlines() if "preview failed" in line]
        self.assertEqual(len(lines), 1)

    def test_result_matches_the_inner_sampler(self):
        vid_shape = (48, 2, 2, 2)
        n_vid = _prod(vid_shape)
        gen = torch.Generator().manual_seed(123)
        video = torch.randn(1, *vid_shape, generator=gen)
        audio = torch.randn(1, 3, 64, generator=gen)
        packed = pack_latent(video, audio)
        result = packed + 0.25
        inner_a = InnerSampler(result.clone())
        inner_b = InnerSampler(result.clone())
        wrapped = preview.wrap_sampler(inner_b, preview="Latent2RGB", frame="First")
        model = FakeModel(vid_shape)
        sigmas = torch.tensor([1.0, 0.0])
        noise = packed.clone()

        def fake_preview(video_latent, preview_mode, tiny_vae, frame, max_size, filenames=None):
            from PIL import Image

            return Image.new("RGB", (8, 8), (12, 34, 56))

        plain = inner_a.sample(model, sigmas, {"seed": 99}, None, noise, noise, None, True)
        with patch.object(preview, "render_preview", fake_preview):
            with patch.object(preview, "_progress_bar", lambda total: None):
                wrapped_out = wrapped.sample(model, sigmas, {"seed": 99}, None, noise, noise, None, True)
        self.assertTrue(torch.equal(plain, wrapped_out))
        self.assertTrue(torch.equal(plain, result))

    def test_callback_is_forwarded(self):
        vid_shape = (48, 1, 2, 2)
        video = torch.zeros(1, *vid_shape)
        audio = torch.zeros(1, 1, 64)
        packed = pack_latent(video, audio)
        inner = InnerSampler(packed)
        wrapped = preview.wrap_sampler(inner, preview="Latent2RGB")
        model = FakeModel(vid_shape)
        sigmas = torch.tensor([1.0, 0.0])
        seen = []

        def callback(step, x0, x, total_steps):
            seen.append((step, tuple(x0.shape), total_steps, x is packed or True))

        def fake_preview(video_latent, preview_mode, tiny_vae, frame, max_size, filenames=None):
            from PIL import Image

            self.assertEqual(tuple(video_latent.shape), (1, 48, 1, 2, 2))
            return Image.new("RGB", (4, 4), (1, 2, 3))

        with patch.object(preview, "render_preview", fake_preview):
            with patch.object(preview, "_progress_bar", lambda total: None):
                wrapped.sample(model, sigmas, {"seed": 3}, callback, packed)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0], 0)
        self.assertEqual(seen[0][1], tuple(packed.shape))
        self.assertIsNotNone(inner.calls[0]["callback"])
        self.assertIsNot(inner.calls[0]["callback"], callback)

    def test_off_returns_the_inner_sampler(self):
        inner = InnerSampler(torch.zeros(1))
        self.assertIs(preview.wrap_sampler(inner, preview="Off"), inner)

    def test_latent2rgb_decodes_the_selected_frame(self):
        video = torch.zeros(1, 48, 3, 2, 2)
        video[:, 0, 0] = 1.0
        video[:, 1, 1] = -1.0
        video[:, 2, 2] = 0.5
        first = preview.decode_latent2rgb(video, "First", 512)
        middle = preview.decode_latent2rgb(video, "Middle", 512)
        last = preview.decode_latent2rgb(video, "Last", 512)
        self.assertEqual(first.mode, "RGB")
        self.assertEqual(first.size, (2, 2))
        self.assertNotEqual(first.tobytes(), middle.tobytes())
        self.assertNotEqual(middle.tobytes(), last.tobytes())
        small = preview.decode_latent2rgb(video, "First", 1)
        self.assertEqual(max(small.size), 1)

    def test_decode_layout_accepts_channels_last_and_channels_first(self):
        channels_first = torch.zeros(1, 3, 1, 4, 5)
        channels_first[0, 0] = 1.0
        rgb_cf = preview._preview_rgb_from_decode(channels_first)
        self.assertEqual(tuple(rgb_cf.shape), (4, 5, 3))
        channels_last = torch.zeros(1, 1, 4, 5, 3)
        channels_last[0, 0, :, :, 1] = 1.0
        rgb_cl = preview._preview_rgb_from_decode(channels_last)
        self.assertEqual(tuple(rgb_cl.shape), (4, 5, 3))
        self.assertTrue(torch.equal(rgb_cl[..., 1], torch.ones(4, 5)))

    def test_source_does_not_import_magi2_pack(self):
        text = (ROOT / "py" / "magi2_preview.py").read_text(encoding="utf-8")
        self.assertNotIn("MAGI-2-ComfyUI", text)
        self.assertNotIn("backend.samplers", text)
        self.assertNotIn("alisson", text.lower())
        init = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("magi2_preview", init)
        self.assertNotIn("def comfy_entrypoint", init)
        self.assertIn('torch.load(path, map_location="cpu", weights_only=True)', text)
        for line in text.splitlines():
            if "torch.load(" in line:
                self.assertIn("weights_only=True", line)


if __name__ == "__main__":
    unittest.main()
