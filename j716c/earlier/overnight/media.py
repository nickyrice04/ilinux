"""Select the encoder's required NV12 format in this benchmark process only."""
from pathlib import Path
import shutil
from experiments import need,windows
import codecs_test as tests
original=tests.encode_args

def args(encoder,output,threads=0):
    base=original(encoder,output)
    if encoder!='v4l2m2m':return base
    need(base.count('h264_v4l2m2m')==1 and '-pix_fmt' not in base and base.count('-g')==1,'unexpected ffmpeg options')
    index=base.index('-g')
    need(threads in (0,1,2,4),'unexpected conversion thread count')
    opts=['-filter_threads',str(threads)] if threads else []
    return opts+base[:index]+['-pix_fmt','nv12']+base[index:]
def require_encoder():
    p=Path('/sys/class/video4linux/video12/name')
    need(p.read_text().strip()=='apple-ave','need the active AVE encoder')
def install(threads=0):
    require_encoder()
    tests.encode_args=lambda encoder,output:args(encoder,output,threads)

def sweep(s):
    import tempfile
    from video import file_hash,ssim
    require_encoder()
    exe=shutil.which('ffmpeg')
    need(exe,'missing FFmpeg')
    frames=240
    rows={}
    with tempfile.TemporaryDirectory(prefix='convert-',dir=s.root) as temp:
        for index,threads in enumerate((0,1,4,2,2,4,1,0)):
            tag=f'convert-{threads}-{index}'
            movie=Path(temp)/(tag+'.h264')
            command=args('v4l2m2m',movie,threads)
            command[command.index('-frames:v')+1]=str(frames)
            s.cool(threshold=60,minimum=4)
            s.job(tag,[exe,*command],tail=4,timeout=45)
            need(0<movie.stat().st_size<30_000_000,'bad movie')
            rows[tag]=dict(threads=threads,sha256=file_hash(movie),size=movie.stat().st_size)
        for tag,row in rows.items():
            movie=Path(temp)/(tag+'.h264')
            score='quality-'+tag
            s.cool(threshold=62,minimum=3)
            s.job(score,[exe,*tests.aligned_score(movie)],tail=3,timeout=40)
            row.update(ssim((s.root/(score+'.out')).read_bytes(),frames))
            row.update(tests.frame_types((s.root/(score+'.err')).read_bytes(),frames))
    return dict(video=rows,frames=frames,format='nv12')

def smoke(s):
    from video import CHECKED,source,SD,encoded_hash
    exe=shutil.which('ffmpeg')
    need(exe,'missing ffmpeg')
    install()
    # Prove the format conversion only changes layout on the exact generated frames.
    hashes=[]
    for tag,filtergraph in [('source','format=yuv420p'),('roundtrip','format=nv12,format=yuv420p')]:
        s.cool(threshold=62,minimum=4)
        s.job(tag,[exe,*CHECKED,*source(SD,90),'-vf',filtergraph,'-c:v','rawvideo','-threads','1',
                   '-f','hash','-hash','sha256','-'],tail=4,timeout=45)
        hashes.append(encoded_hash((s.root/(tag+'.out')).read_bytes()))
    need(hashes[0]==hashes[1],'source conversion mismatch')
    s.mark('pixel_check',method='yuv420p-nv12-yuv420p',source_sha256=hashes[0],frames=90)
    tests.encoding(s,smoke=True)
    rows=[r for r in windows.read(s.root/'events.jsonl') if r['event']=='quality']
    need(len(rows)==2,'missing CPU or hardware score')
    return dict(scores=rows,packing='nv12',roundtrip=True)
