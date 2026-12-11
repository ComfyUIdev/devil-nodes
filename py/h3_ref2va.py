"""Devil H3 Ref2VA Encode + LoRA (CodecOPSD).

One node for ComfyUI's native MiniMax-H3 Ref2VA. It applies the CodecOPSD
LoRA, then runs the CodecOPSD reference encode. Both steps are the vendored
CodecOPSD classes in ``py/codecopsd``. ``None`` passes the model through
without loading a LoRA.

The pack lists this class in ``NODE_CLASS_MAPPINGS`` under ``NODE_ID``.
Importing this module does not import ``codecopsd-codec``, so the node
stays in the menu before that wheel is installed. Codec pruning raises at
run time on macOS and on any machine without the wheel. The wheel exists
for Linux and Windows only. The error includes the install command.
``codec_pruning`` set to ``off`` does not need the wheel.
"""

from __future__ import annotations

import sys

from comfy_api.latest import ComfyExtension, io

NODE_ID = "DevilH3Ref2VAEncodeLoRA"
DISPLAY_NAME = "Devil H3 Ref2VA Encode + LoRA (CodecOPSD)"
CATEGORY = "Devil Nodes/H3"
LORA_NONE = "None"
DEFAULT_LORA = "codecopsd_minimax_h3_ref2va.safetensors"

# Widget values from CodecOPSD's Ref2VA schema. Kept here so registration
# does not import the vendored stack.
PRUNING = ["default", "priority", "threshold", "off"]
SIZE_MODES = ["Adjusted (CodecOPSD)", "Official setting", "Exact input size"]
VLM_PRECISION = ["bf16", "fp32"]

_NO_WHEEL = (
    "codec pruning needs the codec reader (package codecopsd-codec), built for Linux and Windows only; "
    "macOS is not supported yet."
)
# Same lines as codec_reader_install_message() in codec.py. Kept here so registration
# and this check do not import the vendored stack.
_WHEEL_LINUX_X86_64 = (
    "pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.0/"
    "codecopsd_codec-0.1.0-cp310-abi3-linux_x86_64.whl"
)
_WHEEL_LINUX_AARCH64 = (
    "pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.0/"
    "codecopsd_codec-0.1.0-cp310-abi3-linux_aarch64.whl"
)
_WHEEL_WINDOWS_AMD64 = (
    "pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.1/"
    "codecopsd_codec-0.1.0-cp310-abi3-win_amd64.whl"
)
_NOT_INSTALLED = (
    "the codec reader of codec pruning (package codecopsd-codec) is not installed.\n"
    f"{_WHEEL_LINUX_X86_64}\n"
    f"Linux aarch64: {_WHEEL_LINUX_AARCH64}\n"
    f"Windows AMD64: {_WHEEL_WINDOWS_AMD64}"
)


def codec_reader_problem():
    """Why codec pruning cannot run, or None when the reader can be imported."""
    if not (sys.platform.startswith("linux") or sys.platform == "win32"):
        return _NO_WHEEL
    try:
        import codecopsd_codec  # the H.264 reader; installed separately, not a PyPI dependency
    except ImportError:
        return _NOT_INSTALLED
    return None


def _needs_reader(codec_pruning, ref_images, ref_videos):
    """Same gate as CodecOPSDRef2VAEncode: pruning on, and at least one reference."""
    if codec_pruning == "off":
        return False
    return _present(ref_images) or _present(ref_videos)


def _present(value):
    if value is None:
        return False
    if isinstance(value, dict):
        return any(item is not None for item in value.values())
    return True


def _lora_requested(lora_name):
    return lora_name not in (None, "", LORA_NONE)


def _lora_options():
    import folder_paths

    options = [LORA_NONE]
    for name in folder_paths.get_filename_list("loras"):
        if name not in options:
            options.append(name)
    if DEFAULT_LORA not in options:
        options.append(DEFAULT_LORA)
    return options


def _max_resolution():
    import nodes as comfy_nodes

    return comfy_nodes.MAX_RESOLUTION


