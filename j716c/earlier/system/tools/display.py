"""Do DCP drivers have separate batched, head-of-line and single completions?"""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from structure import relate,require
from flush import controls,reaches

K={'batch':'30batched_swap_complete_ap_gated','single':'22swap_complete_ap_gated',
   'async':'24swap_complete_async_swap','head':'32swap_complete_head_of_line_gated',
   'signal':'19shared_event_signalE','done':'16surface_completeEP18','notice':'swap_info_notify_dispatch_gated'}
C=[('batch','single',1),('single','async',1),('single','head',1),('async','head',2),
   ('single','done',1),('head','done',1),('single','signal',1),('single','notice',2)]
def grouped(read,keys,facts,check_call):
    lines=read('batch')
    idx,=[i for i,(op,_,_) in enumerate(lines) if op=='bl']
    check_call('batch','single',idx)
    graph=controls(lines)
    require(idx>0 and reaches(graph,0,idx) and len(graph[idx])==1 and
            reaches(graph,graph[idx][0],idx),'missing iteration')
    return dict(single_completion_call_inside_loop=True,
        active_handler_on_J716c_unknown=True,frame_clock_unknown=True)
def timing(read,keys,facts,check_call):
    seq=read('period')
    loads=sum(op.startswith('ld') for op,_,_ in seq)
    require(loads and len(facts['period'][1])==1,'period body')
    return dict(period_memory_operations=loads,selected_interval_known=False)
def main():
    return {'framebuffer':relate('IOMobileGraphicsFamily-DCP',K,C,grouped),
            'display':relate('AppleMobileDispT605X-DCP',{'period':'19getMinFramePeriodNs',
            'attributes':'27get_timing_attributes_gated','capability':'21supports_hw_vsync_off'},[],timing)}
if __name__=='__main__':print(json.dumps(main(),sort_keys=True,indent=2))
