"""Deterministic quant engine for IndexPilot AI.

All financial arithmetic (capping, rebalance diffs, divisor adjustments, and
risk/concentration metrics) lives in pure Python modules here so the LLM never
performs unverified math.
"""