def _classes():
    """The vendored LoRA and encode classes. Imported on the first run."""
    try:
        from .codecopsd.ref2va_nodes import CodecOPSDLoRA, CodecOPSDRef2VAEncode
    except ImportError as exc:
        name = getattr(exc, "name", "") or ""
        if "codecopsd_codec" in name or "codecopsd_codec" in str(exc):
            problem = codec_reader_problem() or str(exc)
            raise RuntimeError(f"CodecOPSD: {problem}.") from exc
        raise RuntimeError(
            "Devil H3 Ref2VA could not load the vendored CodecOPSD code "
            f"({exc}). Install devil-nodes' dependencies (av, imageio-ffmpeg, safetensors) "
            "and restart ComfyUI."
        ) from exc
    return CodecOPSDLoRA, CodecOPSDRef2VAEncode


def _output_at(result, index):
    if hasattr(result, "args"):
        return result.args[index]
    return result[index]


class DevilH3Ref2VAEncodeLoRA(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        limit = _max_resolution()
        return io.Schema(
            node_id=NODE_ID,
            display_name=DISPLAY_NAME,
            category=CATEGORY,
            description=(
                "MiniMax-H3 Ref2VA encode and the CodecOPSD LoRA in one node. "
                "The LoRA is applied to the model first. None skips it. "
                "The positive conditioning and the latent match CodecOPSD Ref2VA Encode. "
                "Codec pruning needs the codecopsd-codec wheel (Linux and Windows; no macOS build). "
                "Without it, Run prints the pip install command."
            ),
            search_aliases=[
                "codecopsd",
                "ref2va",
                "minimax h3",
                "h3 lora",
                "devil h3",
            ],
            inputs=[
                io.Model.Input(
                    "model",
                    tooltip="Diffusion model. The CodecOPSD LoRA is applied here, then this socket returns the patched model.",
                ),
                io.Clip.Input("clip"),
                io.Vae.Input(
                    "vae",
                    optional=True,
                    tooltip="Video VAE. Without it references only condition the text encoder.",
                ),
                io.Vae.Input(
                    "audio_vae",
                    optional=True,
                    tooltip="Audio VAE. Without it reference audio only conditions the text encoder.",
                ),
                io.String.Input("prompt", multiline=True, dynamic_prompts=True),
                io.Int.Input("width", default=864, min=32, max=limit, step=32),
                io.Int.Input("height", default=480, min=32, max=limit, step=32),
                io.Int.Input(
                    "length",
                    default=124,
                    min=5,
                    max=3600,
                    step=17,
                    tooltip="Frame count at 24 fps, snapped up to the 17k+5 grid",
                ),
                io.Combo.Input(
                    "codec_pruning",
                    options=PRUNING,
                    default="default",
                    tooltip=(
                        "default: drop 66 % of each video at 480p (70 % at 768p),\n"
                        "  or more where the codec finds more redundancy\n"
                        "priority: drop exactly the drop rate of each video\n"
                        "threshold: drop what the codec finds redundant\n"
                        "off: keep every token (the official input)"
                    ),
                ),
                io.Int.Input(
                    "drop_rate",
                    display_name="drop rate (%)",
                    default=66,
                    min=5,
                    max=95,
                    step=1,
                    tooltip="Percent of each video dropped (priority only)",
                ),
                io.Boolean.Input(
                    "vlm_drop",
                    default=True,
                    tooltip="The VLM reads only the kept tokens,\nas our LoRA was trained",
                ),
                io.Combo.Input(
                    "picture_size",
                    options=list(SIZE_MODES),
                    default=SIZE_MODES[0],
                    optional=True,
                    tooltip=(
                        "Adjusted (CodecOPSD): short edge kept within 1024-2048\n"
                        "Official setting: as ComfyUI's node (the output's pixel area)\n"
                        "Exact input size: the picture's own size"
                    ),
                ),
                io.Combo.Input(
                    "video_size",
                    options=list(SIZE_MODES),
                    default=SIZE_MODES[0],
                    optional=True,
                    tooltip=(
                        "Adjusted (CodecOPSD): at the output size\n"
                        "Official setting: as ComfyUI's node (768p)\n"
                        "Exact input size: the video's own size"
                    ),
                ),
                io.Combo.Input(
                    "vlm_precision",
                    options=list(VLM_PRECISION),
                    default=VLM_PRECISION[0],
                    optional=True,
                    tooltip=(
                        "bf16: the VLM computes in bfloat16, as MiniMax and our Space run it (about 4x faster)\n"
                        "fp32: ComfyUI's default for text encoders (float32)"
                    ),
                ),
                io.Autogrow.Input(
                    "ref_images",
                    optional=True,
                    template=io.Autogrow.TemplatePrefix(
                        input=io.Image.Input(
                            "ref_image",
                            tooltip="Reference picture (kept at its own short edge within 1024-2048)",
                        ),
                        prefix="ref_image_",
                        min=0,
                        max=9,
                    ),
                ),
                io.Autogrow.Input(
                    "ref_videos",
                    optional=True,
                    template=io.Autogrow.TemplatePrefix(
                        input=io.MultiType.Input(
                            "ref_video",
                            [io.Video, io.Image],
                            tooltip=(
                                "Reference video: Load Video's VIDEO (decoded as the CodecOPSD app does, at 24 fps) "
                                "or IMAGE frames at 24 fps"
                            ),
                        ),
                        prefix="ref_video_",
                        min=0,
                        max=3,
                    ),
                ),
                io.Autogrow.Input(
                    "ref_video_audios",
                    optional=True,
                    template=io.Autogrow.TemplatePrefix(
                        input=io.Audio.Input(
                            "ref_video_audio",
                            tooltip="Soundtrack of the same-numbered reference video",
                        ),
                        prefix="ref_video_audio_",
                        min=0,
                        max=3,
                    ),
                ),
                io.Autogrow.Input(
                    "ref_audios",
                    optional=True,
                    template=io.Autogrow.TemplatePrefix(
                        input=io.Audio.Input("ref_audio", tooltip="Standalone reference audio"),
                        prefix="ref_audio_",
                        min=0,
                        max=3,
                    ),
                ),
                io.Combo.Input(
                    "lora_name",
                    options=_lora_options(),
                    default=DEFAULT_LORA,
                    tooltip="CodecOPSD Ref2VA LoRA in the loras folder. None skips the LoRA.",
                ),
                io.Float.Input("strength", default=1.0, min=0.0, max=2.0, step=0.01),
                io.Boolean.Input(
                    "sage_attention",
                    default=False,
                    optional=True,
                    tooltip=(
                        "on: the DiT attention runs with SageAttention when the sageattention package is installed "
                        "(RTX 30 series or newer), for this model only\n"
                        "off (default): ComfyUI's own attention setting"
                    ),
                ),
            ],
            outputs=[
                io.Model.Output(display_name="MODEL"),
                io.Conditioning.Output(display_name="positive"),
                io.Latent.Output(),
            ],
        )

    @classmethod
    def execute(
        cls,
        model,
        clip,
        prompt,
        width,
        height,
        length,
        codec_pruning="default",
        drop_rate=66,
        vlm_drop=True,
        picture_size=SIZE_MODES[0],
        video_size=SIZE_MODES[0],
        vlm_precision=VLM_PRECISION[0],
        vae=None,
        audio_vae=None,
        ref_images=None,
        ref_videos=None,
        ref_video_audios=None,
        ref_audios=None,
        lora_name=DEFAULT_LORA,
        strength=1.0,
        sage_attention=False,
    ):
        if _needs_reader(codec_pruning, ref_images, ref_videos):
            problem = codec_reader_problem()
            if problem:
                raise RuntimeError(f"CodecOPSD: {problem}")
        lora_cls, encode_cls = _classes()
        patched = model
        if _lora_requested(lora_name):
            patched = _output_at(
                lora_cls.execute(model, lora_name, strength, sage_attention),
                0,
            )
        encoded = encode_cls.execute(
            clip,
            prompt,
            width,
            height,
            length,
            codec_pruning,
            drop_rate,
            vlm_drop,
            picture_size,
            video_size,
            vlm_precision,
            vae,
            audio_vae,
            ref_images,
            ref_videos,
            ref_video_audios,
            ref_audios,
        )
        return io.NodeOutput(patched, _output_at(encoded, 0), _output_at(encoded, 1))


class DevilH3Extension(ComfyExtension):
    async def get_node_list(self):
        return [DevilH3Ref2VAEncodeLoRA]


async def comfy_entrypoint():
    """V3 extension list for this module.

    The pack does not export this. ComfyUI calls an entry point only when
    the custom node has no ``NODE_CLASS_MAPPINGS``, and the pack registers
    ``DevilH3Ref2VAEncodeLoRA`` in that dict.
    """
    return DevilH3Extension()


__all__ = [
    "NODE_ID",
    "DISPLAY_NAME",
    "CATEGORY",
    "LORA_NONE",
    "DEFAULT_LORA",
    "DevilH3Ref2VAEncodeLoRA",
    "DevilH3Extension",
    "comfy_entrypoint",
    "codec_reader_problem",
]
