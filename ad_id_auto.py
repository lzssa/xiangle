"""
TopOn 开放接口：签名与广告位批量创建。
- 签名算法若与官方文档不一致，请参考 help.takuad.com 的「接口鉴权说明」调整。
"""
import hashlib
import json
import time
from typing import Any

import requests

# ========= 仅在本文件直接运行（python ad_id_auto.py）时使用，后端调用时改为传入参数 =========
PUBLISHER_KEY = "你的_X-Up-Key"
PUBLISHER_SECRET = "你的签名用的密钥"
# TopOn 实际鉴权域名：接口返回 600 时提示使用 openapi.toponad.com
BASE_URL = "https://openapi.toponad.com"


def build_signature(
    body_str: str,
    timestamp_ms: str,
    publisher_key: str,
    publisher_secret: str = "",
    *,
    method: str = "POST",
    content_type: str = "application/json",
    resource: str = "/v1/deal_placement",
) -> str:
    """
    按 TopOn 官方「接口鉴权说明」生成 X-Up-Signature。resource 示例: /v1/deal_placement 或 /v3/units。
    签名字符串：HTTPMethod + \\n + Content-MD5 + \\n + Content-Type + \\n + Headers + \\n + Resource。
    - Content-MD5：Body 的 MD5 值（大写）。
    - Headers：除 X-Up-Signature 外的公共参数，按 Key 字典序：X-Up-Key、X-Up-Timestamp。
    """
    body_bytes = body_str.encode("utf-8")
    content_md5 = hashlib.md5(body_bytes).hexdigest().upper()
    headers_part = "X-Up-Key:" + publisher_key + "\n" + "X-Up-Timestamp:" + timestamp_ms
    sign_string = (
        method + "\n"
        + content_md5 + "\n"
        + content_type + "\n"
        + headers_part + "\n"
        + resource
    )
    return hashlib.md5(sign_string.encode("utf-8")).hexdigest().upper()


