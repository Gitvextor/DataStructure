import os
import sys


def get_resource_path(relative_path, anchor_file=None, levels_up=0):
    """
    同时兼容：
    1. 开发时：python xxx.py
    2. 打包后：双击 exe

    `anchor_file` 用来指定相对路径基准文件；
    `levels_up` 允许从 anchor 所在目录向上回退若干层。
    """
    if getattr(sys, "frozen", False):
        base_path = os.path.dirname(sys.executable)
    else:
        if anchor_file is None:
            anchor_file = __file__
        base_path = os.path.dirname(os.path.abspath(anchor_file))

    for _ in range(max(0, int(levels_up))):
        base_path = os.path.dirname(base_path)

    return os.path.normpath(os.path.join(base_path, relative_path))


def normalize_resource_path(path_value, anchor_file=None, levels_up=0):
    if not path_value:
        return path_value
    if os.path.isabs(path_value):
        normalized = os.path.normpath(path_value)
        if os.path.exists(normalized):
            return normalized

        parts = normalized.replace("\\", "/").split("/")
        markers = (
            "lastMap",
            "resultOutput",
            "gurobiOutput",
            "integration_reports",
            "output",
            "大作业物流车队",
            "visualization",
            "assets",
            "models",
        )
        for marker in markers:
            if marker in parts:
                rel_path = os.path.join(*parts[parts.index(marker):])
                return get_resource_path(rel_path, anchor_file=anchor_file, levels_up=levels_up)
        return normalized
    return get_resource_path(path_value, anchor_file=anchor_file, levels_up=levels_up)


def to_relative_path(path_value, anchor_file=None, levels_up=0):
    if not path_value:
        return path_value

    base_path = get_resource_path(".", anchor_file=anchor_file, levels_up=levels_up)
    normalized_path = os.path.normpath(path_value)

    if not os.path.isabs(normalized_path):
        return normalized_path

    try:
        if os.path.commonpath([base_path, normalized_path]) == base_path:
            return os.path.relpath(normalized_path, base_path)
    except ValueError:
        pass

    return normalized_path
