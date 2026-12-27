"""Create an offline diagnostic patch. No app titles, namespace details or window IDs."""
from pathlib import Path
import difflib, os, re, subprocess as sp, sys, tempfile
from textwrap import dedent
BASE=Path(__file__).resolve().parent
SOURCE=Path.home()/'eyelinux/tools/eyelinux-visuals'
def replace_once(s,old,new):
    if s.count(old)!=1:raise ValueError('review changed QML')
    return s.replace(old,new)
def build():
    src=(SOURCE/'Handoff.qml').read_text()
    live=Path('/run/eyelinux/Handoff.qml')
    if live.exists():
        loaded=live.read_text().replace('/run/eyelinux/theme/', '/usr/share/plymouth/themes/eyelinux/').replace('/run/eyelinux/iris/','/usr/share/eyelinux/iris/')
        assert loaded==src
    q=replace_once(src,'function interrupt() {','''function interrupt(reason) {
        // Only fixed categories. Preserve the original immediate yield.
        if (!finished) milestone("stop-" + reason)''')
    for prev,label in [('if (appOpen) ','toplevel'),('if (probedOutput && output !== probedOutput) ','output'),
                       ('if (event.name === "openwindow") root.','window-event'),
                       ('&& name !== "omarchy-notifications") root.','layer-event')]:
        q=replace_once(q,prev+'interrupt()',prev+f'interrupt("{label}")')
    q=replace_once(q,'root.interrupt()', 'root.interrupt(exitCode === 2 ? "probe-layer" : "probe-output")')
    assert 'interrupt()' not in q
    rel='tools/eyelinux-visuals/Handoff.qml'
    patch=''.join(difflib.unified_diff(src.splitlines(True),q.splitlines(True),'a/'+rel,'b/'+rel))
    (BASE/'focus-reason.patch').write_text(patch)
    sp.run(['git','apply','--check',str(BASE/'focus-reason.patch')],cwd=SOURCE.parents[1],check=True)
    return q

def checks(q):
    with tempfile.TemporaryDirectory(prefix='focus-offline-') as d:
        tmp=Path(d)
        (tmp/'Handoff.qml').write_text(q)
        for f in ['ready.py','test_ready_focus.py']:
            s=(SOURCE/f).read_text()
            if f.startswith('test_'):s=s.replace('of [0, 9, 65,','of [0, 9, 30, 65,')
            (tmp/f).write_text(s)
        sp.run([sys.executable,'-I','-B',tmp/'test_ready_focus.py'],cwd=tmp,check=True)
        func=re.search(r'^    function interrupt.*?^    }',q,re.S|re.M)[0]
        raw=dedent(re.search(r'^        function onRawEvent.*?^        }',q,re.S|re.M)[0])
        js=func+'\n'+raw+'\n'+r"""
const assert = require('node:assert/strict')
let reasons=[], interrupted=false, finished=false
function milestone(msg) { reasons.push(msg) }
const root={interrupt, focusFilm:true}
for(const name of ["eyelinux-handoff","omarchy-background","omarchy-dock","omarchy-notifications","omarchy-bar"])
    onRawEvent({name:"openlayer",data:name})
assert(!finished && !interrupted)
for(const [kind,data,expected] of [
    ["openwindow","a random title","window-event"],["openlayer","omarchy-polkit","layer-event"],
    ["openlayer","a random namespace","layer-event"]]) {
    reasons=[];finished=interrupted=false
    onRawEvent({name:kind,data})
    onRawEvent({name:kind,data})
    assert(finished && interrupted)
    assert.deepEqual(reasons,["stop-"+expected])
}
"""
        sp.run(['node','-e',js],cwd=tmp,check=True)
        print('Checked interrupt categories, prompt priority and marker privacy')
if __name__=='__main__':checks(build())
