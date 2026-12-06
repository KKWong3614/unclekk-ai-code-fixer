"""dogfood 目标模块：简单的统计工具（含一个真实边界 bug）。"""


def mean(values):
    """返回数值列表的算术平均值。"""
    if not values:
        return 0.0
    return sum(values) / len(values)
