# The food scanner's model

The Food page's **Scan food** button uses a model you train yourself, for free. It runs right on the phone with [ONNX Runtime Web](https://onnxruntime.ai), so photos never leave the device and no server or API key is needed.

## What it is

One model gives two answers about a photo:

- **The dish**, one of Food-101's 101 dishes, like pad thai, pizza or steak, with how sure it is.
- **The foods it can see**, any of FoodSeg103's 103 everyday foods, like rice, chicken, broccoli, egg, banana, salmon or bread. Several can be on one plate, so a gym meal of chicken, rice and broccoli comes back as three foods to log.

How it's built:

- **Model:** EfficientNet-B0, pretrained on ImageNet and fine-tuned on all its layers, with two heads on the same features: a softmax over the dishes and a sigmoid for each food. MobileNetV3-Large is also available with `--arch mobilenet_v3_large`, which is faster on old phones but a little less accurate.
- **Data:** [Food-101](https://data.vision.ee.ethz.ch/cvl/datasets_extra/food-101/) (101,000 photos, 750 training and 250 test per dish) for the dish, and [FoodSeg103](https://xiongweiwu.github.io/foodseg103.html) (7,118 photos with every food on them labelled, Apache 2.0) for the foods, downloaded from [Hugging Face](https://huggingface.co/datasets/EduardoPacheco/FoodSeg103). Each photo only teaches the answer it has labels for. FoodSeg103's photos are shrunk to 512 pixels once and repeated 6 times an epoch, so the model sees both datasets about equally.
- **Training:** 6 epochs of AdamW with a short warm-up and a cosine learning rate, cross-entropy with label smoothing for the dish and binary cross-entropy for the foods, TrivialAugment, random crops and flips, and mixed precision on the GPU. The best epoch by dish accuracy plus food mean average precision is kept.
- **Export:** ONNX (opset 18) with two outputs, `dish_logits` and `ingredient_logits`. The weights are stored as float16 to halve the download, while the maths still runs in float32. The script checks the exported model with ONNX Runtime and falls back to full float32 if the compact model loses accuracy.
- **In the app:** the scanner resizes the photo exactly like the training code's test photos (shorter side to 256, centre 224 × 224, ImageNet normalisation), runs the model, and lists the foods it's at least 30% sure of and its top 3 dishes, putting whichever it's surer of first. Garnishes like garlic and spring onion are left out. Each dish and food maps to a USDA food in `gym_tracker/food_data.py`, and you confirm the food and portion before anything is logged. After adding one, you come back to the results for the next.

`metrics.json` records how it did on photos it never trained on: dish top-1 and top-5 accuracy on Food-101's 25,250 test photos (expect around 85% top-1), and food mean average precision and F1 on FoodSeg103's 2,135 test photos, plus the score for every dish and food. The scan page shows the headline numbers.

## Results

The model in this repo was trained with the earlier, dish-only version of the notebook: EfficientNet-B0, 6 epochs on Food-101, on Colab's free GPU.

| | |
| --- | --- |
| Top-1 accuracy, Food-101 test set (25,250 photos) | **87.7%** |
| Top-5 accuracy | **97.7%** |
| Top-1 re-checked through ONNX Runtime (1,000 test photos) | 88.2% |
| Model download | 9.0 MB |

Easiest dishes: edamame (99%), frozen yogurt (98%), macarons (98%). Hardest: steak (56%), pork chop (68%), apple pie (70%). Steak is probably hard because it looks so much like filet mignon and prime rib, which are separate dishes in Food-101.

The app's own preprocessing was checked against PyTorch's: the same photos give the same top 3 dishes in the same order, with probabilities within a few points (browsers resize photos slightly differently from Pillow).

Run the current notebook to add FoodSeg103's everyday foods. The scan page then lists the foods it can see too, and `metrics.json` adds their mean average precision.

## Train it on Google Colab (free)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/contactgautamverma0-crypto/gym-progress-tracker/blob/main/ml/food_model_colab.ipynb)

1. Open [`food_model_colab.ipynb`](food_model_colab.ipynb) in Colab with the button above. You need to be signed in to a Google account.
2. Turn on the GPU: **Runtime → Change runtime type → T4 GPU**.
3. Run the cells in order. It takes about 1 to 1½ hours and downloads `food_model.zip` at the end.
4. Put `model.onnx`, `labels.json`, `ingredients.json` and `metrics.json` in [`gym_tracker/data/food_model/`](../gym_tracker/data/food_model/), commit, and update the website (`git pull` and **Reload** on PythonAnywhere).

## Or train it on your own computer

You need an NVIDIA GPU, or patience. On a Mac it runs on the CPU and takes many hours.

```bash
cd ml
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python train_food_model.py --epochs 6 --out-dir food_model
```

Check everything works first with a one-minute run on random images: `python train_food_model.py --dry-run`.

## Teach it your own foods

FoodSeg103 already covers most plain foods. For anything it doesn't know, like porridge, Greek yoghurt or a protein shake, add a folder of photos for each one and pass `--extra-dir`. They're added as dishes:

```
food_photos/
  chicken_breast/   at least 50 photos, 100+ is better
  white_rice/
  banana/
```

Name the folders like the labels at the end of `SCAN_CLASSES` in `gym_tracker/food_data.py` (`chicken_breast`, `white_rice`, `brown_rice`, `boiled_eggs`, `scrambled_eggs`, `porridge`, `banana`, `apple`, `broccoli`, `sweet_potato`, `greek_yoghurt`, `protein_shake`, `avocado`, `salmon`, `toast`) and the app knows their nutrition. Any other name still works: the scanner offers to search for it. 20% of each folder is held back to test on, and small folders are repeated so they're seen as often as Food-101's dishes.

## Limits

- A photo can't weigh food, so portions are always yours to set.
- It recognises what's there, not how it was cooked: chicken is logged as skinless breast and egg as boiled, and the add page says so. Search when it matters.
- Some dishes only have a close match in USDA's database, like panna cotta or takoyaki. The app says so when it happens.
