"""Train the food scanner's model and export it for the browser.

One model, two answers:
- the dish: which of Food-101's 101 dishes this is (pad thai, pizza, steak...), and
- the foods it can see: which of FoodSeg103's 103 foods are on the plate (rice, chicken, broccoli...),
  so plain gym meals and plates with several foods work too.

It fine-tunes an ImageNet-trained EfficientNet-B0 (or MobileNetV3-Large) on both datasets at once:
Food-101 (101,000 photos, one dish each) and FoodSeg103 (7,118 photos with every food labelled).
Each photo only teaches the answer it has labels for. Then the model is exported to ONNX so the app
can run it on the phone with ONNX Runtime Web. Your photos never leave the phone.

Run it on a GPU, like Google Colab's free T4 (see food_model_colab.ipynb):

    python train_food_model.py --epochs 6 --out-dir food_model

It writes, in --out-dir:
    model.onnx        the model, with its weights stored compactly for the browser
    labels.json       the dish each "dish_logits" output means, in order
    ingredients.json  the food each "ingredient_logits" output means, in order
    metrics.json      how accurate it is on photos it never trained on

Teach it more dishes by adding folders of your own photos, one folder per food, named like the
labels in gym_tracker/food_data.py (chicken_breast, white_rice, banana and so on):

    python train_food_model.py --extra-dir my_food_photos

`--dry-run` trains a tiny model on random images in a minute on a CPU, to check everything works.
`--no-ingredients` trains the dish answer only, on Food-101 alone.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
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
FOODSEG = "EduardoPacheco/FoodSeg103"  # on Hugging Face, Apache 2.0
FOODSEG_NAMES = (
    "candy",
    "egg tart",
    "french fries",
    "chocolate",
    "biscuit",
    "popcorn",
    "pudding",
    "ice cream",
    "cheese butter",
    "cake",
    "wine",
    "milkshake",
    "coffee",
    "juice",
    "milk",
    "tea",
    "almond",
    "red beans",
    "cashew",
    "dried cranberries",
    "soy",
    "walnut",
    "peanut",
    "egg",
    "apple",
    "date",
    "apricot",
    "avocado",
    "banana",
    "strawberry",
    "cherry",
    "blueberry",
    "raspberry",
    "mango",
    "olives",
    "peach",
    "lemon",
    "pear",
    "fig",
    "pineapple",
    "grape",
    "kiwi",
    "melon",
    "orange",
    "watermelon",
    "steak",
    "pork",
    "chicken duck",
    "sausage",
    "fried meat",
    "lamb",
    "sauce",
    "crab",
    "fish",
    "shellfish",
    "shrimp",
    "soup",
    "bread",
    "corn",
    "hamburg",
    "pizza",
    "hanamaki baozi",
    "wonton dumplings",
    "pasta",
    "noodles",
    "rice",
    "pie",
    "tofu",
    "eggplant",
    "potato",
    "garlic",
    "cauliflower",
    "tomato",
    "kelp",
    "seaweed",
    "spring onion",
    "rape",
    "ginger",
    "okra",
    "lettuce",
    "pumpkin",
    "cucumber",
    "white radish",
    "carrot",
    "asparagus",
    "bamboo shoots",
    "broccoli",
    "celery stick",
    "cilantro mint",
    "snow peas",
    "cabbage",
    "bean sprouts",
    "onion",
    "pepper",
    "green beans",
    "French beans",
    "king oyster mushroom",
    "shiitake",
    "enoki mushroom",
    "oyster mushroom",
    "white button mushroom",
    "salad",
    "other ingredients",
)  # fmt: skip  -- mask ids 1 to 103, in order; 0 is the background
INGREDIENTS = [name.lower().replace(" ", "_") for name in FOODSEG_NAMES]


# ---------- data ----------
# Every sample is (image, dish label or -1, multi-hot foods, 1 if the foods are labelled else 0)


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
    # The app does exactly this before running the model: see food-scan.js
    return T.Compose([T.Resize(256), T.CenterCrop(IMAGE_SIZE), T.ToTensor(), T.Normalize(MEAN, STD)])


class Dishes(Dataset):
    """Photos with a dish label only, shifted by `offset` so extra folders come after Food-101's classes."""

    def __init__(self, base: Dataset, offset: int = 0):
        self.base, self.offset = base, offset

    def __len__(self) -> int:
        return len(self.base)

    def __getitem__(self, index):
        image, label = self.base[index]
        return image, label + self.offset, torch.zeros(len(INGREDIENTS)), 0.0


