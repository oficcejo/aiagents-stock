import config
import openai
from deepseek_client import DeepSeekClient


class NodecodeClient(DeepSeekClient):
    """Nodecode API客户端

    基于 DeepSeekClient，复用其全部技术面/基本面/资金面分析 prompt 与
    chat/completions 调用逻辑，仅替换为 Nodecode 的 OpenAI 兼容网关配置。
    """

    # 系统的 DeepSeek 默认占位模型名：视为"未显式指定模型"
    _deepseek_default_placeholder = "deepseek-chat"

    def __init__(self, model=None):
        if not model or model == self._deepseek_default_placeholder:
            model = config.NODECODE_MODEL
        self.model = model
        self.api_key = config.NODECODE_API_KEY
        self.base_url = config.NODECODE_BASE_URL
        self.client = openai.OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )
