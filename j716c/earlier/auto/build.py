from pathlib import Path
h=Path(__file__).resolve().parent
p=h/'eyelinux-auto'
p.write_text('#!/usr/bin/python3 -IB\nGUARD='+repr((h/'guard.py').read_text())+'\n'+(h/'client.py').read_text())
p.chmod(0o700)
compile(p.read_text(),str(p),'exec')