class Ingredients(Dataset):
    """FoodSeg103 photos with every food on them labelled, and no dish label.

    Some photos are over 5,000 pixels wide, so each is shrunk once, here, to 512 pixels and kept in
    memory as a JPEG. Decoding the full photo every epoch would make training much slower.
    """

    def __init__(self, split, transform, size: int = 512):
        from concurrent.futures import ThreadPoolExecutor

        from datasets import Image as ImageFeature

        self.targets = []
        for ids in split["classes_on_image"]:
            vector = torch.zeros(len(INGREDIENTS))
            for food in ids:
                if 1 <= food <= len(INGREDIENTS):
                    vector[food - 1] = 1.0
            self.targets.append(vector)
        raw = split.select_columns(["image"]).cast_column("image", ImageFeature(decode=False))
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.images = list(pool.map(lambda row: shrink(row["image"]["bytes"], size), raw))
        self.transform = transform

    def __len__(self) -> int:
        return len(self.targets)

    def __getitem__(self, index):
        from PIL import Image

        image = Image.open(io.BytesIO(self.images[index])).convert("RGB")
        return self.transform(image), -1, self.targets[index], 1.0


def shrink(data: bytes, size: int) -> bytes:
    """A photo's bytes, re-saved as a JPEG no bigger than size x size."""
    from PIL import Image

    image = Image.open(io.BytesIO(data))
    image.draft("RGB", (size, size))  # JPEGs decode straight at a smaller scale, which is much faster
    image = image.convert("RGB")
    image.thumbnail((size, size))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90)
    return out.getvalue()


class FakeIngredients(Dataset):
    """For --dry-run: random images with random foods on them."""

    def __init__(self, size: int, transform, seed: int):
        self.images = datasets.FakeData(size, (3, 64, 64), 2, transform=transform, random_offset=seed)
        generator = torch.Generator().manual_seed(seed)
        self.targets = (torch.rand(size, len(INGREDIENTS), generator=generator) < 0.05).float()

    def __len__(self) -> int:
        return len(self.images)

    def __getitem__(self, index):
        image, _ = self.images[index]
        return image, -1, self.targets[index], 1.0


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
    """Training set, dish test set, foods test set (or None), and the dish names in output order."""
    if args.dry_run:
        classes = [f"dish_{i:03d}" for i in range(args.dry_run_classes)]
        size = (3, 64, 64)
        dishes = Dishes(datasets.FakeData(192, size, len(classes), transform=transforms(True), random_offset=1))
        dish_test = Dishes(datasets.FakeData(64, size, len(classes), transform=transforms(False), random_offset=2))
        parts = [dishes]
        food_test = None
        if args.ingredients:
            parts.append(FakeIngredients(96, transforms(True), seed=3))
            food_test = FakeIngredients(48, transforms(False), seed=4)
        return ConcatDataset(parts), dish_test, food_test, classes

    root = Path(args.data_dir)
    train = datasets.Food101(root, split="train", transform=transforms(True), download=True)
    test = datasets.Food101(root, split="test", transform=transforms(False), download=True)
    classes = list(train.classes)
    parts, dish_tests = [Dishes(train)], [Dishes(test)]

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
        parts += [Dishes(extra_train, len(classes))] * repeats
        dish_tests.append(Dishes(extra_test, len(classes)))
        classes += plain.classes
        print(f"Added {len(plain.classes)} dishes from {args.extra_dir}: {', '.join(plain.classes)}")

    food_test = None
    if args.ingredients:
        from datasets import load_dataset  # pip install datasets

        foodseg = load_dataset(FOODSEG, cache_dir=str(root / "foodseg103"))
        foods_train = Ingredients(foodseg["train"], transforms(True))
        food_test = Ingredients(foodseg["validation"], transforms(False))
        parts += [foods_train] * args.ingredient_repeats  # 4,983 photos, repeated to balance Food-101's 75,750
        print(
            f"FoodSeg103: {len(foods_train):,} training photos (x{args.ingredient_repeats}), "
            f"{len(food_test):,} test photos"
        )
    return ConcatDataset(parts), ConcatDataset(dish_tests), food_test, classes


