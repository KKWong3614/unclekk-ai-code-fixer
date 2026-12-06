"""dogfood 测试：mean() 的正常路径与空列表边界。

预期契约：mean([]) 应返回 0.0（空输入的安全默认值），不得抛 ZeroDivisionError。
"""
import os
import sys
import unittest

# 根据环境变量选择被测实现目录：BUGGY 或 FIXED
TARGET = os.environ.get("DOGFOOD_TARGET", "buggy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, TARGET))

from calc import mean  # noqa: E402


class TestMean(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(mean([1, 2, 3]), 2.0)

    def test_single(self):
        self.assertEqual(mean([5]), 5.0)

    def test_negative(self):
        self.assertEqual(mean([-1, -2, -3]), -2.0)

    def test_empty_returns_zero(self):
        # 边界：空列表应返回 0.0，buggy 版会抛 ZeroDivisionError
        self.assertEqual(mean([]), 0.0)


if __name__ == "__main__":
    unittest.main()
