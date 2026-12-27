import runpy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent)); runpy.run_path(str(Path(__file__).resolve().parent/'browser_lab.py'),run_name='__main__')
