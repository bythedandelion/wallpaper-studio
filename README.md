# Wallpaper Studio

A local Windows app that turns your images into wallpapers (QHD 2560 × 1440 by default) and cleans up duplicate photos. It compares classic and neural upscaling engines side by side and exports PNGs without ever touching the originals.

![Comparator: Lanczos vs Real-ESRGAN at 200 %](docs/img/2-comparador.png)

- **Library**: inventory, explicit crop or padding, and a live preview.
- **Comparator**: compare engines at true 100 %, with both views synchronized. Engines: Lanczos, bicubic and, optionally, Real-ESRGAN on the GPU (DirectML: NVIDIA, AMD or Intel).
- **Batches**: cancellable, with a CSV/JSON report and one-click retry of the images that failed.
- **Duplicates**: finds the same photo at different sizes or compression levels and sends the copies to the Recycle Bin.
- **100 % local**: no telemetry, no cloud, no background services.
- **Honest about upscaling**: the app tells you when the output size does not mean native resolution or recovered detail.

> **Language:** the user interface and the detailed documentation are in Catalan. UI labels are quoted below in Catalan, with an English translation where useful.

**Documentation (Catalan):** [user guide with screenshots](docs/GUIA.md) · [technical decisions](docs/decisions.md) · [benchmark](docs/benchmark.md) · [specification](docs/especificacio.md)

## Requirements

- Windows 10/11 x64.
- Python 3.14, tested with 3.14.4. With the *Python install manager*: `py install 3.14`.
- About 350 MB of disk space for the environment.

## Getting started

Clone the project into a **short path**, such as `C:\WallpaperStudio`. The neural engine does not work from long paths.

```powershell
git clone https://github.com/bythedandelion/wallpaper-studio.git C:\WallpaperStudio
```

From the project folder, in PowerShell:

```powershell
py -3.14 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
```

This installs the pinned versions, only inside `.venv`: Pillow 13.0.0, numpy 2.5.5, PySide6-Essentials 6.12.1, pytest 9.2.0 and pytest-qt 4.5.0.

## Running the app

```powershell
.\.venv\Scripts\python.exe -m wallpaper_studio
```

Or double-click `WallpaperStudio.bat`.

To add it to the Start menu, run:

```powershell
powershell -ExecutionPolicy Bypass -File tools\crea_acces_directe.ps1
```

Then right-click «Wallpaper Studio» in the Start menu to pin it. If there is an `icona.ico` in the project root, it becomes the shortcut, window and taskbar icon (the file is ignored by git).

## Workflow

1. **Library** («Biblioteca»):
   - Click «Tria la carpeta d'origen…» (*choose source folder*), then «Inventaria» (*scan*). Nothing is deleted.
   - Each file is listed with its format, dimensions, aspect ratio, status and exact duplicates (by hash). The status is fit, corrupt, animated, unsupported format or too large.
   - The list shows first the images that already match the target aspect ratio, then those that need crop or padding, and the unfit ones last. This lets you select a whole group with Shift + click.
2. **Approve**: select rows and approve them with **Space**. If the aspect ratio does not match the target, choose **Crop (C)** or **Padding (M)** and adjust the position with the sliders. The preview shows the area that will be discarded, or the padding.
3. **Comparator** («Comparador»): two synchronized views at the same output size.
   - Pick an engine for each view: «Original (píxels sense interpolar)» (*unfiltered pixels*), Lanczos or bicubic, each with or without optional sharpening.
   - Zoom: **F** fits the window (downscaled, not pixel-accurate), **1** is true 100 % (1 image pixel = 1 screen pixel, even with Windows display scaling), and **2/4/8** zoom in further.
   - Drag to pan: both views move together.
   - Under each view you see the engine, the resolution, the time taken and whether a neural reconstruction was used.
4. **Queue and results** («Cua i resultats»):
   - Choose an output folder different from the source folder, review the queue and press «Inicia el lot…» (*start batch*). There is a confirmation step.
   - You can cancel at any time; anything not processed stays "pending".
   - A report `informe-YYYYMMDD-HHMMSS.json` / `.csv` is written to the output folder.
   - When a batch finishes, completed images are unchecked in the Library, while failed or pending ones stay approved. To reprocess only those, change the engine if needed and press «Inicia el lot…» again.
5. **Settings** («Configuració»):
   - Output size: QHD, Full HD, 4K, or custom between 320 × 240 and 7680 × 4320.
   - Default engine, colour policy, padding colour and sharpening (off by default).

Output names: `<name>_<width>x<height>_<engine>.png`. If the file already exists, `_2`, `_3`… is appended. Nothing is ever overwritten.

## Which engine should I use?

According to the [benchmark](docs/benchmark.md), which uses a synthetic test set:
- **Lanczos** for photos and landscapes.
- **Bicubic** for screenshots with text or UI, because it produces fewer halos.
- Keep sharpening off.

The differences are small, so compare them in the comparator with your own images.

The optional neural engine is **not** the default. In the benchmark it only wins on hard edges and JPEG sources. Elsewhere it loses fidelity or shifts colours and line tones. Use it only after comparing it with Lanczos at 100 %.

## Optional neural engine (Real-ESRGAN, local)

It is optional: the app works the same without it.

- Neural outputs are **estimated reconstructions**: they can invent texture or alter edges and patterns.
- They are labelled «NEURONAL» in the UI and in the report.
- Results and recommendation: [docs/benchmark.md](docs/benchmark.md) §6.

**Requirement: the project must be in a short path**, such as `C:\WallpaperStudio`. ONNX Runtime's DLLs fail to load when the path exceeds Windows' classic 260-character limit. In that case the app tells you and the engine shows as «no disponible» (*unavailable*). You do not need to enable Windows long paths.

