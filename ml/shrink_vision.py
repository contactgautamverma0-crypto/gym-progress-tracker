"""Shrink TinyCLIP's photo model from 158 MB to 27 MB, so a phone can download and run it.

TinyCLIP (https://github.com/wkcn/TinyCLIP, MIT) turns a photo or some words into 512 numbers, with
matching photos and words close together. The scanner only needs the photo half on the phone. This
script writes that half as an ONNX model whose weights are 4 bits each instead of 32.

Rounding every weight to the nearest of 16 levels would cost accuracy, so the weights are rounded one
column at a time, and the ones still to come make up for each error, judged on real photos of food.
That's GPTQ (Frantar and others, 2022). The photos are the openly licensed ones in scanner_photos.csv.

    git clone https://github.com/wkcn/TinyCLIP
    git clone https://github.com/codeazura666/malaysian-food-dataset
    # TinyCLIP-ViT-40M-32-Text-19M-LAION400M.pt is linked from TinyCLIP's README
    python shrink_vision.py --tinyclip TinyCLIP --weights TinyCLIP-ViT-40M-32-Text-19M-LAION400M.pt \\
        --photos malaysian-food-dataset --out ../gym_tracker/data/food_model/vision.onnx
"""

from __future__ import annotations

import argparse
import csv
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
from onnx import helper, numpy_helper
from PIL import Image, ImageOps
from torch import nn

HERE = Path(__file__).parent
ARCHITECTURE = "TinyCLIP-ViT-40M-32-Text-19M"
SIZE = 224
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)  # CLIP's own
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
BITS = 4
LEVELS = 2**BITS - 1
GROUP = 32  # each run of 32 weights gets its own scale and zero point
LAYERS = ("q", "k", "v", "out", "fc1", "fc2")


def load_tinyclip(code: str, weights: str):
    sys.path.insert(0, str(Path(code) / "src"))
    warnings.filterwarnings("ignore")
    import open_clip

    return open_clip.create_model(ARCHITECTURE, pretrained=weights).float().eval()


# ---------- Photos, as the app prepares them ----------


def pixels(image: Image.Image) -> np.ndarray:
    values = np.asarray(image, np.float32) / 255
    return ((values - MEAN) / STD).transpose(2, 0, 1)


def open_photo(path: Path) -> Image.Image:
    image = Image.open(path)
    image.draft("RGB", (2 * SIZE, 2 * SIZE))  # big JPEGs open much faster at a smaller size
    return ImageOps.exif_transpose(image).convert("RGB")


def views(path: Path) -> np.ndarray:
    """The two ways the app looks at a photo: its middle square, and all of it squashed into a square."""
    image = open_photo(path)
    width, height = image.size
    side = min(width, height)
    left, top = (width - side) / 2, (height - side) / 2
    middle = image.resize((SIZE, SIZE), Image.BICUBIC, box=(left, top, left + side, top + side), reducing_gap=3)
    whole = image.resize((SIZE, SIZE), Image.BICUBIC, reducing_gap=3)
    return np.stack([pixels(middle), pixels(whole)])


def licensed_photos(folder: str) -> list:
    with open(HERE / "scanner_photos.csv", encoding="utf-8", newline="") as file:
        return [{**row, "path": Path(folder) / row["file"]} for row in csv.DictReader(file)]


# ---------- The photo model, written out plainly so it exports to a small graph ----------


class Block(nn.Module):
    def __init__(self, source):
        super().__init__()
        attention = source.attn
        inner = attention.in_proj_weight.shape[0] // 3
        self.heads, self.head = attention.num_heads, inner // attention.num_heads
        self.norm1, self.norm2 = source.ln_1, source.ln_2
        for index, name in enumerate(("q", "k", "v")):
            part = slice(index * inner, (index + 1) * inner)
            setattr(self, name, self._linear(attention.in_proj_weight[part], attention.in_proj_bias[part]))
        self.out = self._linear(attention.out_proj.weight, attention.out_proj.bias)
        self.fc1, self.fc2 = source.mlp.c_fc, source.mlp.c_proj

    @staticmethod
    def _linear(weight, bias):
        layer = nn.Linear(weight.shape[1], weight.shape[0])
        layer.weight.data, layer.bias.data = weight.data.clone(), bias.data.clone()
        return layer

    def attend(self, x):
        """What goes into the attention's last layer."""
        count = x.shape[1]

        def split(values):
            return values.reshape(-1, count, self.heads, self.head).transpose(1, 2)

        weights = torch.softmax(split(self.q(x)) * self.head**-0.5 @ split(self.k(x)).transpose(-1, -2), -1)
        return (weights @ split(self.v(x))).transpose(1, 2).reshape(-1, count, self.heads * self.head)

    def forward(self, x):
        x = x + self.out(self.attend(self.norm1(x)))
        return x + self.fc2(nn.functional.gelu(self.fc1(self.norm2(x))))


