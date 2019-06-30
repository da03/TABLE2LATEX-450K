import sys, logging, argparse, os

CELL = '<__CELL__>'
SPLIT = '<__SPLIT__>'

def get_tokens(line):
    tokens = line.strip().split()
    tokens_main = []
    tokens_cell = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token == CELL:
            tokens_main.append(token)
            i += 1
            token = tokens[i]
            tokens_cell.extend(token.split(SPLIT))
        else:
            tokens_main.append(token)
        i += 1
    return tokens_main, tokens_cell

def process_args(args):
    parser = argparse.ArgumentParser(description='Generate vocabulary file.')

    parser.add_argument('--input-list', dest='input_list',
                        type=str, required=True,
                        help=('The file containing <image_path> <label_index> per line. This should be the file used for training.'
                        ))
    parser.add_argument('--label-file', dest='label_file',
                        type=str, required=True,
                        help=('The file containing a tokenized label per line.'
                        ))
    parser.add_argument('--vocab-prefix', dest='vocab_prefix',
                        type=str, required=True,
                        help=('Output file for the generated vocabulary. One token per line.'
                        ))
    parser.add_argument('--unk-threshold', dest='unk_threshold',
                        type=int, default=1,
                        help=('If the number of occurences of a token is less than (including) the threshold, then it will be excluded from the generated vocabulary.'
                        ))
    parser.add_argument('--log-file', dest="log_file",
                        type=str, default='preprocesslog.txt',
                        help=('Log file path, default=log.txt' 
                        ))
    parameters = parser.parse_args(args)
    return parameters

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

    label_file = parameters.label_file
    assert os.path.exists(label_file), label_file
    input_list = parameters.input_list
    assert os.path.exists(input_list), input_list

    formulas = open(label_file).readlines()
    vocab_main = {}
    vocab_cell = {}
    max_len = 0
    with open(input_list) as fin:
        for line in fin:
            _, line_idx = line.strip().split()
            line_strip = formulas[int(line_idx)].strip()
            tokens_main, tokens_cell = get_tokens(line_strip)
            for token in tokens_main:
                if token not in vocab_main:
                    vocab_main[token] = 0
                vocab_main[token] += 1
            for token in tokens_cell:
                if token not in vocab_cell:
                    vocab_cell[token] = 0
                vocab_cell[token] += 1

    vocab_main_sort = sorted(list(vocab_main.keys()))
    vocab_main_out = []
    num_unknown_main = 0
    for word in vocab_main_sort:
        if vocab_main[word] > parameters.unk_threshold:
            vocab_main_out.append(word)
        else:
            num_unknown_main += 1
    vocab = [word for word in vocab_main_out]

    with open(parameters.vocab_prefix+'.main.txt', 'w') as fout:
        fout.write('\n'.join(vocab))
    logging.info('main #UNK\'s: %d'%num_unknown_main)

    vocab_cell_sort = sorted(list(vocab_cell.keys()))
    vocab_cell_out = []
    num_unknown_cell = 0
    for word in vocab_cell_sort:
        if vocab_cell[word] > parameters.unk_threshold:
            vocab_cell_out.append(word)
        else:
            num_unknown_cell += 1
    vocab = [word for word in vocab_cell_out]

    with open(parameters.vocab_prefix+'.cell.txt', 'w') as fout:
        fout.write('\n'.join(vocab))
    logging.info('cell #UNK\'s: %d'%num_unknown_cell)

if __name__ == '__main__':
    main(sys.argv[1:])
    logging.info('Jobs finished')
