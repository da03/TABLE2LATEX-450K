# TABLE2LATEX-450K

Scientific table images paired with LaTeX: 465,957 examples for recognizing table structure and cell contents.

[Paper](https://yuntiandeng.com/papers/Deng2019ICDAR.pdf) · [Dataset](https://huggingface.co/datasets/yuntian-deng/table2latex-450k) · [Dataset construction](collecting/)

**Challenges in End-to-End Neural Scientific Table Recognition**

Yuntian Deng, David Rosenberg, Gideon Mann · ICDAR 2019

TABLE2LATEX extends [IM2LATEX](https://proceedings.mlr.press/v70/deng17a.html) from mathematical formulas to scientific tables with spanning cells, text and mathematics.

## Example

![Scientific table with two spanning group headings, mean and standard-deviation columns, and text and numerical cells.](examples/table.png)

The two group headings each span two columns; the LaTeX target represents them with `\multicolumn{2}{c}{...}`. This is the first example in the test split.

<details>
<summary>Show the complete LaTeX target</summary>

```latex
\begin{tabular}{lcccc} \hline\hline 
Characteristics & \multicolumn{2}{c}{5\% Most Affected } & 
\multicolumn{2}{c}{5\% Least Affected } \\
 of the Group  & Mean & SD & Mean & SD \\ 
  \hline
  Log wage & 2.73 & 0.77 & 2.66 & 0.58 \\ 
  Female & 1.00 & 0.00 & 1.00 & 0.00 \\ 
  Married & 0.86 & 0.35 & 0.11 & 0.31 \\ 
  Widowed & 0.06 & 0.23 & 0.03 & 0.18 \\ 
  Divorced & 0.04 & 0.20 & 0.08 & 0.27 \\ 
  Separated & 0.01 & 0.11 & 0.01 & 0.10 \\ 
  Never married & 0.03 & 0.16 & 0.77 & 0.42 \\ 
  0-8 years completed & 0.02 & 0.15 & 0.01 & 0.11 \\ 
  High school dropout & 0.11 & 0.31 & 0.02 & 0.16 \\ 
  High school graduate  & 0.19 & 0.39 & 0.03 & 0.17 \\ 
  Some college & 0.08 & 0.27 & 0.17 & 0.38 \\ 
  College graduate & 0.11 & 0.32 & 0.41 & 0.49 \\ 
  Advanced degree & 0.48 & 0.50 & 0.35 & 0.48 \\ 
  Northeast & 0.22 & 0.41 & 0.27 & 0.45 \\ 
  Midwest & 0.30 & 0.46 & 0.26 & 0.44 \\ 
  South & 0.29 & 0.45 & 0.29 & 0.46 \\ 
  West & 0.19 & 0.39 & 0.17 & 0.38 \\ 
  Potential experience & 24.35 & 6.74 & 7.85 & 8.15 \\ 
%  Estimated rank & 0.49 & 0.29 & 0.49 & 0.29 \\ 
   \hline\hline
     \multicolumn{5}{l}{\footnotesize{Note 1: PE estimated from conditional quantile model}}\\
     \multicolumn{5}{l}{\footnotesize{Note 2: most affected have PE  $< -.43$ and  least affected have PE $> -.05$}}\end{tabular}
```

</details>

[Download the LaTeX document](examples/table.tex).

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

## Render the target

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
Path("table.tex").write_text(
    preamble + example["latex"] + "\n" + r"\end{document}" + "\n",
    encoding="utf-8",
)
```

With `pdflatex` and the `amsmath`, `multirow` and `booktabs` packages installed, run:

```bash
pdflatex -interaction=nonstopmode -halt-on-error table.tex
```

Open `table.pdf` to inspect the target. This document uses `latex`, which already includes the `tabular` wrapper. The original code's `BASIC_SKELETON` template instead takes `latex_body` and supplies that wrapper itself.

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
