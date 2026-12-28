"""统一 AI 适配层：服务端白名单内的 OpenAI 兼容供应商共用实现（DeepSeek / 千问 / 豆包 / 智谱）。"""
import json
import logging
import time
from typing import Iterator
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.common.codes import BizCode

from .exceptions import AiTimeoutError, AiUpstreamError

log = logging.getLogger("studypath")

MAX_CONNECTIONS = 20
MAX_KEEPALIVE_CONNECTIONS = 10
RETRY_SLEEP_SECONDS = 1.0


def get_provider(provider: str) -> dict:
    """按服务端白名单取供应商配置；地址非 https 或无主机名直接拒绝。"""
    conf = (getattr(settings, "AI_PROVIDERS", None) or {}).get(provider)
    if not conf:
        raise ImproperlyConfigured(f"AI_PROVIDERS 未配置供应商：{provider}")
    parsed = urlparse(str(conf.get("base_url", "")).rstrip("/"))
    if parsed.scheme != "https" or not parsed.hostname:
        raise ImproperlyConfigured(f"供应商 {provider} 的 base_url 必须为 https 地址")
    return conf


def list_providers() -> list[dict]:
    """给前端向导的脱敏供应商清单（绝不返回 base_url / key_regex / extra_body）。"""
    items: list[dict] = []
    for pid in (getattr(settings, "AI_PROVIDERS", None) or {}):
        conf = get_provider(pid)
        models = list(conf.get("models") or [])
        if not models:
            continue
        items.append({
            "id": pid,
            "label": conf.get("label", pid),
            "models": models,
            "default_model": conf.get("default_model") or models[0],
            "key_hint": conf.get("key_hint", ""),
            "console_url": conf.get("console_url", ""),
            "free_tier_note": conf.get("free_tier_note", ""),
        })
    return items


def _upstream_error(status_code: int, label: str) -> AiUpstreamError:
    """上游 4xx/5xx 映射为平台 502/50201 + reason；绝不映射成平台 401。"""
    if status_code in (401, 403):
        return AiUpstreamError("AI 密钥无效或已失效，请重新配置", data={"reason": "KEY_INVALID"})
    if status_code == 402:
        return AiUpstreamError(f"{label} 账户余额不足，请充值后重试", data={"reason": "INSUFFICIENT_BALANCE"})
    if status_code == 429:
        return AiUpstreamError("AI 服务请求过于频繁或已达额度上限，请稍后再试", data={"reason": "RATE_LIMITED"})
    if status_code == 404:
        return AiUpstreamError("当前账号未开通所选模型，请先在供应商控制台开通", data={"reason": "MODEL_UNAVAILABLE"})
    if status_code in (400, 422):
        return AiUpstreamError("AI 无法处理本次内容，请精简或修改后重试", data={"reason": "BAD_REQUEST"})
    return AiUpstreamError("AI 服务开小差了，请稍后再试", data={"reason": "UPSTREAM_ERROR"})


def _new_httpx_client(timeout, limits):
    """延迟导入 httpx：未安装依赖时不影响 Django 配置加载与其他接口运行。"""
    try:
        import httpx
    except ImportError as exc:
        raise ImproperlyConfigured("httpx 未安装，请先执行 pip install -r requirements.txt") from exc
    return httpx.Client(timeout=timeout, follow_redirects=False, limits=limits)


