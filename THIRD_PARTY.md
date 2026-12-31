# What Spot Me Bro uses, and its licences

Checked on 28 December 2026. "Paid app" says whether the licence allows it in an app that charges money. This is a plain-language guide, not legal advice.

| What | Where it's from | Licence | Paid app | What it asks for |
| --- | --- | --- | --- | --- |
| Exercise pictures | [RepDB](https://repdb.co) free tier | [RepDB Free Tier License](https://github.com/sergei-argutin/exercise-dataset/blob/main/LICENSE-DATA.md) | Yes | A visible "Exercise data by RepDB (repdb.co)" link. No sharing the pictures as a dataset, and no use in generative AI |
| **Our dish model** (`model.onnx`) | Trained on [Food-101](https://data.vision.ee.ethz.ch/cvl/datasets_extra/food-101/) | Photos for scientific fair use only | **No: replace or remove it first** | Permission from the photos' owners for anything more |
| TinyCLIP | [Microsoft](https://github.com/wkcn/TinyCLIP) | MIT | Yes | Keep the notice |
| ONNX Runtime Web | [Microsoft](https://onnxruntime.ai) | MIT | Yes | Keep the notice |
| Food photos | Wikimedia Commons, Unsplash and others, listed in [`food_photos.csv`](gym_tracker/data/food_photos.csv) | CC0, public domain, CC BY, CC BY-SA, Unsplash, MIT | Yes | Credit each author. Cropped CC BY-SA photos stay CC BY-SA |
| Photos the scanner learned from | Wikimedia Commons, listed in [`scanner_photos.csv`](ml/scanner_photos.csv), and Open Images and MyFoodRepo, listed in [`lesson_photos.csv`](ml/lesson_photos.csv) | CC0, public domain, CC BY | Yes | Credit each author |
| Food icons | [Ingredient Icons](https://github.com/EBf-Studio/ingredient-icons) | CC0 | Yes | Nothing |
| Food emoji | [Fluent emoji](https://github.com/microsoft/fluentui-emoji) | MIT | Yes | Keep the notice |
| Nutrition numbers | [USDA FoodData Central](https://fdc.nal.usda.gov) | Public domain | Yes | Nothing. We credit it anyway |
| Competition lifts | [OpenPowerlifting](https://www.openpowerlifting.org) | Public domain | Yes | Nothing. We credit it anyway |
| Body map | [react-native-body-highlighter](https://github.com/HichamELBSI/react-native-body-highlighter) | MIT | Yes | Keep the notice |
| App icons | [Lucide](https://lucide.dev) | ISC, some MIT | Yes | Keep the notice |
| Fonts | Barlow, Archivo, Instrument Serif, IBM Plex Mono, Covered By Your Grace, Dela Gothic One, Yuji Boku, Reggae One | SIL Open Font License 1.1 | Yes | Keep the notice. Don't sell the fonts on their own |
| Charts | [Chart.js](https://www.chartjs.org) | MIT | Yes | Keep the notice |
| Flask | [Pallets](https://flask.palletsprojects.com) | BSD 3-Clause | Yes | Keep the notice if you ship a copy |
| Requests | [Python Software Foundation](https://requests.readthedocs.io) | Apache 2.0 | Yes | Keep the notice if you ship a copy |

The full notices are in [`gym_tracker/static/vendor/LICENSES.md`](gym_tracker/static/vendor/LICENSES.md). People using the app see the main credits on its Credits page.
