# The food scanner

**Scan food** recognises 700 foods from a photo. It runs on the phone with [ONNX Runtime Web](https://onnxruntime.ai), so photos never leave the device, and it costs nothing to run.

## How it works

Two models look at the photo:

1. **TinyCLIP** (27 MB) turns the photo into 512 numbers. It learned from photos and their captions, so a photo of laksa lands close to the words "spicy orange coconut noodle soup". Each food in [`dishes.csv`](../gym_tracker/data/dishes.csv) has a description or two of how it looks, turned into 512 numbers the same way, and the closest foods are the likeliest. That's how it knows 700 foods without a labelled photo of each.
2. **This app's own model** (9 MB) is an EfficientNet-B0 fine-tuned on Food-101. It only knows 101 dishes, but it knows those better, so it has a say on them.

The two are added up, and the scan page shows the five likeliest foods. If something that isn't food matches as well as any food does, the page says it can't see any food.

For a plate with several foods, tapping one looks at just that part of the photo. When you add a food, the phone also remembers the 512 numbers for that photo, so the same meal is recognised more easily next time. The photo itself isn't kept.

## How good it is

On 7,001 photos that weren't used to build it:

| Photos | Count | First guess right | In the first five |
| --- | ---: | ---: | ---: |
| Food-101, ten dishes from its official test set | 592 | 75% | 88% |
| Indian, three sets | 4,610 | 58% | 85% |
| Malaysian and Southeast Asian, three sets | 779 | 66% | 86% |
| Mexican | 448 | 57% | 88% |
| Bangladeshi | 455 | 46% | 76% |
| Home cooking, from recipe sites | 117 | 42% | 69% |
| **All of them** | **7,001** | **59%** | **85%** |

Picking one of 700 is hard: many misses are close, like fish curry for prawn curry. The descriptions and the balance between the two models were chosen on a different half of these photo sets, and the numbers above are from the half that was left out. It says "I can't see any food" for 96% of pictures of other things, and for 1 food photo in 500.

This app's own model gets 87.7% of Food-101's 25,250 test photos right when it only has to choose between its 101 dishes (97.7% in its first five).

## What it learned from

Nothing here is copied from the photos: the app ships two models and a list of numbers.

- **TinyCLIP** is Microsoft's, released under the MIT License with its weights. It was trained on captioned photos from the web.
- **The descriptions** are written for this app.
- **159 photos** of 26 Southeast Asian dishes nudge those foods' numbers. They're from Wikimedia Commons, by way of the [Malaysian Food Dataset](https://github.com/codeazura666/malaysian-food-dataset), and only ones that are CC0, public domain or CC BY. [`scanner_photos.csv`](scanner_photos.csv) lists each one's author, licence and link. Another 87 of them were only used to shrink TinyCLIP.
- **Food-101** taught this app's own model. Its photos belong to the people who took them, and its licence allows scientific fair use. That suits a portfolio, but before making money from the app, retrain that model on photos you have the rights to, or leave it out.

The other photo sets in the table don't clearly say who owns their photos, so they were only used for measuring.

## Build it again

You need Python with the packages in [`requirements.txt`](requirements.txt), and two free downloads:

```bash
cd ml
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
git clone https://github.com/wkcn/TinyCLIP
git clone https://github.com/codeazura666/malaysian-food-dataset
# and TinyCLIP-ViT-40M-32-Text-19M-LAION400M.pt, linked from TinyCLIP's README
```

Each step takes a few minutes on a laptop:

| Script | What it does |
| --- | --- |
| `shrink_vision.py` | Shrinks TinyCLIP's photo half from 158 MB to 27 MB, with 4-bit weights (GPTQ), as `vision.onnx` |
| `build_scanner.py` | Turns the descriptions into numbers and nudges them with the licensed photos: `foods.bin` and `foods.json` |
| `teach_from_open_images.py` | Teaches it from thousands of openly licensed photos, starting from `scanner_numbers.npz`, which `build_scanner.py` writes |
| `test_scanner.py` | Measures it on a list of labelled photos of your own, and saves the scores the scan page shows |
| `train_food_model.py` | Trains this app's own model: `model.onnx` and `labels.json` |

The top of each script has the exact command.

### Add a food

1. Add a line to [`dishes.csv`](../gym_tracker/data/dishes.csv): a label, its name, the food to log, the usual portion, a picture and a description of how it looks.
2. Run `build_scanner.py`.

No photos or GPU needed.

### Teach it from more photos on Google Colab (free)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/contactgautamverma0-crypto/gym-progress-tracker/blob/main/ml/teach_scanner_colab.ipynb)

[`teach_scanner_colab.ipynb`](teach_scanner_colab.ipynb) finds up to 40 photos each of the foods in [`open_images_foods.csv`](open_images_foods.csv) in Google's Open Images, using only ones listed as CC BY. It teaches the scanner from them, tests it on photos by people it hasn't seen, and gives you `scanner.zip`: the new `foods.bin` and `foods.json`, and who took each photo. No GPU needed. Before shipping the result, measure it with `test_scanner.py` and add `photos.csv` to the credits.

### Train the app's own model on Google Colab (free)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/contactgautamverma0-crypto/gym-progress-tracker/blob/main/ml/food_model_colab.ipynb)

1. Open [`food_model_colab.ipynb`](food_model_colab.ipynb) with the button above, signed in to a Google account.
2. Turn on the GPU: **Runtime → Change runtime type → T4 GPU**.
3. Run the cells in order. It takes about an hour and downloads `food_model.zip` at the end.
4. Put `model.onnx`, `labels.json` and `metrics.json` in [`gym_tracker/data/food_model/`](../gym_tracker/data/food_model/), commit, and update the website.

It fine-tunes an ImageNet-trained EfficientNet-B0 for 6 epochs with AdamW, a cosine learning rate, label smoothing, TrivialAugment and mixed precision, then stores the weights as float16. Its easiest dishes are edamame (99%), frozen yoghurt (98%) and macarons (98%), and its hardest are steak (56%), pork chop (68%) and apple pie (70%).

Check everything works first with a one-minute run on random images: `python train_food_model.py --dry-run`.