# ---------- model ----------


class FoodNet(nn.Module):
    """An ImageNet backbone with two heads: the dish (one answer) and the foods (any number of them)."""

    def __init__(self, arch: str, num_dishes: int, num_foods: int, pretrained: bool):
        super().__init__()
        builder, weights_name = ARCHS[arch]
        weights = getattr(torchvision.models, weights_name).DEFAULT if pretrained else None
        base = getattr(torchvision.models, builder)(weights=weights)
        self.features, self.pool = base.features, base.avgpool
        self.neck = nn.Sequential(*list(base.classifier.children())[:-1])  # keeps MobileNet's pretrained layer
        width = base.classifier[-1].in_features
        self.dish = nn.Linear(width, num_dishes)
        self.foods = nn.Linear(width, num_foods) if num_foods else None
        if self.foods is not None:
            nn.init.constant_(self.foods.bias, -3.0)  # most foods aren't on most plates

    def heads(self):
        return [self.dish] + ([self.foods] if self.foods is not None else [])

    def forward(self, image):
        x = self.neck(torch.flatten(self.pool(self.features(image)), 1))
        if self.foods is None:
            return self.dish(x)
        return self.dish(x), self.foods(x)


def split_outputs(outputs):
    return outputs if isinstance(outputs, tuple) else (outputs, None)


