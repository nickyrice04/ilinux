"""Four balanced orders, no change to the original cases."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import experiment as e

NEW={'R':(18,754,100,12),'S':(15,754,100,12),'T':(16,754,100,13)}
ORDERS=('BRTS','RSBT','STRB','TBSR')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('order',choices=ORDERS)
    ap.add_argument('--run',action='store_true')
    opts=ap.parse_args()
    opts.pilot=False
    e.ARMS.update(NEW)
    e.main(opts)