class ChatClient:
    """OpenAI 兼容 Chat Completions 适配器；明文 Key 只作方法入参，不在实例上缓存。"""

    def __init__(self, provider: str, model: str) -> None:
        self.provider = provider
        self.conf = get_provider(provider)
        self.label = str(self.conf.get("label") or provider)
        self.base_url = str(self.conf["base_url"]).rstrip("/")
        self.model = model
        self.extra_body = dict(self.conf.get("extra_body") or {})
        self.timeout_args = (
            float(getattr(settings, "AI_READ_TIMEOUT", 30.0)),
            float(getattr(settings, "AI_CONNECT_TIMEOUT", 5.0)),
        )

    def _timeout(self):
        import httpx

        read_s, connect_s = self.timeout_args
        return httpx.Timeout(read_s, connect=connect_s)

    def _limits(self):
        import httpx

        return httpx.Limits(max_connections=MAX_CONNECTIONS, max_keepalive_connections=MAX_KEEPALIVE_CONNECTIONS)

    @staticmethod
    def _headers(api_key: str) -> dict:
        return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    @staticmethod
    def _elapsed_ms(started: float) -> int:
        return max(int((time.perf_counter() - started) * 1000), 0)

    def _payload(self, messages: list[dict], *, stream: bool, max_tokens: int, temperature: float) -> dict:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        payload.update(self.extra_body)
        return payload

    def test_key(self, api_key: str) -> tuple[bool, str, int]:
        """最小对话测试连通性，返回 (ok, reason, latency_ms)，不抛上游异常。"""
        import httpx

        started = time.perf_counter()
        payload = {
            **self.extra_body,
            "model": self.model,
            "messages": [{"role": "user", "content": "ping"}],
            "stream": False,
            "max_tokens": 1,
            "temperature": 0,
        }
        try:
            with _new_httpx_client(self._timeout(), self._limits()) as client:
                resp = client.post(f"{self.base_url}/chat/completions", json=payload, headers=self._headers(api_key))
        except httpx.TimeoutException:
            return False, "TIMEOUT", self._elapsed_ms(started)
        except httpx.HTTPError:
            return False, "UNREACHABLE", self._elapsed_ms(started)
        latency = self._elapsed_ms(started)
        if resp.status_code != 200:
            reason = (_upstream_error(resp.status_code, self.label).data or {}).get("reason", "UPSTREAM_ERROR")
            return False, reason, latency
        try:
            body = resp.json()
            body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError):
            return False, "UPSTREAM_ERROR", latency
        return True, "OK", latency

    def chat(
        self, api_key: str, messages: list[dict], *, max_tokens: int = 512, temperature: float = 0.3
    ) -> tuple[str, dict]:
        """非流式调用：超时 / 5xx / 网络错误重试 1 次；4xx 不重试。"""
        import httpx

        payload = self._payload(messages, stream=False, max_tokens=max_tokens, temperature=temperature)
        for attempt in range(2):
            try:
                with _new_httpx_client(self._timeout(), self._limits()) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions", json=payload, headers=self._headers(api_key)
                    )
            except httpx.TimeoutException:
                if attempt == 0:
                    continue
                raise AiTimeoutError("AI 响应超时，请稍后再试", data={"reason": "TIMEOUT"}) from None
            except httpx.HTTPError:
                if attempt == 0:
                    continue
                raise AiUpstreamError("无法连接 AI 服务，请检查网络后重试", data={"reason": "UNREACHABLE"}) from None
            if resp.status_code >= 500:
                if attempt == 0:
                    time.sleep(RETRY_SLEEP_SECONDS)
                    continue
                raise _upstream_error(resp.status_code, self.label)
            if resp.status_code >= 400:
                raise _upstream_error(resp.status_code, self.label)
            try:
                body = resp.json()
                content = body["choices"][0]["message"]["content"] or ""
                return content.strip(), body.get("usage") or {}
            except (KeyError, IndexError, TypeError, ValueError):
                if attempt == 0:
                    continue
                raise AiUpstreamError("AI 返回内容异常，请稍后再试", data={"reason": "BAD_RESPONSE"}) from None
        raise AiUpstreamError("AI 服务开小差了，请稍后再试", data={"reason": "UPSTREAM_ERROR"})  # pragma: no cover

    @staticmethod
    def _parse_chunk_events(chunk: dict) -> Iterator[dict]:
        """从上游 JSON 分片中提取 usage 与 delta.content（忽略 reasoning_content）。"""
        usage = chunk.get("usage")
        if usage:
            yield {"type": "usage", "usage": usage}
        for choice in chunk.get("choices") or []:
            text = (choice.get("delta") or {}).get("content")
            if text:
                yield {"type": "delta", "text": text}

    def _iter_sse_lines(self, lines, deadline: float) -> Iterator[dict]:
        """逐行消费上游 SSE：处理总时限、心跳注释、[DONE] 与 JSON 分片。"""
        for line in lines:
            if time.monotonic() > deadline:
                yield {
                    "type": "error", "status": "timeout", "code": BizCode.AI_TIMEOUT,
                    "message": "AI 响应超时，请稍后再试", "reason": "TIMEOUT",
                }
                return
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                yield {"type": "done"}
                return
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if isinstance(chunk, dict):
                yield from self._parse_chunk_events(chunk)
        yield {"type": "done"}

    def chat_stream(
        self, api_key: str, messages: list[dict], *, max_tokens: int = 1024, temperature: float = 0.3
    ) -> Iterator[dict]:
        """流式调用：yield delta / usage / done / error 字典；只取 delta.content。"""
        import httpx

        payload = self._payload(messages, stream=True, max_tokens=max_tokens, temperature=temperature)
        payload["stream_options"] = {"include_usage": True}
        deadline = time.monotonic() + float(getattr(settings, "AI_STREAM_TOTAL_TIMEOUT", 120.0))
        try:
            with _new_httpx_client(self._timeout(), self._limits()) as client:
                with client.stream(
                    "POST", f"{self.base_url}/chat/completions", json=payload, headers=self._headers(api_key)
                ) as resp:
                    if resp.status_code >= 400:
                        err = _upstream_error(resp.status_code, self.label)
                        reason = (err.data or {}).get("reason", "UPSTREAM_ERROR")
                        yield {
                            "type": "error", "status": "error", "code": err.code,
                            "message": err.message, "reason": reason,
                        }
                        return
                    yield from self._iter_sse_lines(resp.iter_lines(), deadline)
        except httpx.TimeoutException:
            yield {
                "type": "error", "status": "timeout", "code": BizCode.AI_TIMEOUT,
                "message": "AI 响应超时，请稍后再试", "reason": "TIMEOUT",
            }
        except httpx.HTTPError:
            yield {
                "type": "error", "status": "error", "code": BizCode.AI_UPSTREAM_ERROR,
                "message": "无法连接 AI 服务，请检查网络后重试", "reason": "UNREACHABLE",
            }
        except Exception:
            log.exception("ai_stream_unexpected")
            yield {
                "type": "error", "status": "error", "code": BizCode.INTERNAL_ERROR,
                "message": "AI 服务异常，请稍后再试", "reason": "INTERNAL",
            }


def get_client(provider: str, model: str) -> ChatClient:
    """无状态适配器：每次按用户所选供应商与模型新建，不跨请求缓存。"""
    return ChatClient(provider, model)
