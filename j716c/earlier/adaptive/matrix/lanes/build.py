"""Build the topology-aware version in a separate private folder."""
from pathlib import Path
import importlib.util
D=Path(__file__).resolve().parent
def build():
    spec=importlib.util.spec_from_file_location('original_recipe',D.parent/'build.py')
    recipe=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recipe)
    # Preserve the pinned upstream CPU module paths and compiler options.
    recipe.D=D
    recipe.build()
if __name__=='__main__':build()
