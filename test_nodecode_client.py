"""
Nodecode 客户端与工厂函数的单元测试。

运行方式：
  python3 -m pytest test_nodecode_client.py -v

覆盖行为：
  - 设置了 NODECODE_API_KEY 时，工厂返回 NodecodeClient
  - 未设置 NODECODE_API_KEY（且未设置 OrcaRouter/NVIDIA）时，工厂返回 DeepSeekClient
  - 优先级：OrcaRouter > NVIDIA NIM > Nodecode > DeepSeek
  - NodecodeClient 默认使用 https://api.nodecode.ai/v1 与 nodecode-cyber-v1
  - 显式传入 DeepSeek 默认占位模型名时，自动落到 NODECODE_MODEL
  - 显式传入自定义模型时，模型名透传
  - config_manager.validate_config 接受仅配置 Nodecode 的设置，并支持写入/刷新
  - SmartMonitorDeepSeek 在配置 NODECODE_API_KEY 时路由至 Nodecode
  - model_config 预置列表中包含 nodecode-cyber-v1
"""

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def clean_env():
    """隔离各 provider 环境变量，避免宿主机 .env 干扰。"""
    keys = (
        "NODECODE_API_KEY",
        "NODECODE_BASE_URL",
        "NODECODE_MODEL",
        "ORCAROUTER_API_KEY",
        "NVIDIA_API_KEY",
        "DEEPSEEK_API_KEY",
        "DEFAULT_MODEL_NAME",
    )
    with patch.dict(os.environ, {}, clear=False):
        for k in keys:
            os.environ.pop(k, None)
        yield


def test_factory_returns_nodecode_when_configured():
    import config
    from llm_client import get_llm_client

    with patch.object(config, "ORCAROUTER_API_KEY", ""),          patch.object(config, "NVIDIA_API_KEY", ""),          patch.object(config, "NODECODE_API_KEY", "sk-nc-test-1234567890"):
        client = get_llm_client()
        from nodecode_client import NodecodeClient
        assert isinstance(client, NodecodeClient)
        assert str(client.client.base_url) == "https://api.nodecode.ai/v1/"
        assert client.model == "nodecode-cyber-v1"
        assert client.api_key == "sk-nc-test-1234567890"


def test_factory_preserves_provider_priority():
    """OrcaRouter > NVIDIA NIM > Nodecode > DeepSeek，不影响既有 provider 优先级。"""
    import config
    from deepseek_client import DeepSeekClient
    from llm_client import get_llm_client
    from nodecode_client import NodecodeClient
    from orcarouter_client import OrcaRouterClient

    with patch.object(config, "ORCAROUTER_API_KEY", "sk-orca-test"),          patch.object(config, "NVIDIA_API_KEY", "nvapi-test"),          patch.object(config, "NODECODE_API_KEY", "sk-nc-test"):
        assert isinstance(get_llm_client(), OrcaRouterClient)

    with patch.object(config, "ORCAROUTER_API_KEY", ""),          patch.object(config, "NVIDIA_API_KEY", "nvapi-test"),          patch.object(config, "NODECODE_API_KEY", "sk-nc-test"):
        client = get_llm_client()
        assert type(client) is DeepSeekClient
        assert client.api_key == "nvapi-test"

    with patch.object(config, "ORCAROUTER_API_KEY", ""),          patch.object(config, "NVIDIA_API_KEY", ""),          patch.object(config, "NODECODE_API_KEY", "sk-nc-test"):
        assert isinstance(get_llm_client(), NodecodeClient)

    with patch.object(config, "ORCAROUTER_API_KEY", ""),          patch.object(config, "NVIDIA_API_KEY", ""),          patch.object(config, "NODECODE_API_KEY", ""),          patch.object(config, "DEEPSEEK_API_KEY", "sk-deepseek-test"):
        client = get_llm_client()
        assert type(client) is DeepSeekClient


def test_nodecode_default_base_url_and_model():
    import config

    assert config.NODECODE_BASE_URL == "https://api.nodecode.ai/v1"
    assert config.NODECODE_MODEL == "nodecode-cyber-v1"


def test_nodecode_custom_model_passed_through():
    import config
    from llm_client import get_llm_client

    with patch.object(config, "ORCAROUTER_API_KEY", ""),          patch.object(config, "NVIDIA_API_KEY", ""),          patch.object(config, "NODECODE_API_KEY", "sk-nc-test-123"):
        client = get_llm_client(model="nodecode-cyber-v1-preview")
        assert client.model == "nodecode-cyber-v1-preview"