def _request_deal_placement(
    base_url: str,
    publisher_key: str,
    publisher_secret: str,
    app_id: str,
    placements_payload: list[dict[str, Any]],
) -> tuple[bool, list[dict], str]:
    """
    调用 POST /v1/deal_placement 批量创建/修改广告位。
    placements_payload: 每一项需包含 placement_name, adformat，可选 remark。
    返回 (成功与否, 接口返回的广告位列表或空, 日志/错误信息)。
    """
    body = {
        "count": len(placements_payload),
        "app_id": app_id,
        "placements": placements_payload,
    }
    body_str = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    timestamp_ms = str(int(time.time() * 1000))
    signature = build_signature(body_str, timestamp_ms, publisher_key, publisher_secret)

    url = (base_url or BASE_URL).rstrip("/") + "/v1/deal_placement"
    headers = {
        "X-Up-Key": publisher_key,
        "X-Up-Signature": signature,
        "X-Up-Timestamp": timestamp_ms,
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(url, headers=headers, data=body_str.encode("utf-8"), timeout=30)
        log = f"TopOn deal_placement HTTP {resp.status_code}\n{resp.text}"
        if resp.status_code != 200:
            return False, [], log
        try:
            data = resp.json()
        except Exception:
            return False, [], log
        if isinstance(data, list):
            return True, data, log
        if isinstance(data, dict):
            if data.get("errors"):
                return False, [], log
            # 部分接口可能返回 {"data": [...]}
            if "data" in data and isinstance(data["data"], list):
                return True, data["data"], log
        return False, [], log
    except Exception as e:
        return False, [], f"请求异常: {e}"


def _openapi_post(
    base_url: str,
    publisher_key: str,
    publisher_secret: str,
    resource: str,
    body_dict: dict[str, Any],
) -> tuple[int, str]:
    """TopOn Open API POST（openapi.toponad.com），返回 (status_code, response_text)。"""
    body_str = json.dumps(body_dict, separators=(",", ":"), ensure_ascii=False)
    timestamp_ms = str(int(time.time() * 1000))
    signature = build_signature(
        body_str, timestamp_ms, publisher_key, publisher_secret,
        method="POST", content_type="application/json", resource=resource,
    )
    url = (base_url or BASE_URL).rstrip("/") + resource
    headers = {
        "X-Up-Key": publisher_key,
        "X-Up-Signature": signature,
        "X-Up-Timestamp": timestamp_ms,
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(url, headers=headers, data=body_str.encode("utf-8"), timeout=30)
        return resp.status_code, resp.text
    except Exception as e:
        return 0, str(e)


def list_apps_topon(
    base_url: str,
    publisher_key: str,
    publisher_secret: str,
) -> tuple[bool, list[dict[str, Any]], str]:
    """
    获取 TopOn 应用列表（POST /v1/apps）。
    返回 (成功与否, 应用列表每项含 app_id/package_name/app_name 等, 日志)。
    """
    body = {"limit": 100}
    code, text = _openapi_post(base_url, publisher_key, publisher_secret, "/v1/apps", body)
    log = f"TopOn v1/apps HTTP {code}\n{text[:500]}"
    if code != 200:
        return False, [], log
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return True, data, log
        if isinstance(data, dict):
            lst = data.get("list") or data.get("data") or data.get("items")
            if isinstance(lst, list):
                return True, lst, log
        return False, [], log
    except Exception:
        return False, [], log


def create_app_on_topon_v3(
    base_url: str,
    publisher_key: str,
    publisher_secret: str,
    *,
    platform: int,
    name: str,
    package_name: str,
    store_on_sale: int = 1,
    store_type: int | None = None,
    store_url: str | None = None,
    category: str = "Game",
    sub_category: str = "Casual",
    screen_orientation: int = 3,
    coppa: int = 1,
    ccpa: int = 1,
) -> tuple[bool, str, str, str]:
    """
    在 TopOn 创建应用（POST /v3/apps）。platform: 1=Android, 2=iOS。
    返回 (成功, uuid即app_id, app_key, 日志)。
    """
    item = {
        "platform": platform,
        "name": (name or "")[:100],
        "store_on_sale": store_on_sale,
        "package_name": (package_name or "").strip(),
        "category": category or "Game",
        "sub_category": sub_category or "Casual",
        "screen_orientation": screen_orientation,
        "coppa": coppa,
        "ccpa": ccpa,
    }
    if store_type is not None:
        item["store_type"] = store_type
    if store_url and (store_url := (store_url or "").strip()):
        item["store_url"] = store_url
    body = {"items": [item]}
    code, text = _openapi_post(base_url, publisher_key, publisher_secret, "/v3/apps", body)
    log = f"TopOn v3/apps HTTP {code}\n{text[:800]}"
    if code != 200:
        return False, "", "", log
    try:
        data = json.loads(text)
        errs = data.get("errs") if isinstance(data, dict) else None
        if errs and len(errs) > 0:
            return False, "", "", log
        items = data.get("items") if isinstance(data, dict) else None
        if items and len(items) > 0 and items[0].get("uuid"):
            return True, items[0]["uuid"], (items[0].get("app_key") or ""), log
        return False, "", "", log
    except Exception:
        return False, "", "", log


def create_placements_on_topon(
    base_url: str,
    publisher_key: str,
    publisher_secret: str,
    app_id: str,
    placements: list[dict[str, Any]],
) -> tuple[bool, list[dict], str]:
    """
    在 TopOn 上批量创建广告位。
    placements: 列表，每项需有 name（广告位名称）、adformat（广告样式）、
                可选 remark。adformat 枚举：banner, interstitial, rewarded_video, splash, native。
    返回 (成功, 接口返回的广告位列表, 日志字符串)。
    """
    payload = []
    for p in placements:
        item = {
            "placement_name": (p.get("name") or "").strip(),
            "adformat": p.get("adformat") or "rewarded_video",
        }
        if p.get("remark") is not None and str(p.get("remark")).strip():
            item["remark"] = str(p.get("remark")).strip()
        payload.append(item)
    if not payload:
        return False, [], "placements 为空"
    return _request_deal_placement(
        base_url, publisher_key, publisher_secret, app_id, payload
    )


# TopOn 广告源 API v3 使用 api.toponad.net，与 deal_placement 的 openapi 可能不同
TOPON_V3_API_BASE = "https://api.toponad.net"


def create_adsource_topon_v3(
    base_url: str,
    publisher_key: str,
    publisher_secret: str,
    placement_id: str,
    name: str,
    network_id: int,
    adsource_token: dict[str, Any],
    sort_price: int = 1,
) -> tuple[bool, str]:
    """
    调用 POST /v3/units 为指定 TopOn 广告位添加一个广告源（如小米 unit_id）。
    base_url: 建议 https://api.toponad.net（v3 接口域名）
    adsource_token: 第三方参数，米盟为 {"app_id": "xx", "app_name": "xx", "unit_id": "32位广告位ID"}。
    sort_price: 保留参数（排序价格在创建后通过绑定默认分组时设置）。
    返回 (成功与否, 日志/错误信息, 创建成功的广告源 id 或 None)。
    """
    # TopOn v3/units Create 文档仅列 placement_id, items[].name/network_id/type/mix_format/adsource_token，不包含 sort_price（排序价格在创建后通过流量分组等接口设置）
    body = {
        "placement_id": placement_id,
        "items": [
            {
                "name": name,
                "network_id": network_id,
                "type": 2,
                "mix_format": -1,
                "adsource_token": adsource_token,
            }
        ],
    }
    body_str = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    timestamp_ms = str(int(time.time() * 1000))
    signature = build_signature(
        body_str, timestamp_ms, publisher_key, publisher_secret, resource="/v3/units"
    )
    url = (base_url or TOPON_V3_API_BASE).rstrip("/") + "/v3/units"
    headers = {
        "X-Up-Key": publisher_key,
        "X-Up-Signature": signature,
        "X-Up-Timestamp": timestamp_ms,
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(url, headers=headers, data=body_str.encode("utf-8"), timeout=30)
        log = f"TopOn v3/units HTTP {resp.status_code}\n{resp.text}"
        if resp.status_code != 200:
            return False, log, None
        data = resp.json()
        if isinstance(data, dict) and data.get("errs"):
            errs = data.get("errs") or []
            # Code 4914: the unit unique is repeated — 该 unit 已在 TopOn 存在，查列表取 id 后仍可绑定默认分组
            if len(errs) == 1:
                code = errs[0].get("Code") if isinstance(errs[0], dict) else None
                if code == 4914:
                    existing_id = None
                    try:
                        items = list_units_v3(
                            base_url or TOPON_V3_API_BASE,
                            placement_id,
                            network_id,
                            publisher_key,
                            publisher_secret,
                        )
                        for it in items:
                            if isinstance(it, dict) and (it.get("name") or "").strip() == (name or "").strip():
                                raw_id = it.get("id")
                                if raw_id is not None:
                                    existing_id = int(raw_id)
                                    break
                    except Exception:
                        pass
                    msg = "\n(该广告源已存在于 TopOn，视为回填成功)"
                    if existing_id is not None:
                        msg += "，已解析广告源 id 并将绑定默认分组。"
                    return True, log + msg, existing_id
            return False, log, None
        items = data.get("items") if isinstance(data, dict) else None
        adsource_id = int(items[0]["id"]) if items and len(items) > 0 and items[0].get("id") is not None else None
        return True, log, adsource_id
    except Exception as e:
        return False, f"请求异常: {e}", None


def _topon_request(
    base_url: str,
    method: str,
    resource: str,
    publisher_key: str,
    publisher_secret: str,
    body_str: str = "",
) -> tuple[int, str]:
    """发 TopOn 鉴权请求，返回 (status_code, response_text)。"""
    url = (base_url or TOPON_V3_API_BASE).rstrip("/") + resource
    timestamp_ms = str(int(time.time() * 1000))
    body_bytes = body_str.encode("utf-8")
    content_md5 = hashlib.md5(body_bytes).hexdigest().upper()
    headers_part = "X-Up-Key:" + publisher_key + "\n" + "X-Up-Timestamp:" + timestamp_ms
    sign_string = (
        method + "\n"
        + content_md5 + "\n"
        + "application/json" + "\n"
        + headers_part + "\n"
        + resource
    )
    signature = hashlib.md5(sign_string.encode("utf-8")).hexdigest().upper()
    headers = {
        "X-Up-Key": publisher_key,
        "X-Up-Signature": signature,
        "X-Up-Timestamp": timestamp_ms,
        "Content-Type": "application/json",
    }
    if method == "GET":
        resp = requests.get(url, headers=headers, timeout=30)
    else:
        resp = requests.request(method, url, headers=headers, data=body_bytes if body_str else None, timeout=30)
    return resp.status_code, resp.text


def list_units_v3(
    base_url: str,
    placement_id: str,
    network_id: int,
    publisher_key: str,
    publisher_secret: str,
) -> list[dict[str, Any]]:
    """
    获取指定 placement + network 下的广告源列表（GET /v3/units/list）。
    用于 4914 时根据 name 反查已存在广告源的 id，以便绑定默认分组。
    """
    import urllib.parse
    pid = (placement_id or "").strip()
    if not pid:
        return []
    resource = "/v3/units/list?" + urllib.parse.urlencode({
        "placement_ids": pid,
        "network_ids": network_id,
        "limit": 200,
    })
    code, text = _topon_request(base_url, "GET", resource, publisher_key, publisher_secret, "")
    if code != 200:
        return []
    try:
        data = json.loads(text)
        items = data.get("items") if isinstance(data, dict) else None
        return list(items) if isinstance(items, list) else []
    except Exception:
        return []


def get_mediation_group_first(
    base_url: str,
    placement_id: str,
    publisher_key: str,
    publisher_secret: str,
) -> int | None:
    """
    获取该 placement 下第一个流量分组(mediation_group) 的 ID，用于后续绑定广告源到默认 segment。
    返回 mediation_group_id 或 None。
    """
    resource = "/v3/mediation_group/" + (placement_id or "").strip()
    if not resource.endswith("/") and not placement_id:
        return None
    code, text = _topon_request(base_url, "GET", resource, publisher_key, publisher_secret, "")
    if code != 200:
        return None
    try:
        data = json.loads(text)
        arr = data.get("data") if isinstance(data, dict) else None
        if arr and len(arr) > 0 and isinstance(arr[0], dict) and arr[0].get("mediation_group_id") is not None:
            return int(arr[0]["mediation_group_id"])
    except Exception:
        pass
    return None


def bind_adsource_to_default_segment(
    base_url: str,
    placement_id: str,
    adsource_id: int,
    mediation_group_id: int,
    ecpm: int | float,
    publisher_key: str,
    publisher_secret: str,
    currency: str = "CNY",
) -> tuple[bool, str]:
    """
    将广告源绑定到默认分组(segment_id=0)并设置排序价格(ecpm)、启用。
    使用 Waterfall API 5 PUT /v3/waterfall/units。
    返回 (成功与否, 日志)。
    """
    resource = "/v3/waterfall/units"
    body = {
        "placement_id": placement_id.strip(),
        "currency": currency,
        "items": [
            {
                "id": adsource_id,
                "items": [
                    {
                        "mediation_group_id": mediation_group_id,
                        "segment_id": 0,
                        "abtest_group_item_id": 0,
                        "ecpm": float(ecpm) if ecpm is not None else 1,
                        "ecpm_rank": 1,
                        "remark": "",
                        "setup_sw": 1,
                        "auto_ecpm_switch": 1,
                        "auto_ecpm": 0,
                        "cap_hour": -1,
                        "cap_day": -1,
                        "pacing": -1,
                        "show_delay": 0,
                        "show_delay_rate": 100,
                        "bid_floor": 0,
                    }
                ],
            }
        ],
    }
    body_str = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    code, text = _topon_request(base_url, "PUT", resource, publisher_key, publisher_secret, body_str)
    log = f"TopOn v3/waterfall/units PUT HTTP {code}\n{text}"
    if code != 200:
        return False, log
    try:
        data = json.loads(text)
        if isinstance(data, dict) and data.get("items"):
            return False, log
    except Exception:
        pass
    return True, log


def create_placement(
    app_id: str,
    placement_name: str,
    adformat: str = "rewarded_video",
    remark: str = "",
    base_url: str = "",
    publisher_key: str = "",
    publisher_secret: str = "",
):
    """
    创建单个广告位（兼容原用法）。
    若未传 base_url / publisher_key / publisher_secret，则使用文件顶部全局变量。
    """
    key = publisher_key or PUBLISHER_KEY
    secret = publisher_secret or PUBLISHER_SECRET
    url = base_url or BASE_URL
    ok, result, log = create_placements_on_topon(
        url, key, secret, app_id, [{"name": placement_name, "adformat": adformat, "remark": remark}]
    )
    print("HTTP 状态与返回:", log)
    return ok, result, log


if __name__ == "__main__":
    # 本地测试时填写真实值
    test_app_id = "你的_app_id"
    test_placement_name = "test_rewarded_video"
    create_placement(test_app_id, test_placement_name, adformat="rewarded_video")
