import glob
import sys
import os

if len(sys.argv) != 3:
    print ('Usage: python %s <output-dir-top> <output-file>'%sys.argv[0])
    sys.exit(1)
input_dir = sys.argv[1]
output_filename = sys.argv[2]

assert not os.path.exists(output_filename)

dirnames = glob.glob(os.path.join(input_dir, '*'))

with open(output_filename, 'w') as fout:
    for dirname in dirnames:
        if not os.path.isdir(dirname):
            continue
        filename = os.path.join(dirname, 'results.txt')
        with open(filename) as fin:
            for line in fin:
                fout.write(line.strip()+'\n')
