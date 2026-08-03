"""全局配置、常量与路径的唯一来源:环境变量 + .env + configs/settings.yaml。

根锚点 ROOT_DIR、运行期可写目录 DATA_DIR / LOG_DIR、包内资源定位 resource_path()
全部在此定义;其他模块一律从这里导入,不要自己再算一次项目根。

beartype 叶子约束:本模块不得 import 任何本项目内、希望被检查的模块。
只依赖标准库 + pydantic / pydantic-settings(第三方依赖不受叶子约束限制)。
"""

import os
from importlib.resources import files
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)


def _find_project_root() -> Path:
    """从 CWD 逐级向上找标记文件 .project-root,定位仓库根。

    用专用标记而不是 pyproject.toml:monorepo 下每个子包都有 pyproject.toml,
    向上找会停在子包根;.project-root 只放在仓库根,"向上找第一个"天然停对地方。

    找不到即抛错,绝不静默退回 Path.cwd() —— 那会让 ROOT_DIR 变成"你碰巧在哪"。
    非源码部署(wheel / 容器)或需要在项目树外运行时,用 APP_ROOT_DIR 显式指定。
    注意 APP_ROOT_DIR 不是 Settings 的字段(ROOT_DIR 在 Settings 实例化之前就要用),
    只能在这里直接 os.getenv 读;前缀 APP_ 只是与 Settings 的 env_prefix 保持一致。
    """
    if env_root := os.getenv("APP_ROOT_DIR"):
        return Path(env_root).resolve()
    cwd = Path.cwd()
    # cwd 自身必须参与匹配:在仓库根运行时,锚就在当前目录而不在 parents 里
    for parent in [cwd, *cwd.parents]:
        if (parent / ".project-root").is_file():
            return parent
    raise RuntimeError(
        f"未找到仓库根标记文件 .project-root(已从 {cwd} 逐级向上找到文件系统根)。\n"
        "请在项目树内运行,或设 APP_ROOT_DIR=<仓库根绝对路径> 显式指定根目录。"
    )


ROOT_DIR: Path = _find_project_root()


# —— 复杂全局变量用嵌套模型表达,yaml / env 都能填 ——
class RetrieverConfig(BaseModel):
    top_k: int = 5
    rerank_model: str = "cohere/rerank-v4.0-fast"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_",  # APP_IS_DEBUG、APP_BEARTYPE_ON ...
        env_nested_delimiter="__",  # APP_RETRIEVER__TOP_K 覆盖嵌套字段
        env_file=".env",
        env_file_encoding="utf-8",
        yaml_file=ROOT_DIR / "configs" / "settings.yaml",
        extra="ignore",
    )

    is_debug: bool = False  # 日志级别、prompt 缓存等(与 beartype 解耦)
    beartype_on: bool = True  # 运行时类型检查总开关;仅生产设 APP_BEARTYPE_ON=false

    # provider 选择(唯一装配缝按 env 切换;默认 mock,离线/CI 可跑)
    llm_provider: str = "mock"
    embedder_provider: str = "mock"

    # 运行期可写目录(默认锚定项目根;部署可用 APP_*_DIR 覆盖)
    data_dir: Path = ROOT_DIR / "data"
    log_dir: Path = ROOT_DIR / "logs"

    # 复杂结构化配置(来自 configs/settings.yaml,可被 env 覆盖)
    retriever: RetrieverConfig = RetrieverConfig()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # 优先级从高到低:构造参数 > 环境变量 > .env > yaml > secrets
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )


settings = Settings()

_PKG = __name__.split(".")[0]  # 顶层包名,重命名安全

DATA_DIR: Path = settings.data_dir
LOG_DIR: Path = settings.log_dir


def resource_path(relative: str) -> Path:
    """包内自带资源的路径(假设文件系统安装,如 Docker/服务器部署)。

    zip 安装场景请改用 importlib.resources.as_file 上下文管理器。
    """
    return Path(str(files(_PKG))) / relative
