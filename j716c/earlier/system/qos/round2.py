"""Work-conserving variants. Keeps the original harness and raw observations."""
from pathlib import Path
import argparse
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import experiment as e

ORDERS=['FGIH','GHFI','HIFG','IFHG']
MORE={'G':(18,754,30,12),'H':(18,754,30,16),'I':(18,1024,30,16)}
def main():
    a=argparse.ArgumentParser()
    a.add_argument('order',choices=ORDERS+['H'])
    a.add_argument('--run',action='store_true')
    opts=a.parse_args()
    opts.pilot=opts.order=='H'
    e.ARMS.update(MORE)
    e.main(opts)
if __name__=='__main__':main()
