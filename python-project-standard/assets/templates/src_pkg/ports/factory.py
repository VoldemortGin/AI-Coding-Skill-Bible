"""唯一装配缝:按 settings 选实现并注入。默认 mock,未知配置显式抛错。

业务代码不写裸厂商名,只调 make_*();切换实现 = 改一个 env。
"""

from __PACKAGE_NAME__.adapters.mock import MockEmbedder, MockLLM
from __PACKAGE_NAME__.core.settings import settings
from __PACKAGE_NAME__.ports.protocols import LLM, Embedder


def make_llm() -> LLM:
    match settings.llm_provider:
        case "mock":
            return MockLLM()
        case "openai":
            # lazy import:只有选了该 provider 才碰 SDK
            from __PACKAGE_NAME__.adapters.openai_llm import OpenAILLM

            return OpenAILLM()
        case other:
            raise ValueError(f"未知 llm_provider: {other!r}")


def make_embedder() -> Embedder:
    match settings.embedder_provider:
        case "mock":
            return MockEmbedder()
        case other:
            raise ValueError(f"未知 embedder_provider: {other!r}")
