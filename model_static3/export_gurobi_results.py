"""Compatibility runner for the static Gurobi exporter.

小白说明：
老师或队友通常会按说明书运行：
    python model_static3/export_gurobi_results.py

但当前项目里，真正的静态 Gurobi 代码在 output/model_static3。
这个文件只负责把请求转发过去，不改任何 Gurobi 求解逻辑。
"""

import os
import sys


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_STATIC_DIR = os.path.join(PROJECT_ROOT, "output", "model_static3")

for path in (PROJECT_ROOT, REAL_STATIC_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

from output.model_static3.export_gurobi_results import main, run_gurobi  # noqa: E402


if __name__ == "__main__":
    main()

