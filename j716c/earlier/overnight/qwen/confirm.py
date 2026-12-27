"""Check every comparable Mac prompt and quality task without running a model."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'qwen'))
from verified import MODEL,ROOT,Q,LAB,REV,require,header
sys.path[:0]=[str(Q),str(Q.parent),str(Q.parent/'quality'),str(ROOT/'benchmarks/match')]
from codec import Codec
from engine import prompts,digest
from branch import fixture,prepare
from branches import EXPECTED,FIXTURE
import quality
def run():
    manifest=header()
    folder=MODEL if MODEL.is_dir() else LAB/'hf/weights'
    codec=Codec(folder)
    source=ROOT/'benchmarks/results/macos-2026-12-11-eyelinux/qwen4'
    def mac(name):
        records=list(map(json.loads,(source/(name+'.jsonl')).read_bytes().splitlines()))
        require(records[0]['revision']==REV and records[0]['model']==manifest['repo']
                and records[0]['backend']=='metal' and not records[0]['mtp'],'mismatched checkpoint')
        return records[1:]
    trial=mac('widequality')[-1]
    require(trial['task_source']==hashlib.sha256(Path(quality.__file__).read_bytes()).hexdigest(),'task file')
    require(quality.totals(trial['rows'])==trial['scores'],'incorrect totals')
    require(set(quality.CASES)==set(trial['rows']),'missing quality tasks')
    lengths=[]
    for key,(question,_) in quality.CASES.items():
        ids=codec.chat(question)
        require(trial['rows'][key]['input_sha256']==digest(ids),'chat encoding mismatch')
        lengths.append(len(ids))
    for record in mac('widetext'):
        ids=codec.chat('What is 17 + 25? Reply only with the number.')
        require(record['input_sha256']==digest([ids]) and record['stopped'],'first text')
    count=0
    for name in ('wide','widelong','wideboundary','widepower','widereverse'):
        for r in mac(name):
            rows=prompts(r['prompt_tokens'],r.get('batch',1),248320)
            require(r['input_sha256']==digest(rows),'synthetic inputs')
            count+=1
    doc,qs,answers=fixture()
    rows,common=prepare(codec,doc,qs,2048,12)
    require(digest([doc,qs,answers])==FIXTURE and len(common)==1050 and
          [len(x) for x in rows]==[1079]*4,'inventory differences')
    require([digest([codec.encode(x)]) for x in answers]==EXPECTED,'inventory targets')
    print('Verified',len(lengths),'chat tasks, lengths',min(lengths),max(lengths),
          'and',count,'timing records plus exact first-text and inventory IDs.')
if __name__=='__main__':run()
