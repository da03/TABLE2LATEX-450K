#!/usr/bin/env python
import sys, os, argparse, logging
import numpy as np
import PIL
from PIL import Image
from multiprocessing import Pool

def process_args(args):
    parser = argparse.ArgumentParser(description='Process table2latex train, test, development files (<label_idx> <img_path> <mode>) for formatting files such that can be used for training. (<img_path> <label_idx>>). Additionaly, if <filter> flag is set, large images, too long formulas and formulas that cannot be parsed will be discarded.')

    parser.add_argument('--image-dir', dest='image_dir',
                        type=str, default='tabular_images_processed',
                        help=('Directory containing processed images.'
                        ))
    parser.add_argument('--input-list', dest='input_list',
                        type=str, required=True,
                        help=('Input file path containing <label_idx> <img_path> <mode> per line. Note that <img_path> does not contain postfix.'
                        ))
    parser.add_argument('--output-file', dest='output_file',
                        type=str, required=True,
                        help=('Output file path containing <img_path> <label_idx> per line. Note that <img_path> does contain postfix. If filter flag is set, then the output file may have less lines than original file.'
                        ))

    parser.add_argument('--num-threads', dest='num_threads',
                        type=int, default=96,
                        help=('Number of threads, default=96j.'
                        ))

    parser.add_argument('--flat-label-file', dest='flat_label_file',
                        type=str, default='im2latex_tabulars.tok.lst',
                        help=('Input label path containing <formula> per line. This is required if filter flag is set, and data point with blank formulas will be discarded.'
                        ))
    parser.add_argument('--hier-label-file', dest='hier_label_file',
                        type=str, default='im2latex_tabulars.hier.lst',
                        help=('Input label path containing <formula> per line. This is required if filter flag is set, and data point with blank formulas will be discarded.'
                        ))
    parser.add_argument('--filter', dest='filter', action='store_true',
                        help=('Filter flag, if set, then too large images, formulas that cannot be parsed or have too many tokens will be discarded.'
                        ))
    parser.add_argument('--no-filter', dest='filter', action='store_false')
    parser.set_defaults(filter=False)
    parser.add_argument('--max-width', dest='max_width',
                        type=int, default=640,
                        help=('If filter flag is set, images with width than max-width will be discarded in the output file.'
                        ))
    parser.add_argument('--max-height', dest='max_height',
                        type=int, default=640,
                        help=('If filter flag is set, images with larger height than max-width will be discarded in the output file.'
                        ))
    parser.add_argument('--max-flat-tokens', dest='max_flat_tokens',
                        type=int, default=700,
                        help=('If filter flag is set, formulas with more than max-tokens tokens will be discarded in the output file.'
                        ))
    parser.add_argument('--max-hier-tokens-main', dest='max_hier_tokens_main',
                        type=int, default=250,
                        help=('If filter flag is set, formulas with more than max-tokens tokens will be discarded in the output file.'
                        ))
    parser.add_argument('--max-hier-tokens-cell', dest='max_hier_tokens_cell',
                        type=int, default=40,
                        help=('If filter flag is set, formulas with more than max-tokens tokens will be discarded in the output file.'
                        ))
    parser.add_argument('--log-file', dest="log_file",
                        type=str, default='preprocesslog.txt',
                        help=('Log file path, default=preprocesslog.txt' 
                        ))
    parser.add_argument('--postfix', dest='postfix',
                        type=str, default='.png',
                        help=('The format of images, default=".png".'
                        ))
    parameters = parser.parse_args(args)
    return parameters

