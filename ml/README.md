# The food scanner

**Scan food** recognises 845 foods from a photo. It runs on the phone with [ONNX Runtime Web](https://onnxruntime.ai), so photos never leave the device, and it costs nothing to run.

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
| Food-101, ten dishes from its official test set | 592 | 75% | 86% |
| Indian, three sets | 4,610 | 57% | 85% |
| Malaysian and Southeast Asian, three sets | 779 | 64% | 86% |
| Mexican | 448 | 56% | 87% |
| Bangladeshi | 455 | 47% | 75% |
| Home cooking, from recipe sites | 117 | 42% | 67% |
| **All of them** | **7,001** | **58%** | **84%** |

Picking one of 845 is hard: many misses are close, like fish curry for prawn curry. The descriptions and the balance between the two models were chosen on a different half of these photo sets, and the numbers above are from the half that was left out. It says "I can't see any food" for 95% of pictures of other things, and for about 1 food photo in 1,000.

The last 145 foods, mostly Australian ones like dim sims, Chiko rolls, parmas with chips, finger buns and rissoles, are recognised from their descriptions alone and have no test photos yet.

Most of those photos are of dishes. On another 3,872 of everyday food, from Open Images and MyFoodRepo, by people whose photos it hadn't learned from, the lessons below took TinyCLIP's first guess from 35% right to 39%, and its first five from 64% to 68%. For the app, those photos then taught it too.

This app's own model gets 87.7% of Food-101's 25,250 test photos right when it only has to choose between its 101 dishes (97.7% in its first five).

## What it learned from

Nothing here is copied from the photos: the app ships two models and a list of numbers.

- **TinyCLIP** is Microsoft's, released under the MIT License with its weights. It was trained on captioned photos from the web.
- **The descriptions** are written for this app.
- **159 photos** of 26 Southeast Asian dishes nudge those foods' numbers. They're from Wikimedia Commons, by way of the [Malaysian Food Dataset](https://github.com/codeazura666/malaysian-food-dataset), and only ones that are CC0, public domain or CC BY. [`scanner_photos.csv`](scanner_photos.csv) lists each one's author, licence and link. Another 87 of them were only used to shrink TinyCLIP.
- **20,616 photos** of 448 foods nudge those foods' numbers a little. 13,519 are from Open Images, by photographers on Flickr, listed as CC BY 2.0. 7,097 are from [MyFoodRepo](https://doi.org/10.3389/fnut.2022.875143), CC BY 4.0. [`lesson_photos.csv`](lesson_photos.csv) credits each one.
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
| `teach_from_open_images.py` | Teaches it from thousands of openly licensed photos in Open Images and MyFoodRepo, starting from `scanner_numbers.npz`, which `build_scanner.py` writes |
| `blend_scanner.py` | Mixes a third of what those photos taught into the scanner the app has. Used whole, it got worse at Indian and Southeast Asian dishes. |
| `add_foods.py` | Adds new foods from their descriptions, and leaves the rest as they are |
| `test_scanner.py` | Measures it on a list of labelled photos of your own, and saves the scores the scan page shows |
| `train_food_model.py` | Trains this app's own model: `model.onnx` and `labels.json` |

The top of each script has the exact command.

### Add a food

1. Add a line to [`dishes.csv`](../gym_tracker/data/dishes.csv): a label, its name, the food to log, the usual portion, a picture and a description of how it looks.
2. Add it at the end, and run `add_foods.py`. That keeps what the scanner learned from photos. `build_scanner.py` starts again from the descriptions.

No photos or GPU needed.

### Teach it from more photos on Google Colab (free)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/contactgautamverma0-crypto/gym-progress-tracker/blob/main/ml/teach_scanner_colab.ipynb)

[`teach_scanner_colab.ipynb`](teach_scanner_colab.ipynb) teaches the scanner from up to 80 photos of each food, tests it on photos it hasn't seen, and gives you `scanner.zip`: the new `foods.bin` and `foods.json`, and who took each photo. No GPU needed. Before shipping the result, mix it in with `blend_scanner.py`, measure it with `test_scanner.py`, and save `photos.csv` as `lesson_photos.csv`.

### Photos you can make money with

| Photos | What's in it | Licence | Used by |
| --- | --- | --- | --- |
| [Open Images V7](https://storage.googleapis.com/openimages/web/index.html) | Photos of everything, from Flickr. [`open_images_foods.csv`](open_images_foods.csv) lists the foods. | Each is listed as CC BY 2.0. Google asks you to check each one yourself. | The notebook, only the CC BY ones |
| [MyFoodRepo](https://doi.org/10.3389/fnut.2022.875143) | About 40,000 phone photos of real meals, each food marked. [`myfoodrepo_foods.csv`](myfoodrepo_foods.csv) lists the foods. | CC BY 4.0 | The notebook |
| [Nutrition5k](https://github.com/google-research-datasets/Nutrition5k) | 5,000 cafeteria plates with every ingredient weighed | CC BY 4.0 | Nothing yet. It could teach portion sizes. |
| [Wikimedia Commons](https://commons.wikimedia.org) | Dishes from everywhere | Different for each photo: CC0, public domain and CC BY are fine | [`scanner_photos.csv`](scanner_photos.csv) |

CC BY means you may use the photos for anything, including an app that makes money, as long as you credit them. **Not for making money:** Food-101 (scientific fair use only), MM-Food-100K (non-commercial) and Food-5K and Food-11 (research only).

### Train the app's own model on Google Colab (free)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/contactgautamverma0-crypto/gym-progress-tracker/blob/main/ml/food_model_colab.ipynb)

1. Open [`food_model_colab.ipynb`](food_model_colab.ipynb) with the button above, signed in to a Google account.
2. Turn on the GPU: **Runtime → Change runtime type → T4 GPU**.
3. Run the cells in order. It takes about an hour and downloads `food_model.zip` at the end.
4. Put `model.onnx`, `labels.json` and `metrics.json` in [`gym_tracker/data/food_model/`](../gym_tracker/data/food_model/), commit, and update the website.

It fine-tunes an ImageNet-trained EfficientNet-B0 for 6 epochs with AdamW, a cosine learning rate, label smoothing, TrivialAugment and mixed precision, then stores the weights as float16. Its easiest dishes are edamame (99%), frozen yoghurt (98%) and macarons (98%), and its hardest are steak (56%), pork chop (68%) and apple pie (70%).

Check everything works first with a one-minute run on random images: `python train_food_model.py --dry-run`.
