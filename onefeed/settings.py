"""运行时设置（一份 JSON，改完立即生效）。

设置分两类，前端要如实标出来：
- 立即生效：每轮条数、评论每页条数、registry 地址、插件目录（会重新发现插件）、自动更新
- 只影响下一次启动 / 只影响前端默认值：默认排序（前端读一次）、保留天数（每轮采集后 prune）

优先级：环境变量（ONEFEED_REGISTRY / ONEFEED_PLUGINS_DIR）> settings.json > 默认值。
环境变量是给部署与测试用的，不会写回磁盘。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from plugin_runtime.paths import state_root

DEFAULT_REGISTRY = "https://cdn.jsdelivr.net/gh/publieople/onefeed-plugins@main/registry.json"

# 平台冷却：同一个平台两次抓取之间至少隔多久（秒）。
# 平台风控看的是调用频率，抓得太密会直接给空列表或 403 —— 比抓慢更糟：
# 空列表会被当成「这个平台今天没内容」，用户看到的就是内容凭空变少。
# 0 = 不限。用户可以在设置里按平台覆盖。
DEFAULT_INTERVALS: dict[str, int] = {
    "bilibili": 300,
    "xiaohongshu": 600,
    "douyin": 600,
    "zhihu": 600,
    "zhihu-hot": 180,
    "juejin": 300,
    "v2ex": 300,
}
MAX_INTERVAL = 86400

DEFAULTS: dict[str, Any] = {
    "plugins_dir": "",
    "registry_url": "",
    "per_plugin_limit": 12,
    "comments_limit": 20,
    "default_sort": "freshness",
    "prune_days": 14,
    # {平台: 秒}；留空表示用 DEFAULT_INTERVALS。设成 0 = 该平台不限。
    "platform_intervals": {},
    # 自动更新：每轮采集前问一次 registry，有新版就静默升级。
    # 默认关：现场演示时远端悄悄改插件不是好事；要开就是一键。
    "auto_update": False,
    # AI 助手：base_url / model 可换任何 OpenAI 兼容网关；key 只进不出（GET /settings 会脱敏）。
    "ai_base_url": "https://api.deepseek.com/v1",
    "ai_model": "deepseek-chat",
    "ai_api_key": "",
    # 多模型顺序表：按顺序试，前一个超时 / 报错 / 额度用光就换下一个。
    # 留空时退回上面那组单模型字段（兼容旧配置）。
    "ai_providers": [],
    # 读图总结：图文笔记 / 视频封面会作为图片喂给多模态模型。
    # 关掉能省钱、也能避开不支持视觉的网关。
    "vision_summary": True,
    # Agent 化：模型拿工具自己搜、看结果、换词，而不是一次 JSON 计划 + 盲目 LIKE。
    # 出问题一键关掉就退回旧路径；ONEFEED_AI_AGENT=0 也能关（环境变量优先）。
    "ai_agent": True,
    # 011 起预算按 spec 的 max_tool_calls=10；010 时期是 6，真机上 6 次常在中途用满。
    "ai_agent_max_tools": 10,
    # 搜不到时自动抓一轮：库里 0 条 → 去平台采集 → 用同一条件重查，每轮最多一次。
    # 不是绕过限流：仍受上面的平台抓取间隔约束，只是省掉「等用户点允许」那一下。
    "agent_auto_pull": True,
    # AI 总结默认粒度。详情页右上角可以逐条临时改，这里定的是「新打开一条用哪档」。
    "summary_depth": "balanced",
    # 关注页默认布局：list（单列日期组）/ timeline（按作者）/ compact（两列紧凑）。
    "following_layout": "list",
    "web_search_url": "",
    "web_search_private": False,
    "rsshub_url": "https://rsshub.app",
    "rsshub_private": False,
}

ENV_KEYS = {"registry_url": "ONEFEED_REGISTRY", "plugins_dir": "ONEFEED_PLUGINS_DIR"}
SECRET_KEYS = ("ai_api_key",)
SORTS = ("freshness", "engagement")
# 与 summary.DEPTHS 对齐。settings 被 summary import，反过来引会成环，所以这里单列一份。
SUMMARY_DEPTHS = ("brief", "balanced", "detailed")
FOLLOWING_LAYOUTS = ("list", "timeline", "compact")
MAX_PROVIDERS = 5


def settings_file() -> Path:
    return state_root() / "settings.json"


def load() -> dict[str, Any]:
    data = dict(DEFAULTS)
    path = settings_file()
    if path.is_file():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            stored = {}
        if isinstance(stored, dict):
            for key in DEFAULTS:
                if key in stored:
                    data[key] = stored[key]
    for key, env in ENV_KEYS.items():
        value = os.environ.get(env)
        if value:
            data[key] = value
    return data


def platform_intervals(overrides: dict[str, Any] | None = None) -> dict[str, int]:
    """内置默认 + 用户覆盖，键是插件 id。0 表示不限。"""
    conf = load().get("platform_intervals") if overrides is None else overrides
    out = dict(DEFAULT_INTERVALS)
    if isinstance(conf, dict):
        for key, value in conf.items():
            try:
                seconds = int(value)
            except (TypeError, ValueError):
                continue
            out[str(key).strip()[:32]] = max(0, min(MAX_INTERVAL, seconds))
    return out


def registry_url() -> str:
    return str(load().get("registry_url") or DEFAULT_REGISTRY)


def resolve_plugins_dir(raw: str) -> Path:
    """空字符串 = 用宿主默认查找顺序；路径不存在就是配置错误，别静默回退。"""
    from plugin_runtime.host import default_plugins_dir
    if not raw:
        return default_plugins_dir()
    return Path(os.path.expanduser(str(raw)))


def _clean_providers(raw: Any) -> list[dict[str, Any]]:
    """把前端传来的模型顺序表收紧成宿主认识的形状。

    key 允许为空——保存时按 id 从旧配置里继承，前端只负责「不改就别写」。
    """
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise ValueError("ai_providers 必须是数组")
    if len(raw) > MAX_PROVIDERS:
        raise ValueError(f"最多配 {MAX_PROVIDERS} 个模型")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index} 个模型必须是对象")
        pid = str(item.get("id") or "").strip()[:24] or f"p{index}"
        pid = "".join(ch for ch in pid if ch.isalnum() or ch in "-_") or f"p{index}"
        if pid in seen:
            pid = f"{pid}-{index}"
        seen.add(pid)
        base = str(item.get("base_url") or "").strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            raise ValueError(f"「{item.get('name') or pid}」的接口地址必须是 http(s) 链接")
        model = str(item.get("model") or "").strip()[:64]
        if not model:
            raise ValueError(f"「{item.get('name') or pid}」缺模型名")
        enabled = item.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError("enabled 必须是 true / false")
        out.append({
            "id": pid,
            "name": str(item.get("name") or "").strip()[:24] or model,
            "base_url": base,
            "model": model,
            "key": str(item.get("key") or "").strip(),
            "enabled": enabled,
        })
    return out


def validate(patch: dict[str, Any]) -> dict[str, Any]:
    """只校验传进来的字段；返回归一化后的 patch。非法就抛 ValueError（带人话）。"""
    if not isinstance(patch, dict):
        raise ValueError("设置必须是一个 JSON 对象")
    out: dict[str, Any] = {}
    unknown = [k for k in patch if k not in DEFAULTS]
    if unknown:
        raise ValueError(f"未知设置项：{unknown}（可选 {sorted(DEFAULTS)}）")

    for key in ("web_search_url", "rsshub_url"):
        if key in patch:
            from .rss import normalized_url
            raw = str(patch[key] or "").strip()
            if not raw and key == "web_search_url":
                out[key] = ""
                continue
            url = normalized_url(raw or DEFAULTS[key])
            from urllib.parse import urlsplit
            if urlsplit(url).query:
                raise ValueError("搜索服务和 RSSHub 实例地址不能包含查询参数或凭据")
            out[key] = url.rstrip("/")
    for key in ("web_search_private", "rsshub_private"):
        if key in patch:
            if not isinstance(patch[key], bool): raise ValueError("私网授权必须明确为 true / false")
            out[key] = patch[key]
    if "plugins_dir" in patch:
        raw = str(patch["plugins_dir"] or "").strip()
        if raw:
            path = Path(os.path.expanduser(raw))
            # 盘符存在但设备没挂上（断掉的网络盘 / 未插的移动硬盘）时 is_dir() 会抛
            # PermissionError 而不是返回 False，这里一并按「不存在」处理。
            try:
                exists = path.is_dir()
            except OSError:
                exists = False
            if not exists:
                raise ValueError(f"插件目录不存在：{raw}")
        out["plugins_dir"] = raw

    if "registry_url" in patch:
        raw = str(patch["registry_url"] or "").strip()
        if raw and not raw.startswith(("http://", "https://")):
            raise ValueError("registry 地址必须是 http(s) 链接")
        out["registry_url"] = raw

    for key, low, high in (("per_plugin_limit", 1, 50), ("comments_limit", 1, 50),
                           ("prune_days", 1, 365)):
        if key not in patch:
            continue
        try:
            value = int(patch[key])
        except (TypeError, ValueError):
            raise ValueError(f"{key} 必须是整数") from None
        if not (low <= value <= high):
            raise ValueError(f"{key} 必须在 {low}–{high} 之间")
        out[key] = value

    if "platform_intervals" in patch:
        raw = patch["platform_intervals"]
        if not isinstance(raw, dict):
            raise ValueError("platform_intervals 必须是 {平台: 秒数} 这样的对象")
        cleaned: dict[str, int] = {}
        for key, value in raw.items():
            pid = str(key).strip()[:32]
            if not pid:
                continue
            try:
                seconds = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"「{pid}」的抓取间隔必须是整数秒") from None
            if not (0 <= seconds <= MAX_INTERVAL):
                raise ValueError(f"「{pid}」的抓取间隔必须在 0–{MAX_INTERVAL} 秒之间")
            cleaned[pid] = seconds
        out["platform_intervals"] = cleaned

    if "auto_update" in patch:
        value = patch["auto_update"]
        if not isinstance(value, bool):
            raise ValueError("auto_update 必须是 true / false")
        out["auto_update"] = value

    if "vision_summary" in patch:
        value = patch["vision_summary"]
        if not isinstance(value, bool):
            raise ValueError("vision_summary 必须是 true / false")
        out["vision_summary"] = value

    if "agent_auto_pull" in patch:
        value = patch["agent_auto_pull"]
        if not isinstance(value, bool):
            raise ValueError("agent_auto_pull 必须是 true / false")
        out["agent_auto_pull"] = value

    if "default_sort" in patch:
        value = str(patch["default_sort"] or "")
        if value not in SORTS:
            raise ValueError(f"default_sort 只能是 {', '.join(SORTS)}")
        out["default_sort"] = value

    if "ai_base_url" in patch:
        raw = str(patch["ai_base_url"] or "").strip().rstrip("/")
        if raw and not raw.startswith(("http://", "https://")):
            raise ValueError("ai_base_url 必须是 http(s) 链接（OpenAI 兼容网关，通常以 /v1 结尾）")
        out["ai_base_url"] = raw or DEFAULTS["ai_base_url"]

    if "ai_model" in patch:
        value = str(patch["ai_model"] or "").strip()
        out["ai_model"] = value or DEFAULTS["ai_model"]

    if "ai_api_key" in patch:
        out["ai_api_key"] = str(patch["ai_api_key"] or "").strip()

    if "ai_providers" in patch:
        out["ai_providers"] = _clean_providers(patch["ai_providers"])

    if "ai_agent" in patch:
        value = patch["ai_agent"]
        if not isinstance(value, bool):
            raise ValueError("ai_agent 必须是 true / false")
        out["ai_agent"] = value

    if "summary_depth" in patch:
        value = str(patch["summary_depth"] or "").strip()
        if value not in SUMMARY_DEPTHS:
            raise ValueError(f"summary_depth 只能是 {', '.join(SUMMARY_DEPTHS)}")
        out["summary_depth"] = value

    if "following_layout" in patch:
        value = str(patch["following_layout"] or "").strip()
        if value not in FOLLOWING_LAYOUTS:
            raise ValueError(f"following_layout 只能是 {', '.join(FOLLOWING_LAYOUTS)}")
        out["following_layout"] = value

    if "ai_agent_max_tools" in patch:
        try:
            value = int(patch["ai_agent_max_tools"])
        except (TypeError, ValueError):
            raise ValueError("ai_agent_max_tools 必须是整数") from None
        if not (1 <= value <= 12):
            raise ValueError("ai_agent_max_tools 必须在 1–12 之间")
        out["ai_agent_max_tools"] = value

    return out


def save(patch: dict[str, Any]) -> dict[str, Any]:
    normalized = validate(patch)
    current = load()
    for url_key, allow_key in (("web_search_url", "web_search_private"), ("rsshub_url", "rsshub_private")):
        if url_key in normalized and normalized[url_key] != current.get(url_key) and allow_key not in normalized:
            normalized[allow_key] = False
    # 环境变量覆盖的值不落盘（否则用户以为改了、实际还被 env 压着）
    stored = {k: v for k, v in current.items() if k not in ENV_KEYS or not os.environ.get(ENV_KEYS[k])}
    # 顺序表里 key 为空 = 沿用同 id 的旧 key：前端永远看不到明文，不能让它把已存的 key 冲掉。
    if "ai_providers" in normalized:
        old = {str(p.get("id")): str(p.get("key") or "")
               for p in stored.get("ai_providers") or [] if isinstance(p, dict)}
        normalized["ai_providers"] = [
            {**p, "key": p["key"] or old.get(p["id"], "")} for p in normalized["ai_providers"]]
    stored.update(normalized)
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stored, ensure_ascii=False, indent=1), encoding="utf-8")
    return load()