"""Train this app's own dish model, one of the food scanner's two, and export it for the browser.

Fine-tunes an ImageNet-trained EfficientNet-B0 (or MobileNetV3-Large) on Food-101, a public dataset
of 101,000 photos of 101 dishes, then exports it to ONNX so the app can run it on the phone with
ONNX Runtime Web. Your photos never leave the phone.

Run it on a GPU, like Google Colab's free T4 (see food_model_colab.ipynb):

    python train_food_model.py --epochs 6 --out-dir food_model

It writes, in --out-dir:
    model.onnx     the model, with its weights stored compactly for the browser
    labels.json    the dish each output means, in order
    metrics.json   how accurate it is on Food-101's 25,250 test photos

Food-101's photos belong to the people who took them. Its licence allows scientific fair use, and anything
more needs their permission, so train on photos you have the rights to before making money from the app.

Teach it more foods by adding folders of your own photos, one folder per food, named like the
labels in gym_tracker/data/dishes.csv (chicken_breast, white_rice, banana and so on):

    python train_food_model.py --extra-dir my_food_photos

`--dry-run` trains a tiny model on random images in a minute on a CPU, to check everything works.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torchvision
from torch.utils.data import ConcatDataset, DataLoader, Dataset, Subset
from torchvision import datasets
from torchvision import transforms as T

IMAGE_SIZE = 224
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
ARCHS = {
    "efficientnet_b0": ("efficientnet_b0", "EfficientNet_B0_Weights"),
    "mobilenet_v3_large": ("mobilenet_v3_large", "MobileNet_V3_Large_Weights"),
}


# ---------- data ----------


def transforms(train: bool) -> T.Compose:
    if train:
        return T.Compose(
            [
                T.RandomResizedCrop(IMAGE_SIZE, scale=(0.35, 1.0)),
                T.RandomHorizontalFlip(),
                T.TrivialAugmentWide(),
                T.ToTensor(),
                T.Normalize(MEAN, STD),
            ]
        )
    # The app does exactly this before running the model: see food-scan.mjs
    return T.Compose([T.Resize(256), T.CenterCrop(IMAGE_SIZE), T.ToTensor(), T.Normalize(MEAN, STD)])


class Relabelled(Dataset):
    """A dataset whose labels are shifted, so extra folders come after Food-101's classes."""

    def __init__(self, base: Dataset, offset: int):
        self.base, self.offset = base, offset

    def __len__(self) -> int:
        return len(self.base)

    def __getitem__(self, index):
        image, label = self.base[index]
        return image, label + self.offset


def split_indices(targets, test_share: float, seed: int = 0):
    """Split each class's images into train and test, the same way every time."""
    by_class = {}
    for index, label in enumerate(targets):
        by_class.setdefault(label, []).append(index)
    rng = random.Random(seed)
    train, test = [], []
    for indices in by_class.values():
        rng.shuffle(indices)
        cut = max(1, int(len(indices) * test_share))
        test += indices[:cut]
        train += indices[cut:]
    return train, test


