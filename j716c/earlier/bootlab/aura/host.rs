// SPDX-License-Identifier: MIT AND GPL-2.0-only
// Link the unchanged Aura Rust sources with a minimal in-memory NVMe interface.
// A fixed, read-only regular file stands in for the disk. There is no block-device access.
extern crate alloc;
pub use std::println;
#[allow(non_camel_case_types)]
type c_size_t = usize;
#[path = "/src/chainload.rs"] mod chainload;
#[path = "/src/trial.rs"] mod trial;
#[path = "/src/nvme.rs"] mod nvme;
#[path = "/src/gpt.rs"] mod gpt;
use std::ffi::{CString,c_void};
use std::fs::{File,read,read_to_string};
use std::os::unix::fs::FileExt;
use std::sync::{Mutex,OnceLock};

const BS:usize=4096;
struct Disk {
    file:File,
    sectors:u64,
    marker:u64,
    fault:String,
    pending:Option<[u8;BS]>,
    saved:Option<[u8;BS]>,
    reads:u64,
    writes:u32,
    flushes:u32,
    verified:bool,
}
static DISK:OnceLock<Mutex<Disk>>=OnceLock::new();
fn disk()->std::sync::MutexGuard<'static, Disk>{DISK.get().unwrap().lock().unwrap()}

#[no_mangle]
pub extern "C" fn nvme_dma_uncertain()->bool {false}
#[no_mangle]
pub unsafe extern "C" fn nvme_read_blocks(ns:u32,lba:u64,buf:*mut c_void,n:u32)->bool {
    let mut d=disk();
    if ns!=1 || buf.is_null() || n==0 || n>256 || lba>=d.sectors || n as u64>d.sectors-lba {
        return false;
    }
    // The original loader's allocation contract supplies n complete blocks.
    let out=unsafe{std::slice::from_raw_parts_mut(buf as *mut u8,n as usize*BS)};
    if d.file.read_exact_at(out,lba*BS as u64).is_err() {return false}
    d.reads+=n as u64;
    if d.marker>=lba && d.marker<lba+n as u64 {
        let off=(d.marker-lba) as usize*BS;
        if let Some(data)=d.saved.as_ref(){
            out[off..off+BS].copy_from_slice(data);
        }
    }
    true
}
#[no_mangle]
pub unsafe extern "C" fn nvme_read(ns:u32,lba:u64,buf:*mut c_void)->bool {
    if !unsafe{nvme_read_blocks(ns,lba,buf,1)} {return false}
    let mut d=disk();
    if lba==d.marker {
        if d.writes>0 && d.flushes>0 && !d.verified {
            d.verified=true;
            if d.fault=="verify" {return false}
            if d.fault=="wrong" { unsafe{*(buf as *mut u8).add(BS-1)^=1;} }
        } else if d.writes==0 && d.fault=="changed" {
            // Emulate another writer changing the marker before it can be spent.
            unsafe{*(buf as *mut u8)^=1;}
        }
    }
    true
}
#[no_mangle]
pub unsafe extern "C" fn nvme_write(ns:u32,lba:u64,buf:*const c_void)->bool {
    let mut d=disk();
    assert!(ns==1 && lba==d.marker && lba<d.sectors && !buf.is_null());
    assert_eq!(d.writes,0);
    d.writes+=1;
    let mut before=[0u8;BS];
    d.file.read_exact_at(&mut before,lba*BS as u64).unwrap();
    assert_eq!(&before[..6],b"armed\n");
    before[..6].copy_from_slice(b"spent\n");
    let proposed=unsafe{std::slice::from_raw_parts(buf as *const u8,BS)};
    // Reject even a one-byte change outside the state prefix.
    assert_eq!(before.as_slice(),proposed);
    if d.fault=="write"{return false}
    d.pending=Some(before);
    true
}
#[no_mangle]
pub extern "C" fn nvme_flush(ns:u32)->bool {
    let mut d=disk();
    assert_eq!(ns,1);
    assert!(d.pending.is_some());
    d.flushes+=1;
    let new=d.pending.take();
    if d.fault=="flush"{return false}
    if d.fault!="lost"{d.saved=new;}
    true
}
fn load(spec:&str, expected:&str, allow:bool, retry:&str) -> (String,bool) {
    let path=CString::new(spec).unwrap();
    let mut image=std::ptr::null_mut();
    let mut size=0usize;
    let mut proxy=false;
    let mut trial=[0u8;128];
    assert!(retry.len()<trial.len());
    trial[..retry.len()].copy_from_slice(retry.as_bytes());
    let dest=if allow {trial.as_mut_ptr() as *mut _} else {std::ptr::null_mut()};
    let rc=unsafe{chainload::rust_load_image(path.as_ptr(),&mut image,&mut size,&mut proxy,
                                             dest,trial.len())};
    assert_eq!(rc,0);
    assert!(!image.is_null() && size>0 && size<=256*1024*1024);
    let actual=unsafe{std::slice::from_raw_parts(image as *const u8,size)};
    let compare=read(expected).unwrap();
    assert!(compare.as_slice()==actual,"selected payload differs");
    unsafe{chainload::rust_free_image(image,size);}
    let n=trial.iter().position(|x|*x==0).unwrap();
    (String::from_utf8(trial[..n].to_vec()).unwrap(),proxy)
}
fn main() {
    let f=File::open("/disk").unwrap();
    let info=f.metadata().unwrap();
    assert!(info.is_file() && info.len()%BS as u64==0);
    let args=read_to_string("/expect/requests").unwrap();
    let mut rows=args.lines();
    let marker=rows.next().unwrap().parse::<u64>().unwrap();
    let fault=rows.next().unwrap().to_owned();
    assert!(matches!(&fault[..],"normal"|"write"|"flush"|"lost"|"verify"|"wrong"|"changed"));
    DISK.set(Mutex::new(Disk{file:f,sectors:info.len()/BS as u64,marker,fault,pending:None,saved:None,
                              reads:0,writes:0,flushes:0,verified:false})).ok().unwrap();
    let mut count=0;
    for row in rows {
        if row=="@restart" {
            // Simulated cold boot. Keep only the durable marker sector.
            let mut d=disk();
            d.fault="normal".to_owned();
            d.pending=None;
            d.verified=false;
            d.writes=0;
            d.flushes=0;
            continue
        }
        let i=count;
        let parts:Vec<&str>=row.split('\t').collect();
        assert_eq!(parts.len(),5);
        let (chosen,proxy)=load(parts[0],&format!("/expect/{i}"),parts[1]=="yes",parts[2]);
        assert_eq!(chosen,parts[3]);
        assert_eq!(proxy,parts[4]=="yes");
        let d=disk();
        println!("CHECK {} {} {} {} {} {} {} {}",i,(!chosen.is_empty()) as u8,
            proxy as u8,d.writes,d.flushes,d.verified as u8,d.saved.is_some() as u8,d.reads);
        count+=1;
    }
    assert!(count>=1);
}
