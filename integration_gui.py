import os
import runpy
from path_utils import get_resource_path


if __name__ == "__main__":
    target = get_resource_path("gui_main.py", __file__)
    runpy.run_path(target, run_name="__main__")
