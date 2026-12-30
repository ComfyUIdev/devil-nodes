"""Devil MAGI-2 Preview Sampler.

Wrap a core ComfyUI SAMPLER so MAGI-2 joint video+audio sampling can show a
live step preview. MAGI-2's own sampler node calls the connected SAMPLER with
``callback=None``, so this wrapper installs its own per-step callback and still
forwards any callback that was passed in.

The packed latent is float32 ``[B, 1, 1, N_vid + N_aud]``. Each row is the
Wan 2.2 video latent ``[48, T, H/16, W/16]`` flattened in C order, then the
audio latent. The video slice is decoded for the preview; sampling itself is
unchanged.

ComfyUI modules are imported only when a preview actually runs, so the node
registers in tests that have no ComfyUI install.
"""

from __future__ import annotations

import inspect
import logging

NODE_ID = "DevilMAGI2PreviewSampler"
DISPLAY_NAME = "Devil MAGI-2 Preview Sampler"
CATEGORY = "Devil Nodes/MAGI-2"

PREVIEW_MODES = ["Auto", "Tiny VAE", "Latent2RGB", "Off"]
FRAME_CHOICES = ["Middle", "First", "Last"]
TINY_VAE_AUTO = "Auto"

# Public Wan 2.2 factors from ComfyUI 0.50.0 comfy/latent_formats.py class Wan22.
# Used only when that module cannot be imported (unit tests).
_WAN22_RGB_FACTORS = [
    [0.0119, 0.0103, 0.0046],
    [-0.1062, -0.0504, 0.0165],
    [0.0140, 0.0409, 0.0491],
    [-0.0813, -0.0677, 0.0607],
    [0.0656, 0.0851, 0.0808],
    [0.0264, 0.0463, 0.0912],
    [0.0295, 0.0326, 0.0590],
    [-0.0244, -0.0270, 0.0025],
    [0.0443, -0.0102, 0.0288],
    [-0.0465, -0.0090, -0.0205],
    [0.0359, 0.0236, 0.0082],
    [-0.0776, 0.0854, 0.1048],
    [0.0564, 0.0264, 0.0561],
    [0.0006, 0.0594, 0.0418],
    [-0.0319, -0.0542, -0.0637],
    [-0.0268, 0.0024, 0.0260],
    [0.0539, 0.0265, 0.0358],
    [-0.0359, -0.0312, -0.0287],
    [-0.0285, -0.1032, -0.1237],
    [0.1041, 0.0537, 0.0622],
    [-0.0086, -0.0374, -0.0051],
    [0.0390, 0.0670, 0.2863],
    [0.0069, 0.0144, 0.0082],
    [0.0006, -0.0167, 0.0079],
    [0.0313, -0.0574, -0.0232],
    [-0.1454, -0.0902, -0.0481],
    [0.0714, 0.0827, 0.0447],
    [-0.0304, -0.0574, -0.0196],
    [0.0401, 0.0384, 0.0204],
    [-0.0758, -0.0297, -0.0014],
    [0.0568, 0.1307, 0.1372],
    [-0.0055, -0.0310, -0.0380],
    [0.0239, -0.0305, 0.0325],
    [-0.0663, -0.0673, -0.0140],
    [-0.0416, -0.0047, -0.0023],
    [0.0166, 0.0112, -0.0093],
    [-0.0211, 0.0011, 0.0331],
    [0.1833, 0.1466, 0.2250],
    [-0.0368, 0.0370, 0.0295],
    [-0.3441, -0.3543, -0.2008],
    [-0.0479, -0.0489, -0.0420],
    [-0.0660, -0.0153, 0.0800],
    [-0.0101, 0.0068, 0.0156],
    [-0.0690, -0.0452, -0.0927],
    [-0.0145, 0.0041, 0.0015],
    [0.0421, 0.0451, 0.0373],
    [0.0504, -0.0483, -0.0356],
    [-0.0837, 0.0168, 0.0055],
]
_WAN22_RGB_BIAS = [0.0317, -0.0878, -0.1388]

_LOG = logging.getLogger("devil-nodes")
_WARNED = set()
_TINY_VAE_CACHE = {}
_VRAM_TIGHT_BYTES = 2 * 1024 * 1024 * 1024


def _warn_once(key, message):
    if key in _WARNED:
        return
    _WARNED.add(key)
    _LOG.warning("%s", message)
    print(f"[devil-nodes] {message}", flush=True)


def reset_preview_state():
    """Clear one-shot warnings and the tiny-VAE cache. Tests use this."""
    _WARNED.clear()
    _TINY_VAE_CACHE.clear()