1. Install ONNX Runtime with DirectML (about 26 MB, only inside `.venv`):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-neural.lock
```

2. Download the official weights (72 MB) and verify them against `models\MANIFEST.json`:

```powershell
.\.venv\Scripts\python.exe -I tools\fetch_models.py
```

3. Convert them to ONNX in a temporary environment with torch. It takes about 800 MB and is deleted afterwards. Use a short path here too:

```powershell
py -3.14 -m venv C:\wsx; C:\wsx\Scripts\python.exe -m pip install torch==2.15.0 onnx==1.23.2 onnxscript==0.7.2; C:\wsx\Scripts\python.exe -I tools\export_onnx.py "$PWD\models"; Remove-Item -Recurse -Force C:\wsx
```

The conversion loads the weights with `weights_only=True` and checks that the architecture matches exactly (`strict=True`). It also updates the `.onnx` hashes in the manifest.

**Resulting engines**: `realesr-general-x4v3` (small) and `realesrgan-x4plus` (large), each on CPU or on the GPU with DirectML.
- Each device is a separate engine, so the device is never switched silently. With DirectML, fallback to the CPU is disabled.
- The neural engine only upscales: on a downscale it returns an error.

**Mixed mode**, for batches with images of different sizes («… per ampliar · Lanczos per reduir», *… to upscale · Lanczos to downscale*):
- It uses the neural engine on images that need upscaling, and Lanczos on those that need downscaling or only cropping.
- You have to choose it explicitly.
- Each image records the engine actually used: in the file name, in the report's `engine_id` column and, in the comparator, as «(mode mixt)».
- If the neural engine is unavailable, mixed mode is unavailable too; it never falls back to Lanczos silently.

Removing the neural engine:

```powershell
.\.venv\Scripts\python.exe -m pip uninstall -y onnxruntime-directml flatbuffers protobuf sympy mpmath
```

```powershell
Get-ChildItem models -Exclude MANIFEST.json | Remove-Item
```

## Duplicates (tab 5)

Finds repeated photos in a folder you choose, even when they have a different size, format or compression.

1. Click «Tria la carpeta…» (*choose folder*), then «Cerca duplicats» (*find duplicates*).
   - Subfolders are included by default.
   - It analyses PNG, JPEG and WebP; other formats (HEIC, RAW…) are skipped and counted.
2. Each group has a **best copy** (highest resolution) and the other photos. Only two kinds are marked automatically:
   - **exact copies** (identical bytes);
   - **the same photo at another size or compression**. The list shows which photo it is a copy of.
3. **Similar** photos (bursts, or versions edited for brightness, colour or crop) appear in the group but are **never marked automatically**. You decide: the panel on the right shows the copy being kept next to the selected one.
4. Click «Envia les marcades a la paperera…» (*send marked to the Recycle Bin*). There is a confirmation step, and:
   - Files go to the **Recycle Bin**, so you can restore them until you empty it.
   - At least **one photo per group** is always kept. The app does not let you mark them all.
   - Right before each deletion, the app checks that the photo has not changed since the scan and that the copy being kept still exists.
   - It only works on local drives. On network or USB drives Windows would delete permanently, so the app refuses.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

GUI tests run on Qt's `offscreen` platform, so no windows open. All test images are generated; no real images are used.

## Benchmark

```powershell
.\.venv\Scripts\python.exe bench\run_benchmark.py
```

```powershell
.\.venv\Scripts\python.exe bench\summarize.py
```

Results and crop sheets are saved to `bench\out\` (not versioned).

The screenshots in the documentation are regenerated from synthetic images with:

```powershell
.\.venv\Scripts\python.exe tools\screenshots.py
```

## Configuration

File: `%LOCALAPPDATA%\WallpaperStudio\config.json`. It holds preferences only, never paths:

```json
{
  "version": 1,
  "settings": {
    "target_key": "qhd",            // qhd | fhd | uhd | custom
    "custom_width": 2560, "custom_height": 1440,
    "engine_id": "lanczos",          // lanczos | bicubic | an installed neural engine, e.g. mixt-realesr-general-x4v3-dml
    "color_policy": "srgb",          // srgb | preserve
    "pad_color": "#000000",
    "sharpen_enabled": false,
    "sharpen_radius": 1.0, "sharpen_percent": 40, "sharpen_threshold": 3,
    "include_subfolders": false
  }
}
```

The comments are for illustration only; the real file is strict JSON. Out-of-range values are corrected on load, and a corrupt file is ignored with a warning.

## Limits and memory

- **Input**: static PNG, JPEG and WebP, up to 120 MP and 300 MB per file.
- **Memory**: resizing needs about 21 MB extra for a QHD output and about 48 MB for 4K (measured). With a 120 MP input, loading and conversion may reach about 1.5–2 GB (an estimate, not measured).
- **Output**: 8-bit-per-channel PNG (RGB or RGBA).
- **Colour**: converted to sRGB and tagged as sRGB by default, or the original profile is kept. Untagged images stay untagged. EXIF and XMP are not copied.

## Uninstalling

1. Close the app.
2. Delete the project folder. This includes `.venv`, and any optional models in `models\`.
3. Delete the configuration:

```powershell
Remove-Item -Recurse "$env:LOCALAPPDATA\WallpaperStudio"
```

Nothing is installed anywhere else: no services, scheduled tasks, startup entries or global packages.

## License

[MIT](LICENSE).

Third-party components are not included in this repository; they are installed or downloaded separately:
- **Pillow** (MIT-CMU), **numpy** (BSD), **PySide6** (LGPL v3), **ONNX Runtime** (MIT).
- **Real-ESRGAN weights** (optional): the Real-ESRGAN code is BSD-3-Clause, but the weights carry no explicit license. `tools/fetch_models.py` downloads them from the project's official releases and verifies their SHA-256.
