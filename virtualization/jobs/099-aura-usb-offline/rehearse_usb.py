"""Guest-only transfer rehearsal. All device calls terminate in Python byte buffers."""
import argparse
import ast
import contextlib
import gzip
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
from types import SimpleNamespace
import runpy

HERE = Path(__file__).resolve().parent
integrity = runpy.run_path(str(HERE / "usb_integrity.py"))
SENDER = "cf7c6cf64aad2006a1f0fdd19b5c48f1d30bb8ecf62a47fa033cc4d0b786d268"
UTIL = "c524c37a3c65c94c8d57213ae4f8810cd3b1fd3fbf2e496130a1701d7cd06108"
WIRE = "770d01c90c2dc1f428019f6075d7749ed560c21c5578f99ec9762e9ab48c231c"


def definitions(path, pin, names, env):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError("Upstream Git source bytes changed")
    funcs = [node for node in ast.walk(ast.parse(data)) if isinstance(node, ast.FunctionDef) and node.name in names]
    if sorted(x.name for x in funcs) != sorted(names):
        raise ValueError("Unexpected source function set")
    exec(compile(ast.Module(funcs, type_ignores=[]),str(path),"exec"), env)
    return {name:env[name] for name in names}


class Serial:
    timeout = 3

    def __init__(self, scenario):
        self.buffer = bytearray()
        self.scenario = scenario

    def write(self, chunk):
        if self.scenario=="disconnect" and self.buffer:
            raise ConnectionError("Simulated disconnection")
        self.buffer.extend(chunk)
        return len(chunk)