def _prod(shape):
    total = 1
    for dim in shape:
        total *= int(dim)
    return total


def magi2_layout(model):
    """Return ``(vid_shape, n_vid)`` from a MAGI-2 model wrap, or ``None``.

    MAGI-2's ``run_comfy_sampler`` passes its model wrap straight into
    ``SAMPLER.sample``. That wrap stores ``vid_shape`` and ``n_vid`` on
    itself. Core ``KSAMPLER`` then wraps the same object as
    ``KSamplerX0Inpaint.inner_model``, so a k-diffusion sampler function
    sees the attributes on ``model.inner_model``. Both places are checked.
    """
    seen = []
    current = model
    for _ in range(4):
        if current is None or current in seen:
            break
        seen.append(current)
        vid_shape = getattr(current, "vid_shape", None)
        n_vid = getattr(current, "n_vid", None)
        if vid_shape is not None and n_vid is not None:
            try:
                shape = tuple(int(dim) for dim in vid_shape)
                count = int(n_vid)
            except (TypeError, ValueError):
                current = getattr(current, "inner_model", None)
                continue
            if shape and count > 0:
                return shape, count
        current = getattr(current, "inner_model", None)
    return None


def unpack_video_latent(x, n_vid, vid_shape):
    """Take the video slice of a packed MAGI-2 latent and reshape it.

    ``x`` is ``[B, 1, 1, N]`` or any tensor whose first dimension is the
    batch. Each row starts with ``n_vid`` video values in C order.
    """
    import torch

    if not torch.is_tensor(x):
        raise TypeError("packed latent is not a tensor")
    if x.ndim < 1:
        raise ValueError("packed latent has no batch dimension")
    batch = int(x.shape[0])
    flat = x.reshape(batch, -1)
    expected = _prod(vid_shape)
    if int(n_vid) != expected:
        raise ValueError(f"n_vid {n_vid} does not match vid_shape {tuple(vid_shape)}")
    if flat.shape[1] < int(n_vid):
        raise ValueError(
            f"packed latent length {flat.shape[1]} is shorter than n_vid {n_vid}"
        )
    video = flat[:, : int(n_vid)].reshape((batch,) + tuple(vid_shape))
    if video.ndim != 5 or int(video.shape[1]) != 48:
        raise ValueError(f"video latent shape {tuple(video.shape)} is not [B, 48, T, H, W]")
    return video


def select_frame_index(frame_count, frame):
    if frame_count <= 0:
        raise ValueError("video latent has no frames")
    if frame == "First":
        return 0
    if frame == "Last":
        return frame_count - 1
    return frame_count // 2


def tiny_vae_choices(filenames=None):
    """Combo entries: Auto, then vae_approx files with taew2_2 names first."""
    names = []
    if filenames is None:
        try:
            import folder_paths

            filenames = folder_paths.get_filename_list("vae_approx")
        except Exception:
            filenames = []
    preferred = []
    rest = []
    for name in filenames:
        if not name or name == TINY_VAE_AUTO:
            continue
        if "taew2_2" in str(name).lower():
            preferred.append(name)
        else:
            rest.append(name)
    names.extend(sorted(preferred))
    names.extend(sorted(rest))
    return [TINY_VAE_AUTO] + names


def resolve_tiny_vae_name(choice, filenames=None):
    options = tiny_vae_choices(filenames)
    files = options[1:]
    if choice and choice != TINY_VAE_AUTO and choice in files:
        return choice
    for name in files:
        if "taew2_2" in str(name).lower():
            return name
    return files[0] if files else None


def _wan22_rgb():
    try:
        from comfy.latent_formats import Wan22

        fmt = Wan22()
        factors = getattr(fmt, "latent_rgb_factors", None) or _WAN22_RGB_FACTORS
        bias = getattr(fmt, "latent_rgb_factors_bias", None)
        if bias is None:
            bias = _WAN22_RGB_BIAS
        return factors, bias
    except Exception:
        return _WAN22_RGB_FACTORS, _WAN22_RGB_BIAS


def _preview_to_image(latent_image, do_scale=True):
    import torch
    from PIL import Image

    try:
        import latent_preview

        return latent_preview.preview_to_image(latent_image, do_scale=do_scale)
    except Exception:
        pass
    if do_scale:
        scaled = ((latent_image + 1.0) / 2.0).clamp(0, 1).mul(0xFF)
    else:
        scaled = latent_image.clamp(0, 1).mul(0xFF)
    pixels = scaled.to(device="cpu", dtype=torch.uint8)
    return Image.fromarray(pixels.numpy())


def _fit_preview(image, max_size):
    max_size = max(1, int(max_size))
    width, height = image.size
    longest = max(width, height)
    if longest <= max_size:
        return image
    scale = max_size / float(longest)
    new_size = (max(1, int(round(width * scale))), max(1, int(round(height * scale))))
    resample = getattr(image, "Resampling", None)
    method = resample.BILINEAR if resample is not None else 2
    return image.resize(new_size, method)


def decode_latent2rgb(video, frame, max_size):
    """Latent2RGB preview of one Wan 2.2 video frame, as a PIL image."""
    import torch

    index = select_frame_index(int(video.shape[2]), frame)
    with torch.no_grad():
        plane = video[0, :, index].detach()
        factors, bias = _wan22_rgb()
        weight = torch.tensor(factors, device=plane.device, dtype=plane.dtype).transpose(0, 1)
        bias_t = torch.tensor(bias, device=plane.device, dtype=plane.dtype)
        rgb = torch.nn.functional.linear(plane.movedim(0, -1), weight, bias=bias_t)
        image = _preview_to_image(rgb, do_scale=True)
    return _fit_preview(image, max_size)


def _load_device_and_tight():
    try:
        import comfy.model_management as mm

        device = mm.get_torch_device()
        free = mm.get_free_memory(device)
        tight = free < _VRAM_TIGHT_BYTES
        return device, tight
    except Exception:
        return None, True


def _tiny_vae_path(name):
    import folder_paths

    path = folder_paths.get_full_path("vae_approx", name)
    if not path:
        raise FileNotFoundError(f"tiny VAE {name} was not found in models/vae_approx")
    return path


def load_tiny_vae(name):
    """Load and cache a TAEHV / taew2_2 decoder from models/vae_approx."""
    cached = _TINY_VAE_CACHE.get(name)
    if cached is not None:
        return cached
    path = _tiny_vae_path(name)
    loaded = None
    try:
        import comfy.utils
        from comfy.sd import VAE

        loaded = VAE(comfy.utils.load_torch_file(path))
        first = getattr(loaded, "first_stage_model", None)
        if first is not None and hasattr(first, "show_progress_bar"):
            first.show_progress_bar = False
    except Exception:
        loaded = None
    if loaded is None:
        import torch
        from comfy.taesd.taehv import TAEHV

        weights = None
        try:
            import comfy.utils

            weights = comfy.utils.load_torch_file(path)
        except Exception:
            if str(path).endswith(".safetensors"):
                from safetensors.torch import load_file

                weights = load_file(path)
            else:
                weights = torch.load(path, map_location="cpu", weights_only=True)
        channels = 48
        if isinstance(weights, dict) and "decoder.1.weight" in weights:
            channels = int(weights["decoder.1.weight"].shape[1])
        model = TAEHV(latent_channels=channels, latent_format=None)
        model.load_state_dict(weights, strict=False)
        model.requires_grad_(False)
        model.to("cpu")
        loaded = model
    _TINY_VAE_CACHE[name] = loaded
    return loaded


def _module_to(module, device):
    if hasattr(module, "first_stage_model"):
        target = module.first_stage_model
        if hasattr(target, "to"):
            target.to(device)
        if hasattr(module, "device"):
            module.device = device
        return
    if hasattr(module, "to"):
        module.to(device)


def _decode_tiny(module, latent):
    if hasattr(module, "decode") and hasattr(module, "first_stage_model"):
        pixels = module.decode(latent)
        return pixels
    decode = getattr(module, "decode", None)
    if decode is None and hasattr(module, "first_stage_model"):
        decode = module.first_stage_model.decode
    if decode is None:
        raise RuntimeError("tiny VAE has no decode method")
    return decode(latent)


def _preview_rgb_from_decode(pixels):
    """Turn a tiny-VAE decode into an ``[H, W, 3]`` frame in 0..1.

    Raw ``TAEHV.decode`` returns ``[B, C, T, H, W]``. ComfyUI ``VAE.decode``
    then moves channels last, so the same clip is ``[B, T, H, W, C]``.
    """
    if pixels.ndim == 5:
        if int(pixels.shape[1]) in (3, 4):
            return pixels[0, :3, -1].movedim(0, -1)
        if int(pixels.shape[-1]) in (3, 4):
            return pixels[0, -1, :, :, :3]
        raise ValueError(f"tiny VAE decode returned shape {tuple(pixels.shape)}")
    if pixels.ndim == 4:
        if int(pixels.shape[1]) in (3, 4):
            return pixels[0, :3].movedim(0, -1)
        if int(pixels.shape[-1]) in (3, 4):
            return pixels[0, :, :, :3]
        raise ValueError(f"tiny VAE decode returned shape {tuple(pixels.shape)}")
    raise ValueError(f"tiny VAE decode returned shape {tuple(pixels.shape)}")


def decode_tiny_vae(video, frame, max_size, tiny_vae_name):
    """Decode one latent frame with a cached tiny VAE. Returns a PIL image."""
    import torch

    index = select_frame_index(int(video.shape[2]), frame)
    sl = video[:1, :, index : index + 1].detach()
    module = load_tiny_vae(tiny_vae_name)
    device, tight = _load_device_and_tight()
    if device is None:
        device = sl.device
    use_gpu = getattr(device, "type", str(device)) not in ("cpu", "mps")
    moved = False
    try:
        if use_gpu:
            _module_to(module, device)
            moved = True
            sl = sl.to(device=device)
        else:
            _module_to(module, "cpu")
            sl = sl.to(device="cpu")
        with torch.no_grad():
            pixels = _decode_tiny(module, sl)
        rgb = _preview_rgb_from_decode(pixels)
        image = _preview_to_image(rgb, do_scale=False)
        return _fit_preview(image, max_size)
    finally:
        if moved and tight:
            try:
                _module_to(module, "cpu")
            except Exception:
                pass
            try:
                import comfy.model_management as mm

                mm.soft_empty_cache()
            except Exception:
                pass


def render_preview(video, preview, tiny_vae, frame, max_size, filenames=None):
    mode = preview
    tae_name = resolve_tiny_vae_name(tiny_vae, filenames)
    if mode == "Auto":
        mode = "Tiny VAE" if tae_name else "Latent2RGB"
    if mode == "Tiny VAE":
        if not tae_name:
            _warn_once(
                "tiny-vae-missing",
                "Devil MAGI-2 Preview Sampler: no tiny VAE in models/vae_approx; using Latent2RGB.",
            )
            mode = "Latent2RGB"
        else:
            try:
                return decode_tiny_vae(video, frame, max_size, tae_name)
            except Exception as exc:
                if preview == "Auto":
                    _warn_once(
                        "tiny-vae-failed",
                        f"Devil MAGI-2 Preview Sampler: tiny VAE preview failed ({exc}); using Latent2RGB.",
                    )
                    mode = "Latent2RGB"
                else:
                    raise
    if mode == "Latent2RGB":
        return decode_latent2rgb(video, frame, max_size)
    raise ValueError(f"unknown preview mode {preview}")


def _progress_bar(total):
    try:
        from comfy.utils import ProgressBar

        return ProgressBar(total)
    except Exception:
        return None


def _call_sample(inner, model, sigmas, extra_args, callback, noise, latent_image, denoise_mask, disable_pbar):
    kwargs = {
        "model_wrap": model,
        "sigmas": sigmas,
        "extra_args": extra_args,
        "callback": callback,
        "noise": noise,
        "latent_image": latent_image,
        "denoise_mask": denoise_mask,
        "disable_pbar": disable_pbar,
    }
    sample = inner.sample
    try:
        signature = inspect.signature(sample)
    except (TypeError, ValueError):
        return sample(model, sigmas, extra_args, callback, noise, latent_image, denoise_mask, disable_pbar)
    params = signature.parameters
    if any(item.kind == inspect.Parameter.VAR_KEYWORD for item in params.values()):
        accepted = {}
        if "model_wrap" in params:
            accepted["model_wrap"] = model
        elif "model" in params:
            accepted["model"] = model
        else:
            return sample(model, sigmas, extra_args, callback, noise, latent_image, denoise_mask, disable_pbar)
        for key in ("sigmas", "extra_args", "callback", "noise", "latent_image", "denoise_mask", "disable_pbar"):
            if key in params:
                accepted[key] = kwargs[key]
        return sample(**accepted)
    accepted = {}
    if "model_wrap" in params:
        accepted["model_wrap"] = model
    elif "model" in params:
        accepted["model"] = model
    for key in ("sigmas", "extra_args", "callback", "noise", "latent_image", "denoise_mask", "disable_pbar"):
        if key in params:
            accepted[key] = kwargs[key]
    if accepted:
        try:
            return sample(**accepted)
        except TypeError:
            pass
    return sample(model, sigmas, extra_args, callback, noise, latent_image, denoise_mask, disable_pbar)