def test_nodecode_maps_deepseek_default_placeholder():
    """显式传入 DeepSeek 默认占位模型名时，应落到 Nodecode 默认模型。"""
    import config
    from llm_client import get_llm_client

    with patch.object(config, "ORCAROUTER_API_KEY", ""),          patch.object(config, "NVIDIA_API_KEY", ""),          patch.object(config, "NODECODE_API_KEY", "sk-nc-test-123"):
        client = get_llm_client(model="deepseek-chat")
        assert client.model == "nodecode-cyber-v1"


def test_config_manager_accepts_nodecode_only_and_persists(tmp_path):
    """仅配置 Nodecode 密钥时，DeepSeek 密钥不再必填，且写入/读取往返正常。"""
    from config_manager import ConfigManager

    env_path = tmp_path / ".env"
    cm = ConfigManager(env_file=str(env_path))

    ok, _ = cm.validate_config({
        "DEEPSEEK_API_KEY": "",
        "ORCAROUTER_API_KEY": "",
        "NVIDIA_API_KEY": "",
        "NODECODE_API_KEY": "sk-nc-1234567890abcdef",
    })
    assert ok is True

    ok_empty, _ = cm.validate_config({
        "DEEPSEEK_API_KEY": "",
        "ORCAROUTER_API_KEY": "",
        "NVIDIA_API_KEY": "",
        "NODECODE_API_KEY": "",
    })
    assert ok_empty is False

    assert cm.write_env({
        "NODECODE_API_KEY": "sk-nc-1234567890abcdef",
        "NODECODE_BASE_URL": "https://api.nodecode.ai/v1",
        "NODECODE_MODEL": "nodecode-cyber-v1",
    }) is True
    loaded = cm.read_env()
    assert loaded["NODECODE_API_KEY"] == "sk-nc-1234567890abcdef"
    assert loaded["NODECODE_BASE_URL"] == "https://api.nodecode.ai/v1"
    assert loaded["NODECODE_MODEL"] == "nodecode-cyber-v1"


def test_config_reload_from_env_updates_nodecode():
    """reload_from_env() 刷新 NODECODE_* 与默认模型回退。"""
    import config

    with patch.object(config, "load_dotenv", lambda **kwargs: None),          patch.dict(os.environ, {
             "NODECODE_API_KEY": "sk-nc-reload-test",
             "NODECODE_BASE_URL": "https://api.nodecode.ai/v1",
             "NODECODE_MODEL": "nodecode-cyber-v1",
         }, clear=False):
        config.reload_from_env()
        assert config.NODECODE_API_KEY == "sk-nc-reload-test"
        assert config.NODECODE_BASE_URL == "https://api.nodecode.ai/v1"
        assert config.NODECODE_MODEL == "nodecode-cyber-v1"
        assert config.DEFAULT_MODEL_NAME == "nodecode-cyber-v1"

    # 恢复默认状态，避免污染后续测试
    with patch.object(config, "load_dotenv", lambda **kwargs: None):
        config.reload_from_env()


def test_smart_monitor_routes_to_nodecode_and_strips_trailing_slash():
    import config
    from smart_monitor_deepseek import SmartMonitorDeepSeek

    with patch.object(config, "ORCAROUTER_API_KEY", ""),          patch.object(config, "NODECODE_API_KEY", "sk-nc-monitor-test"),          patch.object(config, "NODECODE_BASE_URL", "https://api.nodecode.ai/v1/"),          patch.object(config, "NODECODE_MODEL", "nodecode-cyber-v1"):
        monitor = SmartMonitorDeepSeek(api_key="")
        assert monitor.provider_name == "Nodecode"
        assert monitor.api_key == "sk-nc-monitor-test"
        assert monitor.default_model == "nodecode-cyber-v1"
        assert monitor.headers["Authorization"] == "Bearer sk-nc-monitor-test"

        fake_resp = MagicMock()
        fake_resp.json.return_value = {"choices": [{"message": {"content": "OK"}}]}
        fake_resp.raise_for_status.return_value = None
        with patch("requests.post", return_value=fake_resp) as mock_post:
            out = monitor.chat_completion([{"role": "user", "content": "ping"}])
            assert out["choices"][0]["message"]["content"] == "OK"
            called_url = mock_post.call_args[0][0]
            assert called_url == "https://api.nodecode.ai/v1/chat/completions"
            assert mock_post.call_args[1]["json"]["model"] == "nodecode-cyber-v1"


def test_model_config_includes_nodecode_preset():
    import model_config

    assert "nodecode-cyber-v1" in model_config.model_options