class Vision(nn.Module):
    def __init__(self, tinyclip):
        super().__init__()
        encoder = getattr(tinyclip, "_image_encoder", tinyclip).visual
        places = encoder.positional_embedding.data
        self.patches, self.norm1, self.norm2 = encoder.conv1, encoder.ln_pre, encoder.ln_post
        self.start = nn.Parameter(encoder.class_embedding.data.reshape(1, 1, -1) + places[:1][None])
        self.places = nn.Parameter(places[1:][None])
        self.blocks = nn.ModuleList(Block(block) for block in encoder.transformer.resblocks)
        self.last = nn.Parameter(encoder.proj.data.clone())

    def begin(self, photo):
        x = self.patches(photo).flatten(2).transpose(1, 2) + self.places
        return self.norm1(torch.cat([self.start.expand(x.shape[0], -1, -1), x], 1))

    def end(self, x):
        x = self.norm2(x[:, 0]) @ self.last
        return x / x.norm(dim=-1, keepdim=True)

    def forward(self, photo):
        x = self.begin(photo)
        for block in self.blocks:
            x = block(x)
        return self.end(x)


# ---------- 4-bit weights ----------


def best_scale(group: torch.Tensor):
    """The scale and zero point for each row of weights that lose the least when rounded."""
    low, high = group.min(1).values.clamp(max=0), group.max(1).values.clamp(min=0)
    best = scale = zero = None
    for shrink in torch.linspace(1.0, 0.7, 13):
        s = ((high - low) * shrink / LEVELS).clamp(min=1e-9)
        z = torch.round(-low * shrink / s).clamp(0, LEVELS)
        rounded = ((torch.round(group / s[:, None]) + z[:, None]).clamp(0, LEVELS) - z[:, None]) * s[:, None]
        loss = ((rounded - group) ** 2).sum(1)
        if best is None:
            best, scale, zero = loss, s, z
        else:
            better = loss < best
            best, scale, zero = (torch.where(better, a, b) for a, b in ((loss, best), (s, scale), (z, zero)))
    return scale, zero


def shrink(weight: torch.Tensor, inputs: torch.Tensor, damp: float = 0.01, step: int = 128):
    """GPTQ. inputs is what this layer sees for the photos, which says which errors matter."""
    left = weight.double().clone()
    rows, columns = left.shape
    seen = inputs.reshape(-1, columns).double()
    hessian = seen.T @ seen / len(seen)
    unused = torch.diag(hessian) == 0
    hessian[unused, unused] = 1
    left[:, unused] = 0
    hessian.diagonal().add_(damp * hessian.diagonal().mean())
    inverse = torch.linalg.cholesky(torch.cholesky_inverse(torch.linalg.cholesky(hessian)), upper=True)
    levels = torch.zeros_like(left)
    scales = torch.zeros(rows, -(-columns // GROUP), dtype=torch.double)
    zeros = torch.zeros_like(scales)
    for start in range(0, columns, step):
        stop = min(start + step, columns)
        now = left[:, start:stop].clone()
        near = inverse[start:stop, start:stop]
        errors = torch.zeros_like(now)
        for i in range(stop - start):
            group = (start + i) // GROUP
            if (start + i) % GROUP == 0:
                scales[:, group], zeros[:, group] = best_scale(now[:, i : i + GROUP])
            scale, zero = scales[:, group], zeros[:, group]
            level = (torch.round(now[:, i] / scale) + zero).clamp(0, LEVELS)
            levels[:, start + i] = level
            errors[:, i] = (now[:, i] - (level - zero) * scale) / near[i, i]
            now[:, i:] -= errors[:, i, None] * near[i, i:][None]
        left[:, stop:] -= errors @ inverse[start:stop, stop:]
    group = torch.arange(columns) // GROUP
    back = ((levels - zeros[:, group]) * scales[:, group]).float()
    return levels.byte().numpy(), scales.float().numpy(), zeros.byte().numpy(), back


def shrink_all(vision: Vision, photos: torch.Tensor) -> list:
    """Shrinks the layers in order, so each one makes up for the ones before it."""
    done = []
    with torch.inference_mode():
        x = torch.cat([vision.begin(photos[i : i + 32]) for i in range(0, len(photos), 32)])

        def fix(block, name, inputs):
            layer = getattr(block, name)
            levels, scales, zeros, back = shrink(layer.weight.data, inputs)
            layer.weight.data.copy_(back)
            done.append((back.numpy().T.tobytes(), levels, scales, zeros))

        for number, block in enumerate(vision.blocks, 1):
            y = block.norm1(x)
            for name in ("q", "k", "v"):
                fix(block, name, y)
            y = block.attend(y)
            fix(block, "out", y)
            x = x + block.out(y)
            y = block.norm2(x)
            fix(block, "fc1", y)
            y = nn.functional.gelu(block.fc1(y))
            fix(block, "fc2", y)
            x = x + block.fc2(y)
            print(f"block {number} of {len(vision.blocks)}", flush=True)
    return done


# ---------- The ONNX file ----------


def pairs(levels: np.ndarray) -> np.ndarray:
    """Two 4-bit numbers to a byte, the first in the low half."""
    if levels.shape[-1] % 2:
        levels = np.concatenate([levels, np.zeros((*levels.shape[:-1], 1), np.uint8)], -1)
    return (levels[..., 0::2] | (levels[..., 1::2] << 4)).astype(np.uint8)


def tidy_export(vision: Vision, path: Path) -> onnx.ModelProto:
    with tempfile.TemporaryDirectory() as folder:
        raw, tidy = f"{folder}/raw.onnx", f"{folder}/tidy.onnx"
        with torch.inference_mode():
            example = (torch.zeros(1, 3, SIZE, SIZE),)
            names = {"input_names": ["photo"], "output_names": ["vector"]}
            torch.onnx.export(vision, example, raw, opset_version=17, dynamo=False, **names)
        options = ort.SessionOptions()
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        options.optimized_model_filepath = tidy
        ort.InferenceSession(raw, options, providers=["CPUExecutionProvider"], disabled_optimizers=["MatMulAddFusion"])
        return onnx.load(tidy)


def write(vision: Vision, done: list, path: Path) -> None:
    model = tidy_export(vision, path)
    graph = model.graph
    weights = {tensor.name: tensor for tensor in graph.initializer}
    small = {key: rest for key, *rest in done}  # a layer is found by its weights
    count = 0
    for index, node in enumerate(list(graph.node)):
        if node.op_type != "MatMul" or node.input[1] not in weights:
            continue
        found = small.get(numpy_helper.to_array(weights[node.input[1]]).astype(np.float32).tobytes())
        if found is None:
            continue
        levels, scales, zeros = found
        rows, columns = levels.shape
        name = f"layer{count}"
        graph.initializer.extend(
            [
                numpy_helper.from_array(pairs(levels.reshape(rows, -1, GROUP)), f"{name}_weights"),
                numpy_helper.from_array(scales.reshape(-1), f"{name}_scales"),
                numpy_helper.from_array(pairs(zeros).reshape(-1), f"{name}_zeros"),
            ]
        )
        inputs = [node.input[0], f"{name}_weights", f"{name}_scales", f"{name}_zeros"]
        settings = {"K": columns, "N": rows, "bits": BITS, "block_size": GROUP, "accuracy_level": 4}
        step = helper.make_node("MatMulNBits", inputs, list(node.output), name=name, domain="com.microsoft", **settings)
        graph.node.remove(node)
        graph.node.insert(index, step)
        count += 1
    if count != len(done):
        raise SystemExit(f"Only {count} of {len(done)} layers were found in the exported model.")
    # The first layer cuts the photo into patches. 8 bits each, with a scale for every filter, is plenty.
    for tensor in list(graph.initializer):
        values = numpy_helper.to_array(tensor)
        if values.ndim == 4:
            scale = np.abs(values).reshape(len(values), -1).max(1) / 127
            rounded = np.clip(np.round(values / scale[:, None, None, None]), -127, 127).astype(np.int8)
            parts = {"weights": rounded, "scales": scale.astype(np.float32), "zeros": np.zeros(len(values), np.int8)}
            graph.initializer.extend(numpy_helper.from_array(part, f"patches_{key}") for key, part in parts.items())
            graph.initializer.remove(tensor)
            names = [f"patches_{key}" for key in parts]
            graph.node.insert(0, helper.make_node("DequantizeLinear", names, [tensor.name], axis=0))
    used = {name for node in graph.node for name in node.input}
    for tensor in list(graph.initializer):
        if tensor.name not in used:
            graph.initializer.remove(tensor)
    if not any(opset.domain == "com.microsoft" for opset in model.opset_import):
        model.opset_import.append(helper.make_opsetid("com.microsoft", 1))
    model.producer_name, model.doc_string = "spot-me-bro", "TinyCLIP ViT-40M/32, photo half (MIT, wkcn/TinyCLIP)"
    onnx.save(model, path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tinyclip", required=True, help="a copy of github.com/wkcn/TinyCLIP")
    parser.add_argument("--weights", required=True, help=f"{ARCHITECTURE}-LAION400M.pt")
    parser.add_argument("--photos", required=True, help="a copy of github.com/codeazura666/malaysian-food-dataset")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    tinyclip = load_tinyclip(args.tinyclip, args.weights)
    vision = Vision(tinyclip).eval()
    photos = torch.from_numpy(np.concatenate([views(row["path"]) for row in licensed_photos(args.photos)]))
    with torch.inference_mode():
        before = torch.cat([vision(photos[i : i + 32]) for i in range(0, len(photos), 32)]).numpy()
    print(f"Shrinking with {len(photos)} pictures from {len(photos) // 2} photos")
    write(vision, shrink_all(vision, photos), args.out)

    session = ort.InferenceSession(str(args.out), providers=["CPUExecutionProvider"])
    after = np.concatenate([session.run(None, {"photo": photo[None].numpy()})[0] for photo in photos])
    alike = (before * after).sum(1)
    size = args.out.stat().st_size / 1e6
    print(f"{size:.1f} MB. Alike to the original: {alike.mean():.4f} on average, {alike.min():.4f} at worst")


if __name__ == "__main__":
    main()