class PreviewSampler:
    """SAMPLER wrapper that adds live MAGI-2 previews and leaves samples unchanged."""

    def __init__(self, inner, preview, tiny_vae, preview_every, frame, max_size):
        self.inner = inner
        self.preview = preview
        self.tiny_vae = tiny_vae
        self.preview_every = max(1, int(preview_every))
        self.frame = frame
        self.max_size = int(max_size)
        self._preview_failed = False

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
        layout = magi2_layout(model_wrap)
        if layout is None:
            _warn_once(
                "missing-layout",
                "Devil MAGI-2 Preview Sampler: model has no vid_shape/n_vid; sampling with no preview.",
            )
            return _call_sample(
                self.inner,
                model_wrap,
                sigmas,
                extra_args,
                callback,
                noise,
                latent_image,
                denoise_mask,
                disable_pbar,
            )

        vid_shape, n_vid = layout
        try:
            total_guess = max(1, int(len(sigmas) - 1))
        except Exception:
            total_guess = 1
        progress = _progress_bar(total_guess)
        wrapper = self

        def preview_callback(step, x0, x, total_steps):
            try:
                every = wrapper.preview_every
                last = int(step) >= int(total_steps) - 1
                if (not wrapper._preview_failed) and (int(step) % every == 0 or last):
                    video = unpack_video_latent(x0, n_vid, vid_shape)
                    image = render_preview(
                        video,
                        wrapper.preview,
                        wrapper.tiny_vae,
                        wrapper.frame,
                        wrapper.max_size,
                    )
                    if progress is not None:
                        progress.update_absolute(
                            int(step) + 1,
                            int(total_steps),
                            ("JPEG", image, int(wrapper.max_size)),
                        )
                elif progress is not None:
                    progress.update_absolute(int(step) + 1, int(total_steps), None)
            except Exception as exc:
                if not wrapper._preview_failed:
                    wrapper._preview_failed = True
                    _warn_once(
                        "preview-error",
                        f"Devil MAGI-2 Preview Sampler: preview failed ({exc}); sampling continues.",
                    )
            if callback is not None:
                callback(step, x0, x, total_steps)

        return _call_sample(
            self.inner,
            model_wrap,
            sigmas,
            extra_args,
            preview_callback,
            noise,
            latent_image,
            denoise_mask,
            disable_pbar,
        )


def wrap_sampler(sampler, preview="Auto", tiny_vae="Auto", preview_every=1, frame="Middle", max_size=512):
    if preview == "Off":
        return sampler
    return PreviewSampler(sampler, preview, tiny_vae, preview_every, frame, max_size)


class DevilMAGI2PreviewSampler:
    CATEGORY = "Devil Nodes/MAGI-2"
    DESCRIPTION = (
        "Wrap a core SAMPLER so MAGI-2 sampling can show a live step preview. "
        "Connect KSamplerSelect to this node, then connect the SAMPLER output "
        "to MAGI-2 Sampler. Previews stay on even when ComfyUI was started "
        "without --preview-method."
    )
    SEARCH_ALIASES = [
        "magi-2",
        "magi2",
        "preview sampler",
        "live preview",
        "taew2_2",
    ]
    RETURN_TYPES = ("SAMPLER",)
    RETURN_NAMES = ("SAMPLER",)
    FUNCTION = "wrap"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "sampler": ("SAMPLER",),
                "preview": (PREVIEW_MODES, {"default": "Auto"}),
                "tiny_vae": (tiny_vae_choices(), {"default": TINY_VAE_AUTO}),
                "preview_every": ("INT", {"default": 1, "min": 1, "max": 64, "step": 1}),
                "frame": (FRAME_CHOICES, {"default": "Middle"}),
                "max_size": ("INT", {"default": 512, "min": 64, "max": 2048, "step": 8}),
            }
        }

    def wrap(self, sampler, preview="Auto", tiny_vae="Auto", preview_every=1, frame="Middle", max_size=512):
        return (wrap_sampler(sampler, preview, tiny_vae, preview_every, frame, max_size),)


NODE_CLASS_MAPPINGS = {
    NODE_ID: DevilMAGI2PreviewSampler,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    NODE_ID: DISPLAY_NAME,
}

__all__ = [
    "NODE_ID",
    "DISPLAY_NAME",
    "CATEGORY",
    "DevilMAGI2PreviewSampler",
    "PreviewSampler",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "unpack_video_latent",
    "magi2_layout",
    "wrap_sampler",
    "tiny_vae_choices",
    "reset_preview_state",
]
