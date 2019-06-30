from multiprocessing import Pool
import math
import argparse
import sys
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

parser = argparse.ArgumentParser(description='Launch jobs')
parser.add_argument('-model_dir', dest='model_dir',
                    type=str, default=f'{ROOT}/pretrained_model/lr_0.05_hidden_256_hp_2/'
                    )
parser.add_argument('-image_dir', dest='image_dir',
                    type=str, default=f'{ROOT}/tabular_images_processed'
                    )
parser.add_argument('-data_path', dest='data_path',
                    type=str, default=f'{ROOT}/im2latex_test.filter.lst'
                    )
parser.add_argument('-label_path', dest='label_path',
                    type=str, default=f'{ROOT}/im2latex_tabulars.tok.lst',
                    help='You can use fake labels instead.'
                    )
parser.add_argument('-output_dir_top', dest='output_dir_top',
                    type=str, default='results_plain_top'
                    )

parser.add_argument('-num_gpus', dest="num_gpus",
                    type=int, default=8,
                    )
parser.add_argument('-repeat', dest="repeat",
                    type=int, default=2,
                    )
parser.add_argument('-batch_size', dest="batch_size",
                    type=int, default=6,
                    )
parameters = parser.parse_args()

def run(input):
    gpu, job, output_dir = input
    batch_size = parameters.batch_size
    model_dir = parameters.model_dir
    image_dir = parameters.image_dir
    label_path = parameters.label_path
    output_dir = os.path.realpath(output_dir.rstrip('/'))

    try_id = -1
    output_dir_cur = output_dir + '_0'
    if not os.path.exists(output_dir_cur):
        os.makedirs(output_dir_cur)
    data_path = os.path.join(output_dir_cur, 'data.txt')
    with open(data_path, 'w') as fout:
        for line in job:
            fout.write(line)
    while True:
        try_id += 1
        try:
            output_dir_cur = output_dir + '_%d'%try_id
            if not os.path.exists(output_dir_cur):
                os.makedirs(output_dir_cur)
            log_path = os.path.join(output_dir_cur, 'log.txt')
            src_dir = f'{ROOT}/scripts/train'
            cmd = f'cd {src_dir}; CUDA_VISIBLE_DEVICES=%d THC_CACHING_ALLOCATOR=0 th src/train.lua -phase test -load_model -model_dir {model_dir} -gpu_id 1 -image_dir {image_dir} -data_path %s -label_path {label_path} -output_dir %s -log_path %s -beam_size 5 -max_num_tokens 1500 -batch_size %d -fp16 -max_image_width 640 -max_image_height 640 -input_feed'%(gpu, data_path, output_dir_cur, log_path, batch_size)
            print (cmd)
            ret_code = subprocess.check_call(cmd, shell=True)
            if ret_code == 0:
                break
        except Exception as e:
            pass
        # new data
        batch_size -= 1
        batch_size = max(batch_size, 1)
        result_path = os.path.join(output_dir_cur, 'results.txt')
        output_dir_cur = output_dir + '_%d'%(try_id+1)
        if not os.path.exists(output_dir_cur):
            os.makedirs(output_dir_cur)
        new_data_path = os.path.join(output_dir_cur, 'data.txt')
        written = False
        imgs = set([])
        if os.path.exists(result_path):
            with open(result_path) as fres:
                for line in fres:
                    items = line.strip().split('\t')
                    img = items[0]
                    imgs.add(img)
        with open(data_path) as fdata:
            with open(new_data_path, 'w') as fout:
                for line in fdata:
                    items = line.strip().split()
                    if items[0] not in imgs:
                        fout.write(line)
                        written = True
        if not written:
            break
        data_path = new_data_path

    return gpu


num_gpus = parameters.num_gpus
repeat = parameters.repeat
gpus_ = list(range(num_gpus))
gpus = []
for i in range(repeat):
    gpus.extend(gpus_)

job_lines = open(parameters.data_path).readlines()
jobs = []
avg_len = int(math.floor(len(job_lines) / len(gpus)))
for i, gpu in enumerate(gpus):
    if i != len(gpus)-1:
        jobs.append(job_lines[i*avg_len:(i+1)*avg_len])
    else:
        jobs.append(job_lines[i*avg_len:])
output_dirs = []
if not os.path.exists(parameters.output_dir_top):
    os.makedirs(parameters.output_dir_top)
for i, gpu in enumerate(gpus):
    output_dir = os.path.join(parameters.output_dir_top, str(i))
    output_dirs.append(output_dir)

pool = Pool(num_gpus*repeat)
for gpu in pool.imap(run, zip(gpus, jobs, output_dirs)):
    print ('finished a job on gpu %d'%gpu)
