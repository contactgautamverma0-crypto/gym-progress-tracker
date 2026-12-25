# The food scanner's model

The Food page's **Scan food** button uses a model you train yourself, for free. It runs right on the phone with [ONNX Runtime Web](https://onnxruntime.ai), so photos never leave the device and no server or API key is needed.

## What it is

- **Model:** EfficientNet-B0, pretrained on ImageNet, fine-tuned on all its layers. MobileNetV3-Large is also available with `--arch mobilenet_v3_large`, which is faster on old phones but a little less accurate.
- **Data:** [Food-101](https://data.vision.ee.ethz.ch/cvl/datasets_extra/food-101/), 101,000 photos of 101 dishes: 750 training and 250 test photos each. Plus, optionally, folders of your own photos.
- **Training:** 6 epochs of AdamW with a short warm-up and a cosine learning rate, label smoothing of 0.1, TrivialAugment, random crops and flips, and mixed precision on the GPU. The best epoch on the test set is kept.
- **Export:** ONNX (opset 18), with the weights stored as float16 to halve the download. The maths still runs in float32. The script checks the exported model on 1,000 test photos with ONNX Runtime and falls back to full float32 if the compact model loses accuracy.
- **In the app:** the scanner resizes the photo exactly like the training code's test photos (shorter side to 256, centre 224 × 224, ImageNet normalisation), runs the model, and shows the top 3 dishes with how sure it is. Each dish maps to a USDA food in `gym_tracker/food_data.py`, and you confirm the food and portion before anything is logged.

Expect around 85% top-1 and 96% top-5 accuracy on Food-101's test set. `metrics.json` records the real numbers, including the accuracy for each dish, and the scan page shows them.

## Train it on Google Colab (free)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/contactgautamverma0-crypto/gym-progress-tracker/blob/main/ml/food_model_colab.ipynb)

1. Open [`food_model_colab.ipynb`](food_model_colab.ipynb) in Colab with the button above. You need to be signed in to a Google account.
2. Turn on the GPU: **Runtime → Change runtime type → T4 GPU**.
3. Run the cells in order. It takes about 45–60 minutes and downloads `food_model.zip` at the end.
4. Put `model.onnx`, `labels.json` and `metrics.json` in [`gym_tracker/data/food_model/`](../gym_tracker/data/food_model/), commit, and update the website (`git pull` and **Reload** on PythonAnywhere).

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

Food-101 is restaurant dishes. To recognise the plain foods you eat at the gym, add a folder of photos for each one and pass `--extra-dir`:

```
food_photos/
  chicken_breast/   at least 50 photos, 100+ is better
  white_rice/
  banana/
```

Name the folders like the labels at the end of `SCAN_CLASSES` in `gym_tracker/food_data.py` (`chicken_breast`, `white_rice`, `brown_rice`, `boiled_eggs`, `scrambled_eggs`, `porridge`, `banana`, `apple`, `broccoli`, `sweet_potato`, `greek_yoghurt`, `protein_shake`, `avocado`, `salmon`, `toast`) and the app knows their nutrition. Any other name still works: the scanner offers to search for it. 20% of each folder is held back to test on, and small folders are repeated so they're seen as often as Food-101's dishes.

## Limits

- A photo can't weigh food, so portions are always yours to set.
- It names one dish per photo. For a plate with several foods, log each one.
- Some dishes only have a close match in USDA's database, like panna cotta or takoyaki. The app says so when it happens.
