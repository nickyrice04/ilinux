"""Compare four job placement options representable by an exec wrapper."""
import argparse,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import experiment as e
ORDERS=['JKML','KLJM','LMKJ','MJLK']
MORE={'J':(18,754,100,12),'K':(18,754,100,14),'L':(18,754,100,16),'M':(16,754,100,16)}
def main():
    p=argparse.ArgumentParser()
    p.add_argument('order',choices=ORDERS)
    p.add_argument('--run',action='store_true')
    opt=p.parse_args()
    opt.pilot=False
    e.ARMS.update(MORE)
    e.main(opt)
if __name__=='__main__':main()
