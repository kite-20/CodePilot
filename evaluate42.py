"""Run or resume one M4.2 matrix; scoring is offline, never an input to any arm."""
import argparse
from m42.run import folder_for, run_batch
from score42 import score


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    actions=parser.add_mutually_exclusive_group()
    actions.add_argument('--resume',metavar='RUN_ID')
    actions.add_argument('--score',metavar='RUN_ID',help='verify all raw evidence offline and recompute scores')
    args=parser.parse_args()
    folder=folder_for(args.score) if args.score else run_batch(args.resume)
    result=score(folder)
    print('Evidence:',folder.name)
    for group in ('original','old_L3','holdout','all'):
        for arm,values in result['summary'][group]['all'].items():
            print(group,arm,{k:values[k]['numerator'] for k in ('recalled','top1','top3','full')},'/',values['n'])


if __name__=='__main__':main()
