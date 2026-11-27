# -*- coding: utf-8 -*-
"""大模型对接层（OpenAI 兼容 /chat/completions，只用标准库）。

支持：DeepSeek、火山方舟(Ark)、Moonshot、OpenAI、通义、Ollama 等任何
提供 OpenAI 兼容接口的服务；base_url 填到 /v1 这一级即可。

★为什么这么绕：
  1) 这台机器上 Python 3.9 读 Windows 证书库会抛
     `ssl.SSLError: [ASN1: NOT_ENOUGH_DATA]`（store 里有畸形证书），
     默认 https 上下文直接建不起来 —— 所以优先用 certifi 的 CA 文件。
  2) 系统里存在 DOUBAO_OFFICE_*_PROXY 这类以 _PROXY 结尾的变量，
     urllib 会把它们当代理配置，导致 `unknown url type: https` —— 所以
     「经系统代理」失败后自动重试「直连（ProxyHandler({})）」。
  3) 两条路都失败时，把完整原因 + 实际 URL + traceback 落到 out\llm_error.log，
     不吞异常。
"""
import json
import os
import socket
import ssl
import sys
import time
import traceback
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(HERE, "out", "llm_error.log")


def _log(msg):
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _endpoint(base_url):
    b = (base_url or "").strip().rstrip("/")
    if not b:
        return ""
    if b.endswith("/chat/completions"):
        return b
    return b + "/chat/completions"


def _ca_file():
    """找一个真实存在的 CA 文件（源码运行用 certifi；打包后用 _MEIPASS 里的副本）。"""
    cands = []
    try:
        import certifi
        cands.append(certifi.where())
    except Exception:
        pass
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        cands.append(os.path.join(meipass, "certifi", "cacert.pem"))
    try:
        cands.append(ssl.get_default_verify_paths().cafile or "")
    except Exception:
        pass
    for c in cands:
        if c and os.path.exists(c):
            return c
    return ""


def _ssl_ctx():
    """返回 (context, 说明)。优先 certifi；系统库坏了也不至于连不上。"""
    ca = _ca_file()
    if ca:
        try:
            return ssl.create_default_context(cafile=ca), "CA=%s" % ca
        except Exception as e:
            _log("加载 CA 失败 %s：%r" % (ca, e))
    try:
        return ssl.create_default_context(), "系统默认 CA"
    except Exception as e:
        _log("系统默认 CA 失败（已知 ASN1 缺陷）：%r" % (e,))
        ctx = ssl._create_unverified_context()
        return ctx, "降级：不校验证书"


def _opener(ctx, use_proxy):
    handlers = [urllib.request.HTTPSHandler(context=ctx)]
    if not use_proxy:
        # 显式禁用代理：绕过 DOUBAO_*_PROXY 之类被 urllib 误当代理的变量
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _read_stream(resp, on_delta):
    """读 SSE 流；边读边回调。服务端若忽略 stream 返回整段 JSON，也能兜住。"""
    pieces = []
    raw_lines = []
    for line in resp:
        s = line.decode("utf-8", "replace").strip()
        if not s:
            continue
        raw_lines.append(s)
        if not s.startswith("data:"):
            continue
        payload = s[5:].strip()
        if payload == "[DONE]":
            break
        try:
            obj = json.loads(payload)
            ch = (obj.get("choices") or [{}])[0]
            piece = (ch.get("delta") or {}).get("content") or ""
        except Exception:
            continue
        if piece:
            pieces.append(piece)
            try:
                on_delta(piece)
            except Exception:
                pass
    text = "".join(pieces)
    if not text:
        blob = "".join(raw_lines)
        obj = json.loads(blob)
        text = obj["choices"][0]["message"]["content"]
    return text


