# Changelog

## 1.5.1 - 2026-12-31

- Devil MAGI-2 Video RefMod Create is an output node, so queueing a prompt runs it and writes the RefMod even when nothing is connected to its outputs. The RefMod and label outputs still work.
- Create size options are orientation-neutral pixel budgets: Full (0.46 MP), Compressed (0.23 MP), Compressed (0.11 MP), and Compressed (0.06 MP). The budgets and the Full default are unchanged. The tooltip says the source aspect ratio is preserved. Workflows saved with the 1.5.0 labels (`Full ~896x512 area` and the Compressed `~WxH area` names) still validate and run, and existing RefMod files still load.
- MAGI-2 Video RefMod file opens stay inside ComfyUI input, output, and temp folders, `models/devil_magi2_refmods`, and this pack's temp subfolder. Paths are resolved with `realpath` and a `commonpath` check, so a symlink that leaves those folders is rejected. Load still takes a basename only. Placeholder spec entries such as `video_1` that are not real files keep working.
- Workflow Helper downloads resolve each request host, including every redirect hop, and refuse loopback, private, link-local, multicast, reserved, unspecified, and carrier-grade NAT addresses. Public Hugging Face, Civitai, B2, and other public URLs still download, and token handling is unchanged.

## 1.5.0 - 2026-12-30

- Add Devil MAGI-2 Video RefMod Create, Load, Apply, and Devil MAGI-2 Reference Control, under Devil Nodes/MAGI-2. Create trims a VIDEO to 2-30 s, encodes it through the installed MAGI-2-ComfyUI Reference Media and Encode References nodes, and writes `models/devil_magi2_refmods/<name>.safetensors` with the trimmed mp4, video latents, optional audio latents, and metadata (`devil-magi2-video-refmod` version 1). Load picks up to 4 files, each with strength 0-1. Apply merges those RefMods into `MAGI2_REF_SPEC` and `MAGI2_REF_LATENTS`, keeps incoming images/videos/audio, replaces `<name>` with `video_N`, and softens a video latent when strength is below 1. Reference Control takes any `MAGI2_REF_LATENTS`, with per-video strength, drop, and an experimental latent-frame trim that also cuts paired audio. Official MAGI-2 limits stay in force: 10 videos, 2-30 s each, 60 s total. devil-nodes still loads when MAGI-2-ComfyUI is missing; Create and Apply then raise a clear error naming the missing pack.
- Devil MAGI-2 Preview Sampler loads a non-safetensors tiny VAE with `torch.load(..., weights_only=True)`.

## 1.4.1 - 2026-12-29

- Add Devil MAGI-2 Resolution Selector, under Devil Nodes/MAGI-2. Pick an official MAGI-2 aspect ratio (`16:9 (Wide)`, `9:16 (Vertical)`, `4:3`, `3:4`, `1:1 (Square)`, `21:9 (Cinematic)`), then Quick test, Good, or Best. Outputs are width, height, and a `WxH` label. Good and Best copy SandAI-org/MAGI-2 `SIZES` 540p and 720p. Quick test is 640x352 / 352x640 for 16:9 / 9:16, and 576x432, 432x576, 480x480, 672x288 for the other ratios (~0.22 MP, both sides multiples of 16).

## 1.4.0 - 2026-12-29

- Add Devil MAGI-2 Preview Sampler, under Devil Nodes/MAGI-2. It takes a core SAMPLER (KSamplerSelect and similar) and returns a SAMPLER that draws a live step preview while MAGI-2 Sampler runs. MAGI-2's optional SAMPLER input otherwise calls the connected sampler with no callback, so no preview appears. Wiring: KSamplerSelect → Devil MAGI-2 Preview Sampler → MAGI-2 Sampler SAMPLER input. Auto preview uses madebyollin `taew2_2` from `models/vae_approx` when that file is present, otherwise Wan 2.2 Latent2RGB. Requires the alisson-anjos MAGI-2-ComfyUI pack. Sampling output is unchanged.

## 1.3.3 - 2026-12-19

- Fresh patch release carrying the 1.3.2 `NODE_CLASS_MAPPINGS` registration fix for Devil H3 Ref2VA Encode + LoRA (CodecOPSD).

## 1.3.2 - 2026-12-11

- Devil H3 Ref2VA Encode + LoRA is registered in `NODE_CLASS_MAPPINGS` with Favorite, Workflow Helper, and Workflow Note. ComfyUI calls a V3 entry point only when that dict is missing, so on 1.3.1 the node never appeared. The class stays a V3 `io.ComfyNode`; the mapping key is the schema node id `DevilH3Ref2VAEncodeLoRA`, and ComfyUI reads the menu title from the schema. If the Ref2VA import fails, the other nodes still load and the log prints one `[devil-nodes]` line. The codec reader is still imported only when a run needs codec pruning, and a missing wheel still raises with the pip install command.

## 1.3.1 - 2026-12-11

- Devil H3 Ref2VA Encode + LoRA no longer depends on a GitHub wheel URL. `codecopsd-codec` stays a separate install. The missing-wheel error prints `pip install https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.0/codecopsd_codec-0.1.0-cp310-abi3-linux_x86_64.whl` and mentions the Linux aarch64 and Windows AMD64 wheels. The node still registers without the wheel. macOS is still unsupported for codec pruning.
- The condition re-encode runs in-process with PyAV (`av`) and libx264, using the same preset, crf, gop, fps, pixel format, and x264 parameters as the 1.3.0 ffmpeg command, including one thread per two macroblock rows. `imageio-ffmpeg` 0.7.0 remains for reference-video decode. PyYAML is no longer a dependency. The codec pruning settings are Python dicts with the same values as the YAML files.