def load_data(args):
    """Training and test sets, and the class names in output order."""
    if args.dry_run:
        classes = [f"dish_{i:03d}" for i in range(args.dry_run_classes)]
        size = (3, 64, 64)
        train = datasets.FakeData(256, size, len(classes), transform=transforms(True), random_offset=1)
        test = datasets.FakeData(64, size, len(classes), transform=transforms(False), random_offset=2)
        return train, test, classes

    root = Path(args.data_dir)
    train = datasets.Food101(root, split="train", transform=transforms(True), download=True)
    test = datasets.Food101(root, split="test", transform=transforms(False), download=True)
    classes = list(train.classes)

    if args.extra_dir:
        plain = datasets.ImageFolder(args.extra_dir)
        clash = sorted(set(plain.classes) & set(classes))
        if clash:
            raise SystemExit(f"These extra folders have the same names as Food-101 classes: {clash}")
        train_idx, test_idx = split_indices(plain.targets, test_share=0.2)
        extra_train = Subset(datasets.ImageFolder(args.extra_dir, transform=transforms(True)), train_idx)
        extra_test = Subset(datasets.ImageFolder(args.extra_dir, transform=transforms(False)), test_idx)
        # Repeat small folders so each extra class is seen about as often as a Food-101 class (750 photos)
        per_class = max(1, len(train_idx) // max(1, len(plain.classes)))
        repeats = max(1, min(10, 750 // per_class))
        train = ConcatDataset([train] + [Relabelled(extra_train, len(classes))] * repeats)
        test = ConcatDataset([test, Relabelled(extra_test, len(classes))])
        classes += plain.classes
        print(f"Added {len(plain.classes)} classes from {args.extra_dir}: {', '.join(plain.classes)}")
    return train, test, classes


# ---------- model ----------


def build_model(arch: str, num_classes: int, pretrained: bool) -> nn.Module:
    builder, weights_name = ARCHS[arch]
    weights = getattr(torchvision.models, weights_name).DEFAULT if pretrained else None
    model = getattr(torchvision.models, builder)(weights=weights)
    last = model.classifier[-1]
    model.classifier[-1] = nn.Linear(last.in_features, num_classes)
    return model


def evaluate(model: nn.Module, loader: DataLoader, device: torch.device, num_classes: int):
    """Top-1 and top-5 accuracy, and top-1 for each class."""
    model.eval()
    correct1 = correct5 = total = 0
    per_class_hits = torch.zeros(num_classes)
    per_class_total = torch.zeros(num_classes)
    with torch.no_grad(), torch.autocast(device.type, enabled=device.type == "cuda"):
        for images, labels in loader:
            images = images.to(device, non_blocking=True).to(memory_format=torch.channels_last)
            labels = labels.to(device, non_blocking=True)
            top5 = model(images).float().topk(min(5, num_classes), dim=1).indices
            hit1 = top5[:, 0] == labels
            correct1 += hit1.sum().item()
            correct5 += (top5 == labels[:, None]).any(dim=1).sum().item()
            total += labels.numel()
            per_class_total.index_add_(0, labels.cpu(), torch.ones(labels.numel()))
            per_class_hits.index_add_(0, labels.cpu(), hit1.float().cpu())
    per_class = (per_class_hits / per_class_total.clamp(min=1)).tolist()
    return correct1 / max(1, total), correct5 / max(1, total), per_class


def train(args) -> None:
    torch.manual_seed(args.seed)
    random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cpu" and not args.dry_run:
        print("No GPU found. This will be very slow. On Colab: Runtime > Change runtime type > T4 GPU.")
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    train_set, test_set, classes = load_data(args)
    print(f"{len(train_set):,} training photos, {len(test_set):,} test photos, {len(classes)} classes, on {device}")
    loader_args = {"batch_size": args.batch_size, "num_workers": args.workers, "pin_memory": device.type == "cuda"}
    train_loader = DataLoader(
        train_set, shuffle=True, drop_last=True, persistent_workers=args.workers > 0, **loader_args
    )
    test_loader = DataLoader(test_set, shuffle=False, **loader_args)

    model = build_model(args.arch, len(classes), pretrained=not args.dry_run).to(device)
    model = model.to(memory_format=torch.channels_last)
    head = list(model.classifier.parameters())
    head_ids = {id(p) for p in head}
    body = [p for p in model.parameters() if id(p) not in head_ids]
    optimizer = torch.optim.AdamW(
        [{"params": body, "lr": args.lr * 0.5}, {"params": head, "lr": args.lr}], weight_decay=args.weight_decay
    )
    steps = args.epochs * len(train_loader)
    warmup = min(len(train_loader), max(1, steps // 20))
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lambda step: (
            (step + 1) / warmup
            if step < warmup
            else 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, steps - warmup)))
        ),
    )
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")
    loss_fn = nn.CrossEntropyLoss(label_smoothing=0.1)

    start_epoch, best = 0, -1.0
    checkpoint = out / "checkpoint.pt"
    if args.resume and checkpoint.exists():
        state = torch.load(checkpoint, map_location=device)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
        start_epoch, best = state["epoch"] + 1, state["best"]
        print(f"Resuming after epoch {start_epoch}")

    for epoch in range(start_epoch, args.epochs):
        model.train()
        began, seen, running = time.time(), 0, 0.0
        for step, (images, labels) in enumerate(train_loader):
            images = images.to(device, non_blocking=True).to(memory_format=torch.channels_last)
            labels = labels.to(device, non_blocking=True)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                loss = loss_fn(model(images), labels)
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            seen += labels.numel()
            running += loss.item() * labels.numel()
            if step % 100 == 0:
                rate = seen / max(1e-6, time.time() - began)
                print(
                    f"  epoch {epoch + 1} step {step}/{len(train_loader)} "
                    f"loss {running / seen:.3f} ({rate:.0f} photos/s)"
                )
        top1, top5, _ = evaluate(model, test_loader, device, len(classes))
        print(f"Epoch {epoch + 1}/{args.epochs}: test top-1 {top1:.1%}, top-5 {top5:.1%} ({time.time() - began:.0f} s)")
        if top1 > best:
            best = top1
            torch.save(model.state_dict(), out / "best.pt")
        torch.save(
            {
                "model": model.state_dict(),
                "optimizer": optimizer.state_dict(),
                "scheduler": scheduler.state_dict(),
                "epoch": epoch,
                "best": best,
            },
            checkpoint,
        )

    model.load_state_dict(torch.load(out / "best.pt", map_location=device))
    top1, top5, per_class = evaluate(model, test_loader, device, len(classes))
    export(model.cpu().eval(), classes, out, args, top1, top5, per_class, test_set)


# ---------- export ----------


def export_onnx(model: nn.Module, path: Path) -> None:
    dummy = torch.randn(1, 3, IMAGE_SIZE, IMAGE_SIZE)
    kwargs = dict(input_names=["image"], output_names=["logits"], opset_version=18)
    try:
        torch.onnx.export(model, (dummy,), str(path), dynamo=True, external_data=False, **kwargs)
    except Exception as error:  # older PyTorch, or the new exporter can't handle something
        print(f"Falling back to the TorchScript exporter ({type(error).__name__}: {error})")
        torch.onnx.export(model, (dummy,), str(path), dynamo=False, **kwargs)


def store_weights_as_float16(source: Path, target: Path) -> None:
    """Halve the file size: keep big weights as float16 and convert them back to float32 when loading.

    The maths still runs in float32, so accuracy is the same in practice.
    """
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    model = onnx.load(str(source))
    graph = model.graph
    casts, kept = [], []
    for weight in graph.initializer:
        array = numpy_helper.to_array(weight)
        if weight.data_type == TensorProto.FLOAT and array.size >= 256:
            half = numpy_helper.from_array(array.astype(np.float16), weight.name + "__fp16")
            kept.append(half)
            casts.append(
                helper.make_node("Cast", [half.name], [weight.name], to=TensorProto.FLOAT, name=weight.name + "__cast")
            )
        else:
            kept.append(weight)
    del graph.initializer[:]
    graph.initializer.extend(kept)
    nodes = list(graph.node)
    del graph.node[:]
    graph.node.extend(casts + nodes)
    onnx.checker.check_model(model)
    onnx.save(model, str(target))


def onnx_accuracy(path: Path, test_set: Dataset, limit: int, seed: int = 0) -> float:
    """Top-1 accuracy of an exported model on a sample of test photos, run with ONNX Runtime."""
    import onnxruntime as ort

    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    indices = list(range(len(test_set)))
    random.Random(seed).shuffle(indices)
    hits = 0
    chosen = indices[:limit]
    for index in chosen:
        image, label = test_set[index]
        logits = session.run(None, {"image": image.unsqueeze(0).numpy()})[0]
        hits += int(logits.argmax() == label)
    return hits / max(1, len(chosen))


def export(model, classes, out: Path, args, top1, top5, per_class, test_set) -> None:
    raw = out / "model-float32.onnx"
    export_onnx(model, raw)
    final = out / "model.onnx"
    store_weights_as_float16(raw, final)
    sample = min(len(test_set), 64 if args.dry_run else args.check_photos)
    check_raw = onnx_accuracy(raw, test_set, sample)
    check_final = onnx_accuracy(final, test_set, sample)
    print(f"ONNX check on {sample} test photos: float32 {check_raw:.1%}, compact {check_final:.1%}")
    if check_final + 0.01 < check_raw:
        print("The compact model lost accuracy, so the float32 one is used instead.")
        final.write_bytes(raw.read_bytes())
    (out / "labels.json").write_text(json.dumps(classes, indent=0))
    metrics = {
        "arch": args.arch,
        "dataset": "dry run (random images)"
        if args.dry_run
        else "Food-101" + (f" + {args.extra_dir}" if args.extra_dir else ""),
        "classes": len(classes),
        "image_size": IMAGE_SIZE,
        "epochs": args.epochs,
        "top1": round(top1, 4),
        "top5": round(top5, 4),
        "onnx_check_top1": round(check_final, 4),
        "model_mb": round(final.stat().st_size / 1e6, 1),
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "per_class_top1": {name: round(value, 3) for name, value in zip(classes, per_class)},
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1))
    print(
        f"Done: top-1 {top1:.1%}, top-5 {top5:.1%}. "
        f"Files in {out}: model.onnx ({metrics['model_mb']} MB), labels.json, metrics.json"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--arch", choices=sorted(ARCHS), default="efficientnet_b0")
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=96)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=0.05)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--data-dir", default="data", help="Where Food-101 is downloaded (about 5 GB)")
    parser.add_argument("--extra-dir", help="Folders of your own photos, one per food, to add as classes")
    parser.add_argument("--out-dir", default="food_model")
    parser.add_argument("--check-photos", type=int, default=1000, help="Test photos to check the exported model on")
    parser.add_argument("--resume", action="store_true", help="Carry on from the last finished epoch")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true", help="Tiny run on random images to check the code works")
    parser.add_argument("--dry-run-classes", type=int, default=101)
    args = parser.parse_args()
    if args.dry_run:
        args.epochs, args.batch_size, args.workers = min(args.epochs, 1), 16, 0
    train(args)


if __name__ == "__main__":
    main()
