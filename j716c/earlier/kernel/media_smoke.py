"""One short 720p job. Probe only the Apple M2M codecs, never the camera."""
import importlib, json, os, re, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'parity/src'))
from status import media_devices
from local_files import need
r=importlib.import_module('apr-read')
a=r.a

def command(args):
    return subprocess.check_output(args, stdin=subprocess.DEVNULL,timeout=15,text=True,cwd='/tmp')

def main():
    need(os.geteuid()==os.getuid()!=0,'Run as the normal user')
    devices=media_devices()
    need(all(devices.values()),'Missing Apple video codec')
    a.check_tool()
    for name,paths in devices.items():
        for path in paths:
            info=command(['/usr/bin/v4l2-ctl','-d',path,'--info'])
            need('Streaming' in info and ('Memory-to-Memory' in info or 'M2M' in info),
                 'Unexpected codec capabilities '+name)
            print(name,path,'streaming memory-to-memory')
    with tempfile.TemporaryDirectory(dir='/tmp') as td:
        f=Path(td)/'pattern.mov'
        fmt,size,rate,n,profile=r.CASES[0]
        command(a.encode(f,fmt,size,rate,n,profile))
        a.check_meta(command(a.probe(f)),fmt,size,rate,n,profile)
        raw=[]
        for driver in ('prores_apr','prores'):
            out=Path(td)/(driver+'.yuv')
            text=command(r.args(f,out,driver))
            r.headers(text,rate,n,size)
            need(out.stat().st_size==1280*720*n*4,'Truncated frames')
            raw.append(out)
        scores=a.ssim(command(r.quality(raw,size,rate,n,'ssim')),n)
        psnr=re.findall(r'psnr_avg:([\d.]+|inf)',command(r.quality(raw,size,rate,n,'psnr')))
        need(len(psnr)==n and scores['worst']>.998 and min(map(float,psnr))>=48,'Frame mismatch')
        print(n,size,'ProRes frames independently decoded and checked',scores,'minimum PSNR',min(map(float,psnr)))
    a.check_tool()
if __name__=='__main__':main()
