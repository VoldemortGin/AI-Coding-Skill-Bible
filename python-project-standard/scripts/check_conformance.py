#!/usr/bin/env python3
"""检查一个 Python 项目是否符合本规范的关键结构不变量。

用法:
    python check_conformance.py [PROJECT_ROOT]   # 默认当前目录

退出码非 0 表示有违规;适合放进 CI 或 pre-commit。
这是规范里少数可"硬强制"的部分——其余靠 ci.sh 那条门 + skill 让 AI 默认遵循。
"""

import ast
import sys
import tomllib
from pathlib import Path

# 厂商 / 重型 SDK 黑名单:这些只允许出现在 adapters/ 下(核心与领域代码零 SDK import)
SDK_DENYLIST = frozenset(
    {
        "openai",
        "anthropic",
        "cohere",
        "voyageai",
        "mistralai",
        "google",
        "qdrant_client",
        "pinecone",
        "weaviate",
        "chromadb",
        "pymilvus",
        "lancedb",
        "transformers",
        "sentence_transformers",
        "torch",
        "vllm",
        "langchain",
        "llama_index",
        "boto3",
    }
)


def _find_package(root: Path) -> tuple[Path | None, list[str]]:
    problems: list[str] = []
    src = root / "src"
    if not src.is_dir():
        problems.append("缺少 src/ 目录:必须用 src 布局(src/<pkg>/)。")
        return None, problems
    pkgs = [d for d in src.iterdir() if d.is_dir() and (d / "__init__.py").is_file()]
    if not pkgs:
        problems.append("src/ 下没有含 __init__.py 的包目录。")
        return None, problems
    if len(pkgs) > 1:
        problems.append(
            f"src/ 下有多个包目录({', '.join(p.name for p in pkgs)});应只有一个。"
        )
    pkg = pkgs[0]
    if pkg.name == "src":
        problems.append("包名是 'src':请用真实包名(自用也别 import src)。")
    return pkg, problems


def _module_has_code(path: Path) -> bool:
    """模块是否含代码。

    只有「真正的 docstring」不算代码:模块的首个语句且是字符串字面量。
    其余任何语句都算代码——包括裸常量表达式(如 `42`)、非首语句的裸字符串、
    `pass`、赋值、import。空文件与纯注释文件解析后 body 为空,不算代码。
    """
    body = ast.parse(path.read_text(encoding="utf-8")).body
    if not body:
        return False
    first = body[0]
    is_docstring = (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    )
    return not (is_docstring and len(body) == 1)


def _relative_import_lines(path: Path) -> list[int]:
    """所有相对导入的行号(ast.walk 会下探函数体,函数内的延迟导入同样被抓)。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return sorted(
        n.lineno
        for n in ast.walk(tree)
        if isinstance(n, ast.ImportFrom) and n.level and n.level > 0
    )


def _first_party_import_lines(path: Path, package: str) -> list[int]:
    """所有导入本包的行号:相对导入,或以包名开头的绝对导入。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lines: set[int] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            if any(a.name.split(".")[0] == package for a in n.names):
                lines.add(n.lineno)
        elif isinstance(n, ast.ImportFrom) and (
            n.level or (n.module and n.module.split(".")[0] == package)
        ):
            lines.add(n.lineno)
    return sorted(lines)


def _imported_top_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                mods.add(a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom) and not n.level and n.module:
            mods.add(n.module.split(".")[0])
    return mods


def check(root: Path) -> list[str]:
    problems: list[str] = []
    pkg, pkg_problems = _find_package(root)
    problems.extend(pkg_problems)

    if pkg is not None:
        init = pkg / "__init__.py"
        text = init.read_text(encoding="utf-8")
        if "beartype_this_package" not in text and "beartype.claw" not in text:
            problems.append(f"{init.relative_to(root)} 未安装 beartype claw hook。")

        core = pkg / "core"
        if not core.is_dir():
            problems.append("缺少 core/:settings/logging/prompts 的统一来源。")
        else:
            core_init = core / "__init__.py"
            if not core_init.is_file():
                problems.append("缺少 core/__init__.py。")
            elif _module_has_code(core_init):
                problems.append(
                    "core/__init__.py 含代码:必须保持空"
                    "(否则 logging/prompts 等会在 hook 前被导入而漏检)。"
                )
            settings = core / "settings.py"
            if not settings.is_file():
                problems.append("缺少 core/settings.py。")
            elif _first_party_import_lines(settings, pkg.name):
                problems.append(
                    "core/settings.py import 了一方模块:它必须是 beartype 叶子"
                    "(只依赖标准库 + 第三方)。"
                )

        # 包内一律绝对导入(见规范 §7.1):相对导入在散文件跑法 / IDE 右键 Run 下必挂
        for py in pkg.rglob("*.py"):
            lines = _relative_import_lines(py)
            if lines:
                where = ", ".join(map(str, lines))
                problems.append(
                    f"{py.relative_to(root)} 有相对导入(行 {where}):"
                    f"包内一律用绝对导入 from {pkg.name}.X import Y。"
                )

        # 模型无关:厂商 SDK 只允许在 adapters/ 下出现
        adapters = pkg / "adapters"
        for py in pkg.rglob("*.py"):
            if py.is_relative_to(adapters):
                continue  # 在 adapters/ 下,允许 import SDK
            leaked = _imported_top_modules(py) & SDK_DENYLIST
            if leaked:
                problems.append(
                    f"{py.relative_to(root)} import 了厂商 SDK {sorted(leaked)}:"
                    "SDK 只允许在 adapters/ 下"
                    "(核心/领域代码零 SDK,经 ports/ 的 Protocol 调用)。"
                )

    # 仓库根锚点:core/settings.py 的 ROOT_DIR 从 CWD 向上找这个标记文件,缺了就抛错
    if not (root / ".project-root").is_file():
        problems.append(
            "缺少 .project-root:它标记仓库根,core/settings.py 靠它定位 ROOT_DIR。"
        )

    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        problems.append("缺少 pyproject.toml。")
    else:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        if data.get("tool", {}).get("mypy", {}).get("strict") is not True:
            problems.append("pyproject [tool.mypy] 未设 strict = true。")

    return problems


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    problems = check(root)
    if problems:
        print(f"✗ 不符合规范({len(problems)} 项):\n")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("✓ 通过关键结构检查。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
