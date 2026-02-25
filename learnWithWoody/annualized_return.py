import argparse
import math
import sys
import unittest


def annualized_rate(principal, profit, years):
    """计算年化收益率（年复合收益率）。

    principal: 初始本金
    profit: 期间总收益（正数）
    years: 年数
    返回年化收益率（小数，例如 0.03 表示 3%）
    """
    if principal <= 0 or years <= 0:
        raise ValueError("principal 和 years 必须为正数")
    final = principal + profit
    return (final / principal) ** (1.0 / years) - 1


def _format_percent(rate):
    return f"{rate:.6%}"


class TestAnnualizedRate(unittest.TestCase):
    def test_example(self):
        p = 3500000
        profit = 1680000
        years = 10
        expected = math.pow((p + profit) / p, 1.0 / years) - 1
        self.assertAlmostEqual(annualized_rate(p, profit, years), expected, places=12)

    def test_zero_profit(self):
        self.assertEqual(annualized_rate(1000, 0, 5), 0.0)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            annualized_rate(0, 100, 5)
        with self.assertRaises(ValueError):
            annualized_rate(1000, 100, -1)


def _main(argv=None):
    parser = argparse.ArgumentParser(description='计算年化收益率')
    parser.add_argument('--principal', '-p', type=float, default=3500000, help='本金')
    parser.add_argument('--profit', '-r', type=float, default=1680000, help='期间总收益')
    parser.add_argument('--years', '-y', type=float, default=10, help='年数')
    parser.add_argument('--test', action='store_true', help='运行单元测试')
    args = parser.parse_args(argv)

    if args.test:
        # run tests and exit
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestAnnualizedRate)
        runner = unittest.TextTestRunner()
        result = runner.run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)

    rate = annualized_rate(args.principal, args.profit, args.years)
    print(f"本金 {int(args.principal):,}，收益 {int(args.profit):,}，{args.years} 年期年化收益率: {_format_percent(rate)}")


if __name__ == '__main__':
    _main()
