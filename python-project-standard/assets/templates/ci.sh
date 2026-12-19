#!/usr/bin/env bash
# 唯一的零警告门:人和 agent 共用的「是否完成」判据。任一项非零即整体失败。
# 必须从仓库根运行(深子目录下 pytest 会静默收集 0 个用例)。
set -euo pipefail

# CI/完成门只读；写入式清理由 `make fmt` 在门前完成。
# 一律经项目 uv.lock:`--locked` 禁止命令静默改锁或漂到全局工具版本。
uv run --locked ruff format --check .
uv run --locked ruff check --no-fix .
uv run --locked mypy .
uv run --locked python scripts/check_conformance.py .   # 结构不变量(hook / 零 SDK 外泄 / 绝对导入…)
uv run --locked python scripts/check_drift.py           # 文档/工件漂移守卫
uv run --locked pytest                                  # 运行时类型(beartype)+ 行为 + 冒烟 + warnings-as-errors
echo "✓ 全绿"