def replay(source, path, pin, case):
    image = bytearray(path.read_bytes())
    if case=="bad-source":
        image[-1] ^= 1
    if hashlib.sha256(image).hexdigest() != pin:
        return "SOURCE_REFUSED"
    wire = Serial(case)
    env = dict(struct=struct, gzip=gzip, sys=sys, Feature=SimpleNamespace(DISABLE_DATA_CSUMS=1))
    util = definitions(source/"proxyclient/aura/proxyutils.py",UTIL,["compressed_writemem"],env)
    methods = definitions(source/"proxyclient/aura/proxy.py",WIRE,["writemem","data_checksum"],env)
    # The wire peer uses upstream's no-data-checksums framing. The full image is
    # independently compared after decompression, including loss with unchanged length.
    device = type("SimulatedCDC",(),methods)()
    device.is_kis=False
    device.debug=False
    device.enabled_features=1
    device.DATA_END_SENTINEL=0xB0CACC10
    device.CHECKSUM_SENTINEL=0xD0DECADE
    device.REQ_MEMWRITE=1
    device.dev=wire
    buffers={}
    def command(op, request):
        if op!=device.REQ_MEMWRITE:
            raise AssertionError("Unexpected command")
        device.destination,device.expected,_=struct.unpack("<QQI",request)
        wire.buffer.clear()
    def reply(op):
        if len(wire.buffer)!=device.expected+4 or wire.buffer[-4:]!=struct.pack("<I",device.DATA_END_SENTINEL):
            raise ValueError("Invalid serial framing")
        buffers[device.destination]=bytes(wire.buffer[:-4])
    device.cmd,device.reply=command,reply
    def decompress(src, count, dst, size):
        if wire.timeout is not None:
            raise AssertionError("Expected upstream decompressor timeout behavior")
        if case=="stall":
            print("DECOMPRESS_WAIT", flush=True, file=sys.__stdout__)
            time.sleep(3600)
        body=bytearray(gzip.decompress(buffers[src][:count]))
        if case=="short":
            return len(body)-1
        if case=="corrupt-body":
            body[-20] ^= 1
        if len(body)!=size:
            raise ValueError("Unexpected uncompressed length")
        buffers[dst]=body
        return len(body)
    state=SimpleNamespace(heap=SimpleNamespace(guarded_malloc=lambda n:contextlib.nullcontext(2)),
                          iface=device,proxy=SimpleNamespace(gzdec=decompress))
    # Replay the published sender's transfer, header/BootArgs checks and final
    # acknowledgement boundary. No modeled privileged snapshots or CPU entry.
    sender_path=source/"proxyclient/tools/chainload.py"
    data=sender_path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=SENDER:
        raise ValueError("Unknown sender")
    tree=ast.parse(integrity["with_readback"](data))
    embedded = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == "verify_submitted")
    rendered_env = {"hashlib": hashlib}
    exec(compile(ast.Module([embedded], type_ignores=[]), str(sender_path), "exec"), rendered_env)
    func=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="stage_t6050")
    board_env = dict(u=SimpleNamespace(adt={"/chosen": SimpleNamespace(chip_id=0x6050, board_id=14)}),
                     p=SimpleNamespace(get_chipid=lambda: 0x6050))
    class FixtureTree(dict):
        model = "unmatched" if case=="wrong-board" else "Mac17,6"
        target_type = "J716c"
    board_env["u"].adt=FixtureTree(board_env["u"].adt)
    try:
        exec(compile(ast.Module(func.body[:2],type_ignores=[]),str(sender_path),"exec"),board_env)
    except ValueError:
        if case!="wrong-board":
            raise
        return "BOARD_REFUSED"
    calls=[ast.unparse(x) for x in func.body]
    start=calls.index("u.compressed_writemem(staged, image, True)")
    end=calls.index("vector(staged + RAW_ENTRY, bootargs_addr)")
    send=func.body[start:end+1]
    checked=False
    def upload(dest,body,progress):
        util["compressed_writemem"](state,dest,body,False)
    base=16*1024*1024
    def read(address,size):
        if base<=address<base+len(image):
            offset=address-base
            result=buffers[base][offset:offset+size]
        else:
            result=buffers[address][:size]
        if case=="bad-bootargs" and address==1:
            return b"?"*size
        return result
    ack=[]
    def vector(*unused):
        if not checked:
            raise AssertionError("Handoff with no readback")
        ack.append(1)
        if case=="lost-ack":
            raise ConnectionAbortedError("Acknowledgement unknown")
    # Use opaque tokens outside the simulated image for the fixture metadata.
    image.extend(bytes(4))
    struct.pack_into("<Q",image,0x820,base)
    fake= dict(u=SimpleNamespace(compressed_writemem=upload),staged=base,image=image,p=SimpleNamespace(
        dc_cvac=lambda *a:None,ic_ivau=lambda *a:None), iface=SimpleNamespace(writemem=lambda a,b:buffers.update({a:b}),readmem=read),
        blobs=[],copy_boot_blobs=lambda *a:None,bootargs_addr=1,tba=b"synthetic bootargs",packed_size=len(image),
        footprint=struct.unpack_from("<Q",image,0x818)[0],LOAD_HEADER_OFFSET=0x808,LOAD_HEADER=struct.Struct("<8sIIQQ"),
        adt_addr=3,adt=b"synthetic tree",args=SimpleNamespace(quiet=False),vector=vector,RAW_ENTRY=0x800)
    def check_readback(read_fn,start_addr,body):
        nonlocal checked
        digest=rendered_env["verify_submitted"](read_fn,start_addr,body)
        checked=digest==hashlib.sha256(body).hexdigest()
        return digest
    fake["verify_submitted"]=check_readback
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(ast.Module(send,type_ignores=[]),str(sender_path),"exec"),fake)
    except ConnectionAbortedError:
        assert case=="lost-ack" and len(ack)==1
        return "ACK_UNKNOWN_NO_RETRY"
    except (ValueError,ConnectionError,AssertionError) as error:
        assert not ack
        expected_error = {"short": AssertionError, "disconnect": ConnectionError,
                          "corrupt-body": ValueError, "bad-bootargs": ValueError}
        if type(error) is not expected_error.get(case):
            raise
        if case == "corrupt-body" and str(error) != "Submitted image readback differs":
            raise
        return "REFUSED_BEFORE_ACK"
    assert len(ack)==1 and checked and wire.timeout==3
    return "ONE_SIMULATED_ACK"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("package",type=Path)
    parser.add_argument("digest")
    parser.add_argument("--case")
    args=parser.parse_args()
    if args.case:
        print(replay(args.source,args.package,args.digest,args.case))
        return
    expected={"good":"ONE_SIMULATED_ACK","bad-source":"SOURCE_REFUSED","wrong-board":"BOARD_REFUSED","disconnect":"REFUSED_BEFORE_ACK",
              "corrupt-body":"REFUSED_BEFORE_ACK","short":"REFUSED_BEFORE_ACK","bad-bootargs":"REFUSED_BEFORE_ACK",
              "lost-ack":"ACK_UNKNOWN_NO_RETRY","stall":"DEADLINE"}
    results={}
    for case,goal in expected.items():
        import tempfile
        with tempfile.TemporaryFile() as output:
            try:
                rc=integrity["run_once"]([sys.executable,"-IB",__file__,*sys.argv[1:],"--case",case],
                                         8 if case=="stall" else 30,stdout=output)
                output.seek(0)
                if rc:
                    raise RuntimeError("Failed fixture: "+case)
                result=output.read().decode().strip()
            except subprocess.TimeoutExpired:
                output.seek(0)
                if case != "stall" or output.read().strip() != b"DECOMPRESS_WAIT":
                    raise RuntimeError("Unexpected deadline outside the stalled decompressor")
                result="DEADLINE"
            if result!=goal:
                raise ValueError("Unexpected result for "+case+": "+result)
            results[case]=result
    print(json.dumps(dict(cases=results,file_sha256=args.digest,backend="BYTE_BUFFERS_ONLY",
                          full_submitted_bytes_compared=True,hardware_contact=False),sort_keys=True))


if __name__=="__main__":
    main()
