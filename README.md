#TABLE2LATEX-150K-scripts

TABLE2LATEX-150K is a large dataset consisting of around 450K table images paired with corresponding LaTeX sources, to facilitate developing end-to-end trained systems for scientific table recognition. In this public repo we only provide related scripts.

## Files included

TABLE2LATEX-150K-scripts
|-- pretrained_model
|    -- lr_0.05_hidden_256_hp_2
|        -- model_latest A pretrained model on this dataset.
|-- test
|    -- dispatch_test.py Evaluate the pretrained model.
|-- evaluation
|   |-- render_latex.py Renders both ground truth and recognized table LaTeX sources. Note that raw_data/im2latex_tabulars.lst shall be used as the original labels here.
|   |-- evaluate_image.py Compare rendered ground truth with recognization results and calculate accuracy.
|    -- evaluate_bleu.py Calculate BLEU score based on ground truth LaTeX and recognized LaTeX. Note that im2latex_tabulars.tok.lst shall be used here.
|-- collecting
|   |-- arxiv2tabulars.py Extract tabulars from LaTeX sources. This is adapted from https://github.com/Miffyli/im2latex-dataset.
|   |-- deduplicate.py Deduplicate.
|   |-- split_train_val_test.py Split into train/val/test for standarized experiment setup.
|   `-- tabular2image.py Compile table LaTeX sources into images.
|-- preprocessing
|   |-- generate_latex_vocab.py Generate vocabulary file.
|   |-- preprocess_filter.py Filter images based on image size and label length.
|   |-- preprocess_images.py Crop, group, pad and downsample images.
|   `-- tokenize_tabulars.py Tokenize table LaTeX sources.
|-- train
|   |-- onmt opennmt library for RNN modules/optimizers. (https://github.com/OpenNMT/OpenNMT)
|    -- src
|       |-- train.lua Entry point for training/testing.
|       |-- model.lua Full model based on Image-to-Markup Generation with Coarse-to-Fine Attention (https://arxiv.org/pdf/1609.04938.pdf).
|       |-- cnn.lua CNN image encoder.
|        -- data.lua Data loader.
|-- utils
|   |-- LevSeq.py
|   |-- image_utils.py
|   `-- utils.py
|-- tests
|   `-- validate_tokenization.py Validate that tokenization is reversible.
|-- hierarchical_labels_scripts
|   |-- hier_tokenize.cpp Decompose LaTeX sources into two levels to get hierarchical_labels/im2latex_tabulars.hier.lst.
|   |-- generate_latex_vocab_hier.py Generate vocab file.
|   |-- evaluate_bleu_hier.py Evaluate BLEU by converting labels back into original space first.
|    -- validate_hierarchy.py Validated the decomposition is reversible and correct.
|-- LICENSE
 -- README.md


## Dependencies

### Evaluation

* python-Levenshtein
* distance `wget http://lstm.seas.harvard.edu/latex/third_party/Distance-0.1.3.tar.gz; tar zxf Distance-0.1.3.tar.gz; cd distance; sudo python setup.py install`
* perl

### Training/Testing pretrained model

* Torch 7
* cutorch `luarocks install cutorch`
* class `luarocks install class`
* tds `luarocks install tds`
* onmt (https://github.com/OpenNMT/OpenNMT)

## Use pretrained model

We provided a Python script for evaluating a pretrained model (Python 3.6+, the pretrained model can be found together with our dataset). Since table images are large, the script considers multiple GPUs to distribute the workload. The options for launching the script can be found by using

```
python scripts/test/dispatch_test.py -h
```


## Cite

Please cite `Yuntian Deng, David Rosenberg, Gideon Mann. "Challenges in end-to-end neural scientific table recognition". ICDAR 2019` if you found this useful.


## Acknowledgements

The LaTeX sources come from arXiv Bulk Data Access (https://arxiv.org/help/bulk_data_s3), and we include all original urls in `urls.txt` in our dataset.