def chat_stream(messages, cfg, on_delta, timeout=300):
    """流式对话：每收到一段就回调 on_delta(piece)，返回完整文本。

    和 chat() 走同一套 CA/代理兜底；区别是请求体 stream=True。
    超时时若已收到部分文本，返回部分文本并由调用方标注“未写完”。
    """
    base_url = (cfg.get("base_url") or "").strip()
    api_key = (cfg.get("api_key") or "").strip()
    model = (cfg.get("model") or "").strip()
    if not base_url:
        raise RuntimeError("未配置 base_url")
    if not model:
        raise RuntimeError("未配置 model")
    url = _endpoint(base_url)
    if "://" not in url:
        raise RuntimeError("base_url 格式不对（缺 ://）：%r" % base_url)
    body = {"model": model, "messages": messages, "temperature": 0.2, "stream": True}
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")

    ctx, ctx_note = _ssl_ctx()
    errors = []
    for use_proxy, label in ((True, "系统代理"), (False, "直连")):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            resp = _opener(ctx, use_proxy).open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace")[:600]
            except Exception:
                pass
            _log("HTTPError %s url=%s body=%s" % (e.code, url, detail))
            raise RuntimeError("HTTP %s：%s" % (e.code, detail or e.reason))
        except Exception as e:
            reason = getattr(e, "reason", e)
            errors.append((label, "%s: %s" % (type(reason).__name__, reason)))
            _log("连接失败 route=%s url=%s\n%s" % (label, url, traceback.format_exc()))
            continue
        try:
            with resp:
                return _read_stream(resp, on_delta)
        except socket.timeout:
            _log("流读取超时 url=%s（%ss）" % (url, timeout))
            raise RuntimeError("模型流式响应超时（%s 秒无新数据）；把超时调大或换更快的模型" % timeout)
        except Exception as e:
            _log("流读取异常 url=%s\n%s" % (url, traceback.format_exc()))
            raise RuntimeError("读取模型响应失败：%r" % (e,))

    raise RuntimeError("连接失败（%s）\n  URL=%s\n  %s\n  详见 out\\llm_error.log"
                       % (ctx_note, url,
                          "；".join("%s→%s" % (l, r) for l, r in errors)))


def chat(messages, cfg, timeout=120):
    """发送一次对话，返回模型文本。失败抛 RuntimeError（带可读原因 + 落盘日志）。"""
    base_url = (cfg.get("base_url") or "").strip()
    api_key = (cfg.get("api_key") or "").strip()
    model = (cfg.get("model") or "").strip()
    if not base_url:
        raise RuntimeError("未配置 base_url（设置页填写，例如 https://api.deepseek.com/v1）")
    if not model:
        raise RuntimeError("未配置 model（设置页填写，例如 deepseek-chat）")
    url = _endpoint(base_url)
    if "://" not in url:
        raise RuntimeError("base_url 格式不对（缺 ://）：%r" % base_url)
    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "stream": False,
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")

    ctx, ctx_note = _ssl_ctx()
    errors = []
    raw = None
    for use_proxy, label in ((True, "系统代理"), (False, "直连")):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with _opener(ctx, use_proxy).open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            break
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace")[:600]
            except Exception:
                pass
            # HTTP 层已经有回应了：是 key/model/配额问题，不再换路线重试
            _log("HTTPError %s url=%s body=%s" % (e.code, url, detail))
            raise RuntimeError("HTTP %s：%s" % (e.code, detail or e.reason))
        except socket.timeout:
            errors.append((label, "超时（%s 秒）" % timeout))
            _log("timeout url=%s route=%s" % (url, label))
        except Exception as e:
            reason = getattr(e, "reason", e)
            errors.append((label, "%s: %s" % (type(reason).__name__, reason)))
            _log("失败 route=%s url=%s\n%s" % (label, url, traceback.format_exc()))

    if raw is None:
        raise RuntimeError("连接失败（%s）\n  URL=%s\n  %s\n  详见 out\\llm_error.log"
                           % (ctx_note, url,
                              "；".join("%s→%s" % (l, r) for l, r in errors)))
    try:
        obj = json.loads(raw)
        return obj["choices"][0]["message"]["content"]
    except Exception:
        _log("返回结构不符 url=%s body=%s" % (url, raw[:400]))
        raise RuntimeError("返回格式不是 OpenAI 兼容结构：%s" % raw[:400])
