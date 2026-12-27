"""Assemble a single reviewable patch. Never modify the application's source."""
from pathlib import Path
import argparse, difflib, hashlib, json, re, shutil, subprocess, tempfile

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'summit/eyelinux'
LAYERS=[HERE.parents[1]/'resilience/headroom/ui/eyelinux-ui.patch', HERE.parent/'idleapp/corner-refresh.patch']
NAMES=['src/backend.cpp','src/theme.cpp','src/theme.h','src/Main.qml','src/i18n/da.json','tests/eyelinux_tests.cpp']
WORDS={
    'Shared memory is nearly full: %1 of %2 free.':('Only %1 of %2 shared memory is free.','Kun %1 ud af %2 delt hukommelse er ledig.'),
    'Shared memory can hold few more files.':('Shared memory is nearly out of file slots.','Der er kun plads til få filer mere i delt hukommelse.'),
    'Apps can fail or close when they need more, even with %1 of RAM available.':('Apps may quit even with %1 of RAM free.','Apps kan lukke, selv med %1 ledig RAM.'),
    'Apps can fail or close when they need more.':('Apps may quit.','Apps kan lukke.'),
    'Little RAM is available: %1.':('Only %1 of RAM is available.','Der er kun %1 ledig RAM.'),
    'Programs were recently waiting for memory, so apps can stall.':('Apps recently had to wait for memory.','Apps har ventet på hukommelse.'),
    'Save your work if you can, then close programs you no longer need.':('Save your work and close unused apps.','Gem dit arbejde, og luk ubrugte apps.'),
    'This does not always free shared memory. If it stays low, save everything and restart when convenient.':('If space stays low, restart after saving.','Genstart efter at have gemt, hvis pladsen stadig er knap.'),
    'Measured at %1. Refresh for a new reading.':('Reading at %1. Refresh to check again.','Målt kl. %1. Opdatér for at tjekke igen.'),
    'Measured at %1. The latest check has no newer memory reading.':('Reading at %1. No newer memory reading.','Målt kl. %1. Ingen nyere måling.'),
}

def require(x,why):
    if not x:raise ValueError(why)
def once(s,before,after):
    require(s.count(before)==1, before)
    return s.replace(before,after)
def apply(patch,work):
    text=patch.read_text()
    lines=re.findall(r'^(?:--- a/|\+\+\+ b/)(.+)$',text,flags=re.M)
    require(lines and set(lines)<={'summit/eyelinux/'+s for s in NAMES},'file names')
    subprocess.run(['patch','-s','-p1','--fuzz=0','--batch','--forward','--no-backup-if-mismatch'],
                   cwd=work,input=text.encode(),timeout=3,check=True)
def shorten(root):
    qml=root/'src/Main.qml'
    lang=root/'src/i18n/da.json'
    q,d=qml.read_text(),lang.read_text()
    trans=json.loads(d)
    for key,(en,da) in WORDS.items():
        require(all(sorted(re.findall(r'%\d+',s))==sorted(re.findall(r'%\d+',key)) for s in (en,da)),'translation')
        q=once(q,'"'+key+'"','"'+en+'"')
        d=once(d,'"'+key+'": "'+trans[key]+'"','"'+en+'": "'+da+'"')
    require(len(json.loads(d))==len(trans),'duplicate')
    q=once(q,'                        width: parent.width-14', '''                        // The attached scrollbar moves to the left in a mirrored layout.
                        x: Qt.application.layoutDirection === Qt.RightToLeft ? 14 : 0
                        width: parent.width-14''')
    qml.write_text(q)
    lang.write_text(d)
    # Exercise both layout directions and the accessibility object using
    # the real application. All readings and executables come from the test.
    p=root/'tests/eyelinux_tests.cpp'
    s=once(p.read_text(),'#include <QClipboard>','#include <QAccessible>\n#include <QClipboard>')
    s=once(s,'contains("no newer memory reading")','contains("No newer memory reading")')
    s=once(s,'        snap("low");',r'''        snap("low");
        const auto withinView=[&] {
            const auto box=text->mapRectToItem(details,QRectF(0,0,text->width(),text->height()));
            const bool rtl=QGuiApplication::layoutDirection()==Qt::RightToLeft;
            QVERIFY(box.left()>=(rtl ? 13 : -1) && box.right()<=details->width()-(rtl ? -1 : 13));
            QVERIFY(box.top()>=-1 && box.bottom()<=details->height()+1);
            QVERIFY(!text->property("truncated").toBool());
            auto *accessible=QAccessible::queryAccessibleInterface(text);
            QVERIFY(accessible && accessible->isValid());
            QCOMPARE(accessible->role(),QAccessible::AlertMessage);
            QCOMPARE(accessible->text(QAccessible::Name),text->property("text").toString());
        };
        withinView();
        window->resize(670,476);
        snap("small-english");
        withinView();''')
    s=once(s,'        snap("small-danish");',r'''        snap("small-danish");
        withinView();
        put(language,"ar\n");
        QTRY_COMPARE(QGuiApplication::layoutDirection(),Qt::RightToLeft);
        snap("small-rtl");
        withinView();
        put(language,"da\n");
        QTRY_COMPARE(QGuiApplication::layoutDirection(),Qt::LeftToRight);
        QTRY_VERIFY(text->property("text").toString().contains("31 MiB ud af"));
        QTest::qWait(100);''')
    p.write_text(s)
def content():
    with tempfile.TemporaryDirectory(dir=HERE,prefix='compose-') as d:
        base=Path(d)
        root=base/'summit/eyelinux'
        original={}
        for k in NAMES:
            p=SOURCE/k
            require(p==p.resolve() and p.stat().st_size<131072,'invalid input')
            (root/k).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,root/k)
            original[k]=p.read_text()
        for layer in LAYERS:apply(layer,base)
        shorten(root)
        updated={k:(root/k).read_text() for k in NAMES}
        diff=''.join(''.join(difflib.unified_diff(original[k].splitlines(True),updated[k].splitlines(True),
                      'a/summit/eyelinux/'+k,'b/summit/eyelinux/'+k)) for k in NAMES)
        for k in NAMES:(root/k).write_text(original[k])
        path=base/'out.patch'
        path.write_text(diff)
        apply(path,base)
        require(all((root/k).read_text()==updated[k] for k in NAMES),'round trip')
        return diff
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--check',action='store_true')
    a=arg.parse_args()
    patch=HERE/'desktop.patch'
    diff=content()
    if a.check:require(patch.read_text()==diff,'changed')
    else:patch.write_text(diff)
    print(hashlib.sha256(diff.encode()).hexdigest())
