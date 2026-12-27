"""Single fixed-size synthetic GPT image for the boot test. No device arguments."""
import binascii
import os
from pathlib import Path
import stat
import struct
import uuid

SECTOR=4096
MIB=1<<20
PARTITION=224*MIB
SIZE=PARTITION+2*MIB
TOTAL=SIZE//SECTOR
FIRST=MIB//SECTOR
LAST=FIRST+PARTITION//SECTOR-1
COUNT=128
STRIDE=128
BLOCKS=COUNT*STRIDE//SECTOR
DISK='813d55bb-e7ca-4331-8155-a36565048739'
ID='ceba7f8d-515f-4a68-8182-882acb4ecddc'
TYPE='0fc63daf-8483-4772-8e79-3d69d8477de4'
HEADER='<8sIIIIQQQQ16sQIII'
ROW='<16s16sQQQ72s'

def require(ok,why):
    if not ok:raise ValueError(why)

def guid(s):return uuid.UUID(s).bytes_le

def sectors():
    mbr=bytearray(SECTOR)
    struct.pack_into('<B3sB3sII',mbr,446,0,b'\0\x02\0',0xee,b'\xff'*3,1,TOTAL-1)
    mbr[510:512]=b'\x55\xaa'
    entries=bytearray(COUNT*STRIDE)
    struct.pack_into(ROW,entries,0,guid(TYPE),guid(ID),FIRST,LAST,0,'lab'.encode('utf-16le'))
    def header(h,t,p):
        size=struct.calcsize(HEADER)
        block=bytearray(SECTOR)
        struct.pack_into(HEADER,block,0,b'EFI PART',0x10000,size,0,0,h,t,2+BLOCKS,TOTAL-2-BLOCKS,
                         guid(DISK),p,COUNT,STRIDE,binascii.crc32(entries))
        struct.pack_into('<I',block,16,binascii.crc32(block[:size]))
        return block
    return {0:mbr,1:header(1,TOTAL-1,2),2:entries,
            TOTAL-1-BLOCKS:entries,TOTAL-1:header(TOTAL-1,1,TOTAL-1-BLOCKS)}

def check(d):
    require(d.is_file() and d.resolve()==d and d.stat().st_size==SIZE,'disk file')
    with d.open('rb') as f:
        for j,expected in sectors().items():
            f.seek(j*SECTOR)
            require(f.read(len(expected))==expected,'GPT changed')
        f.seek(FIRST*SECTOR+65536+64)
        require(f.read(8)==b'_BHRfS_M','Btrfs superblock')

def create(directory):
    p=directory/'partition.raw'
    root=directory/'os.raw'
    require(directory.is_relative_to(Path('/dev/shm')) and directory==directory.resolve()
            and directory.stat().st_uid==os.getuid() and not directory.stat().st_mode&0o077,'private tmpfs')
    st=p.lstat()
    require(st.st_size==PARTITION and st.st_uid==os.getuid() and st.st_nlink==1 and
            stat.S_ISREG(st.st_mode),'synthetic filesystem')
    with root.open('xb') as dst,p.open('rb') as src:
        dst.truncate(SIZE)
        for sector,blob in sectors().items():
            dst.seek(sector*SECTOR)
            dst.write(blob)
        # Sparse tmpfs input contains only the metadata and test executable.
        import errno
        i=0
        while i<PARTITION:
            try:i=os.lseek(src.fileno(),i,os.SEEK_DATA)
            except OSError as exc:
                if exc.errno==errno.ENXIO:break
                raise
            end=min(os.lseek(src.fileno(),i,os.SEEK_HOLE),PARTITION)
            require(i<end,'invalid sparse run')
            dst.seek(FIRST*SECTOR+i)
            while i<end:
                b=os.pread(src.fileno(),min(MIB,end-i),i)
                require(len(b)>0,'incomplete filesystem')
                dst.write(b)
                i+=len(b)
    check(root)
    return root