def average_precision(scores: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """Average precision for each column with at least one positive (NaN otherwise)."""
    out = np.full(scores.shape[1], np.nan)
    for column in range(scores.shape[1]):
        positives = targets[:, column] > 0
        if not positives.any():
            continue
        order = np.argsort(-scores[:, column])
        hits = positives[order]
        precision = np.cumsum(hits) / np.arange(1, len(hits) + 1)
        out[column] = precision[hits].mean()
    return out


def evaluate_dishes(model, loader, device, num_classes):
    """Top-1 and top-5 accuracy, and top-1 for each dish."""
    model.eval()
    correct1 = correct5 = total = 0
    hits = torch.zeros(num_classes)
    counts = torch.zeros(num_classes)
    with torch.no_grad(), torch.autocast(device.type, enabled=device.type == "cuda"):
        for images, labels, _, _ in loader:
            images = images.to(device, non_blocking=True).to(memory_format=torch.channels_last)
            labels = labels.to(device, non_blocking=True)
            dish, _ = split_outputs(model(images))
            top5 = dish.float().topk(min(5, num_classes), dim=1).indices
            hit1 = top5[:, 0] == labels
            correct1 += hit1.sum().item()
            correct5 += (top5 == labels[:, None]).any(dim=1).sum().item()
            total += labels.numel()
            counts.index_add_(0, labels.cpu(), torch.ones(labels.numel()))
            hits.index_add_(0, labels.cpu(), hit1.float().cpu())
    return correct1 / max(1, total), correct5 / max(1, total), (hits / counts.clamp(min=1)).tolist()


def evaluate_foods(model, loader, device):
    """Mean average precision over the foods, micro F1 at a 50% threshold, and AP for each food."""
    model.eval()
    scores, targets = [], []
    with torch.no_grad(), torch.autocast(device.type, enabled=device.type == "cuda"):
        for images, _, foods, _ in loader:
            images = images.to(device, non_blocking=True).to(memory_format=torch.channels_last)
            _, food_logits = split_outputs(model(images))
            scores.append(torch.sigmoid(food_logits.float()).cpu().numpy())
            targets.append(foods.numpy())
    scores, targets = np.concatenate(scores), np.concatenate(targets)
    ap = average_precision(scores, targets)
    predicted = scores >= 0.5
    true_pos = (predicted & (targets > 0)).sum()
    f1 = 2 * true_pos / max(1, predicted.sum() + (targets > 0).sum())
    return float(np.nanmean(ap)), float(f1), ap.tolist()


def train(args) -> None:
    torch.manual_seed(args.seed)
    random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cpu" and not args.dry_run:
        print("No GPU found. This will be very slow. On Colab: Runtime > Change runtime type > T4 GPU.")
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    train_set, dish_test, food_test, classes = load_data(args)
    print(
        f"{len(train_set):,} training samples, {len(dish_test):,} dish test photos, {len(classes)} dishes, on {device}"
    )
    loader_args = {"batch_size": args.batch_size, "num_workers": args.workers, "pin_memory": device.type == "cuda"}
    train_loader = DataLoader(
        train_set, shuffle=True, drop_last=True, persistent_workers=args.workers > 0, **loader_args
    )
    dish_loader = DataLoader(dish_test, shuffle=False, **loader_args)
    food_loader = DataLoader(food_test, shuffle=False, **loader_args) if food_test is not None else None

    model = FoodNet(args.arch, len(classes), len(INGREDIENTS) if args.ingredients else 0, pretrained=not args.dry_run)
    model = model.to(device).to(memory_format=torch.channels_last)
    head = [p for layer in model.heads() for p in layer.parameters()]
    head_ids = {id(p) for p in head}
    body = [p for p in model.parameters() if id(p) not in head_ids]
    optimizer = torch.optim.AdamW(
        [{"params": body, "lr": args.lr * 0.5}, {"params": head, "lr": args.lr}], weight_decay=args.weight_decay
    )
    steps = args.epochs * len(train_loader)
    warmup = min(len(train_loader), max(1, steps // 20))

    def schedule(step: int) -> float:
        if step < warmup:
            return (step + 1) / warmup
        return 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, steps - warmup)))

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, schedule)
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")
    dish_loss = nn.CrossEntropyLoss(label_smoothing=0.1)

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
        for step, (images, dishes, foods, labelled) in enumerate(train_loader):
            images = images.to(device, non_blocking=True).to(memory_format=torch.channels_last)
            dishes, foods, labelled = dishes.to(device), foods.to(device), labelled.to(device)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                dish_logits, food_logits = split_outputs(model(images))
            loss = torch.zeros((), device=device)
            has_dish = dishes >= 0
            if has_dish.any():
                loss = loss + dish_loss(dish_logits[has_dish].float(), dishes[has_dish])
            has_foods = labelled > 0
            if food_logits is not None and has_foods.any():
                bce = F.binary_cross_entropy_with_logits(
                    food_logits[has_foods].float(), foods[has_foods], reduction="sum"
                )
                loss = loss + args.ingredient_weight * bce / has_foods.sum()
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            seen += images.shape[0]
            running += loss.item() * images.shape[0]
            if step % 100 == 0:
                rate = seen / max(1e-6, time.time() - began)
                print(
                    f"  epoch {epoch + 1} step {step}/{len(train_loader)} "
                    f"loss {running / seen:.3f} ({rate:.0f} photos/s)"
                )
        top1, top5, _ = evaluate_dishes(model, dish_loader, device, len(classes))
        score, summary = top1, f"dish top-1 {top1:.1%}, top-5 {top5:.1%}"
        if food_loader is not None:
            food_map, food_f1, _ = evaluate_foods(model, food_loader, device)
            score += food_map
            summary += f", foods mAP {food_map:.1%}, F1 {food_f1:.1%}"
        print(f"Epoch {epoch + 1}/{args.epochs}: {summary} ({time.time() - began:.0f} s)")
        if score > best:
            best = score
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
    results = {"dishes": evaluate_dishes(model, dish_loader, device, len(classes))}
    if food_loader is not None:
        results["foods"] = evaluate_foods(model, food_loader, device)
    export(model.cpu().eval(), classes, out, args, results, dish_test, food_test)


# ---------- export ----------


def export_onnx(model: nn.Module, path: Path) -> None:
    dummy = torch.randn(1, 3, IMAGE_SIZE, IMAGE_SIZE)
    outputs = ["dish_logits", "ingredient_logits"] if model.foods is not None else ["dish_logits"]
    kwargs = dict(input_names=["image"], output_names=outputs, opset_version=18)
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


