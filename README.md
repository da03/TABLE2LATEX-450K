# TABLE2LATEX-450K

Scientific table images paired with LaTeX: 465,957 examples for recognizing table structure and cell contents.

[Paper](https://yuntiandeng.com/papers/Deng2019ICDAR.pdf) · [Dataset](https://huggingface.co/datasets/yuntian-deng/table2latex-450k) · [Dataset construction](collecting/)

**Challenges in End-to-End Neural Scientific Table Recognition**

Yuntian Deng, David Rosenberg, Gideon Mann · ICDAR 2019

TABLE2LATEX extends [IM2LATEX](https://proceedings.mlr.press/v70/deng17a.html) from mathematical formulas to scientific tables with spanning cells, text and mathematics.

## Load an example

```bash
pip install datasets pillow
```

```python
from datasets import load_dataset

tables = load_dataset(
    "yuntian-deng/table2latex-450k", split="test", streaming=True
)
example = next(iter(tables))
example["image"].save("table.png")
print(example["latex"])
```

## Splits

- Training: 447,321 examples.
- Validation: 9,322 examples.
- Test: 9,314 examples.

The original split lists group tables by LaTeX source file.

## Code and model

The repository includes the pretrained table-recognition model and scripts for data preparation and evaluation:

- [`collecting/`](collecting/): extract, render, deduplicate and split tables.
- [`preprocessing/`](preprocessing/): process images and tokenize LaTeX.
- [`train/`](train/): Torch 7 encoder–decoder model and training code.
- [`pretrained_model/`](pretrained_model/): pretrained model.
- [`test/`](test/): prediction and result aggregation.
- [`evaluation/`](evaluation/): BLEU and rendered-image evaluation.
- [`hierarchical_labels_scripts/`](hierarchical_labels_scripts/): table-layout and cell-level representations.

`evaluation/render_latex.py --label-file` reads the original tab-separated source file and supplies the `tabular` wrapper. `evaluation/evaluate_bleu.py --label-file` reads the tokenized target file. The full dataset and the model's size-filtered training lists have separate split files.

## Run the pretrained model

Download and extract the [original dataset archive](https://drive.google.com/file/d/1XsVUJER1nX5WSu-T9kFIxzAWvcXbuSWb/view). It includes the images, tokenized targets, original LaTeX sources and evaluation lists used by the model.

Prediction uses Torch 7 with CUDA and cuDNN, Lua 5.2, and the `nn`, `nngraph`, `cunn`, `cutorch`, `cudnn`, `image`, `optim`, `paths`, `class` and `tds` packages. The repository includes the OpenNMT modules. The Python launcher requires Python 3.6 or newer.

From the repository root:

```bash
TABLE2LATEX_DATA=/absolute/path/TABLE2LATEX-450K
python test/dispatch_test.py \
  -image_dir "$TABLE2LATEX_DATA/table_images_processed" \
  -input_list "$TABLE2LATEX_DATA/im2latex_test.filter.lst" \
  -label_file "$TABLE2LATEX_DATA/im2latex_tabulars.tok.lst" \
  -output_dir_top results \
  -num_gpus 1 -jobs_per_gpu 1 -batch_size 1
python test/aggregate_results.py results predictions.txt
```

The launcher uses beam size 5, a 1,500-token output limit and 640-by-640 image limits. Use `-num_gpus`, `-jobs_per_gpu` and `-batch_size` to distribute prediction across GPUs.

Rendered-image evaluation uses `pdflatex` with `amsmath`, `multirow` and `booktabs`, ImageMagick, Pillow, NumPy, SciPy, Matplotlib, `python-Levenshtein` and `distance`. BLEU evaluation uses Perl and the original `third_party/multi-bleu.perl` script. Pass `raw_data/im2latex_tabulars.lst` to `evaluation/render_latex.py --label-file`; pass `im2latex_tabulars.tok.lst` to `evaluation/evaluate_bleu.py --label-file`.

```bash
python evaluation/evaluate_bleu.py \
  --result-file predictions.txt \
  --input-list "$TABLE2LATEX_DATA/im2latex_test.filter.lst" \
  --label-file "$TABLE2LATEX_DATA/im2latex_tabulars.tok.lst"
```

The original model used the size-filtered lists: 263,784 training examples, 5,341 validation examples and 9,314 test examples. Select records with `in_original_baseline=True` to use those lists.

## Fields

- `image`: table image.
- `latex`: LaTeX source enclosed in a `tabular` environment.
- `latex_body`: original table body with its column specification.
- `latex_tokenized`: tokenized and normalized target.
- `id`: original image identifier.
- `source_index`: zero-based row index in the original LaTeX list.
- `source_article`: original article source path.
- `render_type`: rendering configuration from the original split file.
- `in_original_baseline`: whether the example belongs to the size-filtered list used by the original model.

## Related code

The data construction code builds on [im2latex-dataset](https://github.com/Miffyli/im2latex-dataset), and the evaluation code builds on [im2markup](https://github.com/harvardnlp/im2markup).

## Citation

```bibtex
@inproceedings{deng2019challenges,
  author    = {Yuntian Deng and David Rosenberg and Gideon Mann},
  title     = {Challenges in End-to-End Neural Scientific Table Recognition},
  booktitle = {2019 International Conference on Document Analysis and Recognition (ICDAR)},
  year      = {2019},
  pages     = {894--901},
  doi       = {10.1109/ICDAR.2019.00148}
}
```
