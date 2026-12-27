"""Cross-check the actual user command on a few independent small inputs."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from lab import *
import encode,re
CLI=HOME/'.local/bin/eyelinux-ffmpeg'
CASES=[
    ('testsrc2=size=640x480:rate=29','yuv420p','fast',24,4),
    ('smptebars=size=720x480:rate=30','yuv420p','veryfast',18,8),
    ('testsrc2=size=672x384:rate=24','yuv420p10le','medium',23,5),
    ('testsrc=size=640x360:rate=25','yuv444p','slow',19,6),
    ('testsrc2=size=384x288:rate=24','yuv422p','ultrafast',16,3),
    ('testsrc2=size=640x360:rate=30','yuv420p','medium',26,8),
]
def check(argv,v):
    need(re.fullmatch(r'SHA256=[0-9a-f]{64}',v),'FFmpeg output hash')
def run():
    with acquire():
        encode.preflight()
        need(CLI.resolve()==HERE/'ffmpeg.py','unexpected wrapper')
        sp.run([str(CLI),'--check'],check=True,timeout=5)
        with Session('xverify')as s:
            equal=0
            for src,pix,preset,crf,threads in CASES:
                args=['-nostdin','-v','error','-f','lavfi','-i',src,'-frames:v','48','-pix_fmt',pix,
                    '-c:v','libx264','-threads',str(threads),'-preset',preset,'-crf',str(crf),'-f','hash','-hash','sha256','-']
                x=s.run([encode.FF[0]]+args,10,check,encode.decode)
                y=s.run([str(CLI)]+args,10,check,encode.decode)
                match=x['output']==y['output']
                equal+=match
                print(src,pix,preset,match,flush=True)
                s.record(base=x,private=y,equal=match)
            s.rest(1,lambda x:x['C']<63);s.done()
            print(equal,'of',len(CASES),'equal')
if __name__=='__main__':signals();run()