## 1.3.0 - 2026-12-11

- Add Devil H3 Ref2VA Encode + LoRA (CodecOPSD), under Devil Nodes/H3. One node applies the CodecOPSD Ref2VA LoRA and runs the Ref2VA encode. Outputs are the patched model, the positive conditioning, and the latent. `None` in the LoRA list passes the model through.
- The CodecOPSD Ref2VA code is vendored under `py/codecopsd/` (research use only; commercial use needs a license from the authors). `codec.py` and the YAML configs are unchanged. The codec reader is `codecopsd-codec` (Linux and Windows wheels; no macOS build). The node still registers without that wheel and raises when codec pruning runs.
- Python requirement is 3.10 or newer. Dependencies add imageio-ffmpeg 0.7.0, PyYAML, safetensors, and huggingface_hub. The codec wheel is installed only on Linux x86_64, Linux aarch64, and Windows AMD64.
- Example workflow: `example_workflows/devil_h3_anime_karate_turbo4.json`, the CodecOPSD turbo4 graph with the LoRA merged into this node and ComfyUI's Save Video left in place.

## 1.2.0 - 2026-11-27

- Add Workflow Note and Workflow Note Tile. The note is saved in the workflow: title, subtitle, author, a Markdown how-to, model rows, pack rows, and links. Queueing a prompt does not run it.
- Card, banner, and info tile are three layouts. The tile serializes as Workflow Note Tile, opens the full note, and can be resized from the grip or with the arrow keys.
- Model rows are plain download links. Check files marks each file found or missing, including extra model folders and the clip / unet folder aliases. A single subfolder match can be applied to the loaders in the graph.
- Pack rows can be detected from the graph, including subgraphs. A missing probe class offers Update through ComfyUI Manager or the Registry. devil-nodes is listed with its Registry page.
- Workflow Helper how-to buttons use `[[button: Label | https://url | #color | style]]`. The pill opens in a new tab. Styles are link, download, read more, and plain. A download button can show a size badge. Several buttons on one line sit side by side and wrap.
- The how-to toolbar has **Button**, which asks for the label, URL, color, and style, then inserts that line.
- A pasted Pixaroma button (`pix-note-btnblock` with a download, view-page, read-more, or plain link) is shown as one of these pills. Only its label, link, color, and style are kept.
- The pack description names comfyuidev.com and describes Workflow Note as a guide card with banner and tile layouts.

## 1.1.4 - 2026-11-17

- Workflow Helper Hugging Face downloads work with huggingface_hub 2.2. The progress meter accepts the tqdm methods Xet uses, and the percent does not pass 100 or move backwards.
- A Hugging Face repo link, or a file link whose row name has no model extension, saves the real model file (for example `viggle-image-swap-v0.1-lora.safetensors`) into the chosen folder. A repo with several model files asks for the file link instead of saving a nameless copy. The card row uses that file name for the installed check.

## 1.1.3 - 2026-11-11

- Favorite and Workflow Helper are listed under **Devil Nodes/Utility** in the node menu.

## 1.1.2 - 2026-11-09

- Hugging Face downloads ask `huggingface_hub` for a token (`HF_TOKEN` or `hf auth login`). A gated or refused file tells you to set `HF_TOKEN` or run `hf auth login`, then restart ComfyUI.
- Workflow Helper has a masked Civitai token field. The value stays in this browser and is not saved in the workflow. It is sent only to Civitai.

## 1.1.1 - 2026-11-09

- Model downloads use the Python standard library. Hugging Face tokens still come from the ComfyUI process (`HF_TOKEN`, `HUGGING_FACE_HUB_TOKEN`, `HUGGINGFACE_HUB_TOKEN`) and, when `huggingface_hub` is installed, from `hf auth login`.

## 1.1.0 - 2026-11-09

- Add Workflow Helper: a card saved in the workflow with a title, a Markdown how-to, model rows, custom node packs, and author links. Each model and pack row is marked installed or missing on the ComfyUI that opens the workflow.
- Model Download buttons fetch the row URL (direct http(s), Hugging Face, Civitai, `hf://`, and `b2:` via rclone) into that row's models folder, with progress and errors on the card. Files are written only inside model directories ComfyUI already knows.
- Banner layout shows the title alone, as a label. The pencil opens the editor; the card stays in view mode otherwise.
- The model folder control is a dropdown of every built-in models folder plus any extra folders this ComfyUI reports. A saved folder that is not in that list stays selected.
- The card fills the node body in the classic UI and in Nodes 2.0. Classic mode sizes the card in pixels from the node. Nodes 2.0 stretches the widget grid and keeps the overlay positioning, and the pencil is hit-tested from the screen so Edit and downloads still receive clicks.
- Scan workflow suggests model files selected by loaders in this graph that are not already on the card. Choose which rows to add. The file name and folder are filled in. The URL stays empty until you add one.
- Info tile layout shows a compact button. Clicking it opens the full card, including downloads. The how-to field styles `[teal]`, `[green]`, `[amber]`, and `[glow]` tags and pipe tables.
- Hugging Face tokens are read from the ComfyUI process environment only. Gated downloads use `huggingface_hub` when it is installed, then the `hf` CLI, then HTTPS. The token is sent only to Hugging Face hosts.
- Replace `icon.png` with the official 400×400 pack logo.

## 1.0.1 - 2026-11-08

- New official icon and banner.
- Avoid a Registry scanner false positive on the Favorite keyboard handler. The shortcut listener is still a single stored function, attached when the node is added and detached when it is removed.

## 1.0.0 - 2026-11-08

- Initial release: Favorite, a canvas bookmark node with pan, zoom, offsets, and optional animation.
