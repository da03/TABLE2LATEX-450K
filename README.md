# TABLE2LATEX-450K

Scientific table images paired with LaTeX: 465,957 examples for recognizing table structure and cell contents.

[Paper](https://yuntiandeng.com/papers/Deng2019ICDAR.pdf) · [Dataset](https://huggingface.co/datasets/yuntian-deng/table2latex-450k) · [Dataset construction](collecting/)

**Challenges in End-to-End Neural Scientific Table Recognition**

Yuntian Deng, David Rosenberg, Gideon Mann · ICDAR 2019

TABLE2LATEX extends [IM2LATEX](https://proceedings.mlr.press/v70/deng17a.html) from mathematical formulas to scientific tables with spanning cells, text and mathematics.

## Example

![ICML 2017 Table 3: six model configurations compared across ablation, training perplexity, test perplexity and image-match accuracy.](examples/table.png)

Table 3 from [Image-to-Markup Generation with Coarse-to-Fine Attention](https://proceedings.mlr.press/v70/deng17a.html) (ICML 2017), the paper behind [im2markup](https://github.com/harvardnlp/im2markup). Train and Test report perplexity; Match reports image-match accuracy (%).

<details>
<summary>Show the complete LaTeX target</summary>

```latex
\begin{tabular}{llcccc}
\toprule
Model & Ablation & Train &  Test &Match\\
\midrule
\textsc{NGram} & & 5.50 & 8.95& - \\
\textsc{LSTM-LM} & -Enc & 4.13 &   5.22& -\\
\textsc{Im2Tex}& -RowEnc & 1.08 &  1.18&53.53\\
\textsc{Im2Tex}& -PosEmbed & 1.03 &  1.12&76.86\\
\textsc{Im2Tex} & & 1.05 & 1.11&77.46 \\
\textsc{Im2Tex-C2F} (hard) & & 1.05 & 1.15&74.90 \\
\bottomrule
\end{tabular}
```

</details>

Download the [table image](examples/table.png) and [complete LaTeX document](examples/table.tex). Compile it with `pdflatex table.tex`, with the `standalone` class and the `times` and `booktabs` packages installed.

## Load a dataset example

The code below loads the first table in the dataset's test split.

```bash
pip install datasets pillow
```

```python
from datasets import load_dataset

tables = load_dataset(
    "yuntian-deng/table2latex-450k", split="test", streaming=True
)
example = next(iter(tables))
example["image"].save("dataset-table.png")
print(example["latex"])
```

## Fields and targets

- `image`: the processed table image from `table_images_processed/` in the original archive.
- `latex`: LaTeX table source, including `\begin{tabular}` and `\end{tabular}`. Use this field to train a new image-to-LaTeX model with your own tokenizer.
- `latex_body`: the column specification followed by the table contents, without the outer `tabular` environment. For example, `{lc} A & B \\` defines two columns, aligned left and center, and a row containing A and B.
- `latex_tokenized`: the space-separated target sequence used by the original flat model and BLEU evaluation. Text characters and LaTeX commands are tokens; `<__SPACE__>` represents a source space and `<__NEWLINE__>` represents a newline. It omits the outer `tabular` environment. Use `example["latex_tokenized"].split()` to read its tokens and the repository's [detokenize function](utils/utils.py) to turn predicted tokens back into a table body.
- `id`: original image identifier, without the `.png` extension.
- `source_index`: zero-based line index into the original source and target lists, shared by the flat and hierarchical representations. It is not the row number within a Hugging Face split.
- `source_article`: the original LaTeX source-file path, including its archive and internal filename. This is the grouping key used by the original split lists.
- `render_type`: rendering configuration from the original split file.
- `in_original_baseline`: whether the example belongs to the records selected for the original model.

The original flat model predicts `latex_tokenized`; a model with its own tokenizer can use `latex`. Use the same target representation for predictions and references when computing text metrics.

## Render the loaded target

`latex` contains a table fragment. Put it in a document with the packages used by the dataset renderer:

```python
from pathlib import Path

preamble = r"""\documentclass[12pt]{article}
\pdfpagewidth 16in
\pdfpageheight 16in
\pagestyle{empty}
\usepackage{amsmath}
\usepackage{multirow}
\usepackage{booktabs}
\begin{document}
"""
Path("dataset-table.tex").write_text(
    preamble + example["latex"] + "\n" + r"\end{document}" + "\n",
    encoding="utf-8",
)
```

With `pdflatex` and the `amsmath`, `multirow` and `booktabs` packages installed, run:

```bash
pdflatex -interaction=nonstopmode -halt-on-error dataset-table.tex
```

Open `dataset-table.pdf` to inspect the target. This document uses `latex`, which already includes the `tabular` wrapper. The original code's `BASIC_SKELETON` template instead takes `latex_body` and supplies that wrapper itself.

## Splits

- Training: 447,321 examples.
- Validation: 9,322 examples.
- Test: 9,314 examples.

The original split lists group tables by LaTeX source file.

The default splits contain all released examples. To use the records selected for the original model, keep `in_original_baseline=True`: 263,784 training examples, 5,341 validation examples and 9,314 test examples. The full and original-baseline test sets are the same.

```python
train = load_dataset(
    "yuntian-deng/table2latex-450k", split="train", streaming=True
)
baseline_train = train.filter(lambda row: row["in_original_baseline"])
```

Use the original-baseline records for comparisons using the original model's data selection; use the full splits to train on all released examples.

## Code and model

The repository includes the pretrained table-recognition model and scripts for data preparation and evaluation:

- [`collecting/`](collecting/): extract, render, deduplicate and split tables.
- [`preprocessing/`](preprocessing/): process images and tokenize LaTeX.
- [`train/`](train/): Torch 7 encoder–decoder model and training code.
- [`pretrained_model/`](pretrained_model/): pretrained model.
- [`test/`](test/): prediction and result aggregation.
- [`evaluation/`](evaluation/): BLEU and rendered-image evaluation.
- [`hierarchical_labels_scripts/`](hierarchical_labels_scripts/): table-layout and cell-level representations.

`evaluation/render_latex.py --label-file` reads the original tab-separated source file and supplies the `tabular` wrapper. `evaluation/evaluate_bleu.py --label-file` reads the tokenized target file. The full dataset and the records selected for the original model have separate split files.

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

## Evaluate predictions

Rendered-image evaluation uses `pdflatex` with `amsmath`, `multirow` and `booktabs`, ImageMagick, Pillow, NumPy, SciPy, Matplotlib, `python-Levenshtein` and `distance`. BLEU evaluation uses Perl and the included [`third_party/multi-bleu.perl`](third_party/multi-bleu.perl) script. Run the commands below from the repository root. Pass `raw_data/im2latex_tabulars.lst` to `evaluation/render_latex.py --label-file`; pass `im2latex_tabulars.tok.lst` to `evaluation/evaluate_bleu.py --label-file`.

```bash
python evaluation/evaluate_bleu.py \
  --result-file predictions.txt \
  --input-list "$TABLE2LATEX_DATA/im2latex_test.filter.lst" \
  --label-file "$TABLE2LATEX_DATA/im2latex_tabulars.tok.lst"
```

To compare the rendered predictions and targets:

```bash
python evaluation/render_latex.py \
  --result-file predictions.txt \
  --input-list "$TABLE2LATEX_DATA/im2latex_test.filter.lst" \
  --label-file "$TABLE2LATEX_DATA/raw_data/im2latex_tabulars.lst" \
  --output-dir rendered
python evaluation/evaluate_image.py --images-dir rendered
```

The renderer writes reference images to `rendered/images_gold/` and predictions to `rendered/images_pred/`, using the same LaTeX preamble. The image evaluator reports the number of reference renders, the number of matching predictions and their accuracy under its image-matching procedure.

## Original files and hierarchical labels

The [`original/` directory](https://huggingface.co/datasets/yuntian-deng/table2latex-450k/tree/main/original) contains the indexed files used by the original code:

- `raw_data/im2latex_tabulars.lst`: one tab-separated source path and table body per line; `<__NEWLINE__>` marks newlines in the stored body.
- `im2latex_tabulars.tok.lst`: the corresponding flat token sequences.
- `hierarchical_labels/im2latex_tabulars.hier.lst`: the corresponding hierarchical labels, with table-layout tokens and separate cell-token sequences.
- `raw_data/im2latex_{train,validate,test}.lst`: the full split lists.
- `im2latex_{train,validate,test}.filter.lst`: the lists used by the original model.
- `vocab.txt` and `hierarchical_labels/vocab/`: the flat, cell and layout vocabularies.

Paths above are relative to `original/`. Use an example's `source_index` as the zero-based line index into the source, flat-token or hierarchical-label file. The hierarchical labels are auxiliary files rather than a field in each Hugging Face record.

The [original dataset archive](https://drive.google.com/file/d/1XsVUJER1nX5WSu-T9kFIxzAWvcXbuSWb/view) also includes the rendered PDFs.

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