def filter_f(data):
    datapoint, parameters = data
    img_path, line_idx, flat_label, hier_label = datapoint
    nonexist = 0
    oversize = 0
    toolong_flat = 0
    toolong_hier_main = 0
    toolong_hier_cell = 0
    cannot_parse_flat = 0
    cannot_parse_hier = 0
    if not os.path.exists(img_path):
        logging.warning('%s does not exist!'%os.path.basename(img_path))
        nonexist = 1
    else:
        img = Image.open(img_path)
        w, h = img.size
        if w > parameters.max_width or h > parameters.max_height:
            oversize = 1
        if len(flat_label.strip()) == 0:
            cannot_parse_flat = 1
        else:
            flat_tokens = flat_label.strip().split(' ')
            if len(flat_tokens) > parameters.max_flat_tokens:
                toolong_flat = 1
        if len(hier_label.strip()) == 0:
            cannot_parse_hier = 1
        else:
            hier_tokens = hier_label.strip().split(' ')
            main_length = len(hier_tokens)
            i = 0
            while i < len(hier_tokens):
                token = hier_tokens[i]
                if token == '<__CELL__>':
                    main_length -= 1
                    i += 1
                    token = hier_tokens[i]
                    cell_tokens = token.strip().split('<__SPLIT__>')
                    if len(cell_tokens) > parameters.max_hier_tokens_cell:
                        toolong_hier_cell = 1
                        break
                i += 1
            if main_length > parameters.max_hier_tokens_main:
                toolong_hier_main = 1
    return (nonexist, oversize, cannot_parse_flat, cannot_parse_hier, toolong_flat, toolong_hier_main, toolong_hier_cell, img_path, flat_label, hier_label, line_idx)

def main(args):
    parameters = process_args(args)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)-15s %(name)-5s %(levelname)-8s %(message)s',
        filename=parameters.log_file)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)-15s %(name)-5s %(levelname)-8s %(message)s')
    console.setFormatter(formatter)
    logging.getLogger('').addHandler(console)

    logging.info('Script being executed: %s'%__file__)
    input_list = parameters.input_list
    output_file = parameters.output_file
    image_dir = parameters.image_dir

    num_discard = 0
    num_nonexist = 0

    if parameters.filter:
        assert os.path.isfile(parameters.flat_label_file), parameters.flat_label_file
        flat_labels = open(parameters.flat_label_file).readlines()
        assert os.path.isfile(parameters.hier_label_file), parameters.hier_label_file
        hier_labels = open(parameters.hier_label_file).readlines()

    datapoints = []
    datapoints_out = []
    with open(input_list, 'r') as fdata:
        for line in fdata:
            line_strip = line.strip()
            if len(line_strip) > 0:
                line_idx, img_path, mod = line_strip.split()
                line_idx = int(line_idx)
                img_path = os.path.join(image_dir, img_path) + parameters.postfix
                if parameters.filter:
                    flat_label = flat_labels[line_idx]
                    hier_label = hier_labels[line_idx]
                else:
                    flat_label = ''
                    hier_label = ''
                datapoints.append((img_path, line_idx, flat_label, hier_label))

    datapoints = datapoints
    with open(output_file, 'w') as fout:
        if not parameters.filter:
            datapoints_out = datapoints
        else:
            logging.info('Creating pool with %d threads'%parameters.num_threads)
            pool = Pool(parameters.num_threads)
            logging.info('Jobs running...')
            total_nonexist = 0
            total_oversize = 0
            total_toolong_flat = 0
            total_toolong_hier_main = 0
            total_toolong_hier_cell = 0
            total_cannot_parse_flat = 0
            total_cannot_parse_hier = 0
            datapoints_out = []
            for data in pool.imap(filter_f, [(item, parameters) for item in datapoints]):
                nonexist, oversize, cannot_parse_flat, cannot_parse_hier, toolong_flat, toolong_hier_main, toolong_hier_cell, img_path, flat_label, hier_label, line_idx = data
                total_nonexist += nonexist
                total_oversize += oversize
                total_toolong_flat += toolong_flat
                total_toolong_hier_main += toolong_hier_main
                total_toolong_hier_cell += toolong_hier_cell
                total_cannot_parse_flat += cannot_parse_flat
                total_cannot_parse_hier += cannot_parse_hier
                if nonexist == 1 or oversize == 1 or cannot_parse_flat == 1 or cannot_parse_hier == 1 or toolong_flat == 1 or toolong_hier_main == 1 or toolong_hier_cell == 1:
                    pass
                else:
                    datapoints_out.append((img_path, line_idx, '', ''))

            logging.info('%d not found in %s, %d oversize, %d cannot parse flat, %d too long flat, %d cannot parse hier, %d too long hier main, %d too long cell.'%(total_nonexist, image_dir, total_oversize, total_cannot_parse_flat, total_toolong_flat, total_cannot_parse_hier, total_toolong_hier_main, total_toolong_hier_cell))
        for img_path, line_idx, _, _ in datapoints_out:
            fout.write('%s %d\n'%(os.path.basename(img_path),line_idx))


if __name__ == '__main__':
    main(sys.argv[1:])
    logging.info('Jobs finished')
