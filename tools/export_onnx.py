"""Conversió única dels pesos oficials de Real-ESRGAN a ONNX.

S'executa en un entorn TEMPORAL amb torch (.venv-export), que després s'esborra. L'aplicació
només necessita els .onnx i onnxruntime.

Arquitectures reescrites a partir de les definicions BSD-3 de Real-ESRGAN/BasicSR:
- RRDBNet (RealESRGAN_x4plus): 23 blocs RRDB, 64 canals, creixement 32, ×4.
- SRVGGNetCompact (realesr-general-x4v3): 32 convolucions, 64 canals, PReLU, ×4.
La càrrega és estricta (strict=True): si una clau o una forma no coincideix, la conversió falla.
Els .pth es carreguen amb weights_only=True (no s'executa codi arbitrari del fitxer pickle).

Ús: .venv-export\\Scripts\\python.exe -I tools\\export_onnx.py <carpeta models>
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


class ResidualDenseBlock(nn.Module):
    def __init__(self, nf: int = 64, gc: int = 32) -> None:
        super().__init__()
        self.conv1 = nn.Conv2d(nf, gc, 3, 1, 1)
        self.conv2 = nn.Conv2d(nf + gc, gc, 3, 1, 1)
        self.conv3 = nn.Conv2d(nf + 2 * gc, gc, 3, 1, 1)
        self.conv4 = nn.Conv2d(nf + 3 * gc, gc, 3, 1, 1)
        self.conv5 = nn.Conv2d(nf + 4 * gc, nf, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        x1 = self.lrelu(self.conv1(x))
        x2 = self.lrelu(self.conv2(torch.cat((x, x1), 1)))
        x3 = self.lrelu(self.conv3(torch.cat((x, x1, x2), 1)))
        x4 = self.lrelu(self.conv4(torch.cat((x, x1, x2, x3), 1)))
        x5 = self.conv5(torch.cat((x, x1, x2, x3, x4), 1))
        return x5 * 0.2 + x


class RRDB(nn.Module):
    def __init__(self, nf: int, gc: int = 32) -> None:
        super().__init__()
        self.rdb1 = ResidualDenseBlock(nf, gc)
        self.rdb2 = ResidualDenseBlock(nf, gc)
        self.rdb3 = ResidualDenseBlock(nf, gc)

    def forward(self, x):
        return self.rdb3(self.rdb2(self.rdb1(x))) * 0.2 + x


class RRDBNet(nn.Module):
    def __init__(self, nf: int = 64, nb: int = 23, gc: int = 32) -> None:
        super().__init__()
        self.conv_first = nn.Conv2d(3, nf, 3, 1, 1)
        self.body = nn.Sequential(*[RRDB(nf, gc) for _ in range(nb)])
        self.conv_body = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_up1 = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_up2 = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_hr = nn.Conv2d(nf, nf, 3, 1, 1)
        self.conv_last = nn.Conv2d(nf, 3, 3, 1, 1)
        self.lrelu = nn.LeakyReLU(0.2, inplace=True)

    def forward(self, x):
        feat = self.conv_first(x)
        feat = feat + self.conv_body(self.body(feat))
        feat = self.lrelu(self.conv_up1(F.interpolate(feat, scale_factor=2, mode="nearest")))
        feat = self.lrelu(self.conv_up2(F.interpolate(feat, scale_factor=2, mode="nearest")))
        return self.conv_last(self.lrelu(self.conv_hr(feat)))


class SRVGGNetCompact(nn.Module):
    def __init__(self, nf: int = 64, nc: int = 32, upscale: int = 4) -> None:
        super().__init__()
        self.upscale = upscale
        layers: list[nn.Module] = [nn.Conv2d(3, nf, 3, 1, 1), nn.PReLU(num_parameters=nf)]
        for _ in range(nc):
            layers += [nn.Conv2d(nf, nf, 3, 1, 1), nn.PReLU(num_parameters=nf)]
        layers.append(nn.Conv2d(nf, 3 * upscale * upscale, 3, 1, 1))
        self.body = nn.ModuleList(layers)
        self.upsampler = nn.PixelShuffle(upscale)

    def forward(self, x):
        out = x
        for layer in self.body:
            out = layer(out)
        return self.upsampler(out) + F.interpolate(x, scale_factor=self.upscale, mode="nearest")


MODELS = {
    "realesr-general-x4v3": ("realesr-general-x4v3.pth", SRVGGNetCompact, "params"),
    "realesrgan-x4plus": ("RealESRGAN_x4plus.pth", RRDBNet, "params_ema"),
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(models_dir: Path) -> None:
    manifest = json.loads((models_dir / "MANIFEST.json").read_text("utf-8"))
    torch.manual_seed(0)
    probe = torch.rand(1, 3, 64, 80)
    for name, (fname, cls, key) in MODELS.items():
        src = models_dir / fname
        expected = manifest["fitxers"][fname]["sha256"]
        if sha256(src) != expected:
            raise SystemExit(f"{fname}: el SHA-256 no coincideix amb el manifest")
        ckpt = torch.load(src, map_location="cpu", weights_only=True)
        state = ckpt[key] if key in ckpt else ckpt
        net = cls()
        net.load_state_dict(state, strict=True)
        net.eval()
        with torch.no_grad():
            ref = net(probe).numpy()
        out = models_dir / f"{name}.onnx"
        torch.onnx.export(
            net, (probe,), str(out), input_names=["input"], output_names=["output"], opset_version=17,
            dynamic_axes={"input": {2: "h", 3: "w"}, "output": {2: "h4", 3: "w4"}}, dynamo=False,
        )
        np.save(models_dir / f"{name}.probe_in.npy", probe.numpy())
        np.save(models_dir / f"{name}.probe_out.npy", ref)
        manifest.setdefault("onnx", {})[out.name] = {
            "origen": fname, "arquitectura": cls.__name__, "opset": 17, "torch": torch.__version__,
            "bytes": out.stat().st_size, "sha256": sha256(out),
        }
        print(f"{name}: {sum(p.numel() for p in net.parameters()):,} paràmetres -> {out.name} ({out.stat().st_size / 1e6:.1f} MB)")
    (models_dir / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