def onnx_check(path: Path, dish_test: Dataset, food_test, limit: int, seed: int = 0) -> dict:
    """Accuracy of an exported model on a sample of test photos, run with ONNX Runtime like the app does."""
    import onnxruntime as ort

    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    rng = random.Random(seed)
    picked = rng.sample(range(len(dish_test)), min(limit, len(dish_test)))
    hits = 0
    for index in picked:
        image, label, _, _ = dish_test[index]
        hits += int(session.run(None, {"image": image.unsqueeze(0).numpy()})[0].argmax() == label)
    result = {"dish_top1": hits / max(1, len(picked))}
    if food_test is not None and len(session.get_outputs()) > 1:
        picked = rng.sample(range(len(food_test)), min(limit, len(food_test)))
        scores, targets = [], []
        for index in picked:
            image, _, foods, _ = food_test[index]
            logits = session.run(None, {"image": image.unsqueeze(0).numpy()})[1][0]
            scores.append(1 / (1 + np.exp(-logits)))
            targets.append(foods.numpy())
        result["foods_map"] = float(np.nanmean(average_precision(np.array(scores), np.array(targets))))
    return result


def export(model, classes, out: Path, args, results, dish_test, food_test) -> None:
    raw = out / "model-float32.onnx"
    export_onnx(model, raw)
    final = out / "model.onnx"
    store_weights_as_float16(raw, final)
    sample = min(len(dish_test), 64 if args.dry_run else args.check_photos)
    check_raw = onnx_check(raw, dish_test, food_test, sample)
    check_final = onnx_check(final, dish_test, food_test, sample)
    print(f"ONNX check on {sample} test photos: float32 {check_raw}, compact {check_final}")
    if any(check_final[key] + 0.01 < check_raw[key] for key in check_raw):
        print("The compact model lost accuracy, so the float32 one is used instead.")
        final.write_bytes(raw.read_bytes())
    (out / "labels.json").write_text(json.dumps(classes, indent=0))
    top1, top5, per_dish = results["dishes"]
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
        "onnx_check_top1": round(check_final["dish_top1"], 4),
        "model_mb": round(final.stat().st_size / 1e6, 1),
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "per_class_top1": {name: round(value, 3) for name, value in zip(classes, per_dish)},
    }
    if "foods" in results:
        food_map, food_f1, per_food = results["foods"]
        (out / "ingredients.json").write_text(json.dumps(INGREDIENTS, indent=0))
        metrics.update(
            {
                "ingredients_dataset": "dry run (random images)" if args.dry_run else "FoodSeg103",
                "ingredients": len(INGREDIENTS),
                "ingredients_map": round(food_map, 4),
                "ingredients_f1": round(food_f1, 4),
                "per_ingredient_ap": {
                    name: (None if math.isnan(value) else round(value, 3)) for name, value in zip(INGREDIENTS, per_food)
                },
            }
        )
    (out / "metrics.json").write_text(json.dumps(metrics, indent=1))
    summary = f"dish top-1 {top1:.1%}, top-5 {top5:.1%}"
    if "foods" in results:
        summary += f"; foods mAP {metrics['ingredients_map']:.1%}"
    files = "model.onnx, labels.json" + (", ingredients.json" if "foods" in results else "") + ", metrics.json"
    print(f"Done: {summary}. Files in {out}: {files} ({metrics['model_mb']} MB model)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--arch", choices=sorted(ARCHS), default="efficientnet_b0")
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=96)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=0.05)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--data-dir", default="data", help="Where the datasets are downloaded (about 6 GB)")
    parser.add_argument("--extra-dir", help="Folders of your own photos, one per food, to add as dishes")
    parser.add_argument("--no-ingredients", dest="ingredients", action="store_false", help="Skip FoodSeg103")
    parser.add_argument("--ingredient-weight", type=float, default=0.25, help="How much the foods answer counts")
    parser.add_argument("--ingredient-repeats", type=int, default=6, help="Times to repeat FoodSeg103 each epoch")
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
