#!/usr/bin/env bash
# 本 skill 自己的零警告门:让 skill 的工具脚本吃自己的狗粮。
# scripts/ 下的脚本必须通过本标准自己定义的那套规则,否则这个 skill 就是在教一套、做另一套。
#
# 规则不另立一份:--config / --config-file 直接指向 assets/templates/pyproject.toml,
# 也就是被 scaffold 出去的项目所用的那一份,两边不可能各自漂移。
# assets/templates/ 下的模板本身不在这里检:它们含 __PACKAGE_NAME__ 占位,
# 必须先 scaffold 才可解析,由生成项目自己的 ./ci.sh 负责。
#
# 工具经 uvx 拉隔离副本:干净机器免预装,也不会误用 Anaconda / 全局那份 ruff/mypy。
# 不钉版本是有意的——跟模板 dev 组一样不钉,skill 脚本因此和它 scaffold 出的项目
# 受同一条会移动的标尺约束;工具升级带来的新规则应当在这里先红,而不是流到用户项目里。
set -euo pipefail

cd "$(dirname "$0")"
CONFIG="assets/templates/pyproject.toml"

uvx ruff format --check --config "$CONFIG" scripts/
uvx ruff check --config "$CONFIG" scripts/
uvx mypy --strict --config-file "$CONFIG" scripts/
echo "✓ 全绿"
