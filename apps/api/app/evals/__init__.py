"""
评估引擎包。

提供 EvalRunner 异步执行引擎、指标收集器和 LLM-as-a-judge 评判模块，
用于对每个 eval case 触发一次 Agent Run 并收集多维度指标写入 eval_results。
"""

from app.evals.runner import EvalRunner

__all__ = ["EvalRunner"]
