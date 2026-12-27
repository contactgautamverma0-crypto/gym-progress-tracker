# The food scanner's files

- `vision.onnx`: TinyCLIP's photo half, shrunk to 4-bit weights. It turns a photo into 512 numbers.
- `foods.bin` and `foods.json`: 512 numbers for each food, their names, and how accurate the scanner is.
- `model.onnx` and `labels.json`: this app's own model for 101 dishes. `metrics.json` is how it did on its own.

The Scan food button appears when they're all here. See [`ml/README.md`](../../../ml/README.md) for how they're made, for free.
