"""
vivo 广告联盟 Open API 接入（v1.4）。
- 鉴权：Header token = base64(timestamp, sign)，sign = sha256(accountName + secretKey + timestamp)
- 媒体创建/查询、广告位创建，用于在 vivo 联盟后台自动建媒体与广告位。
文档：vivo广告联盟OpenAPIv1.4.pdf
"""
import hashlib
import base64
import time
from typing import Any

import requests

VIVO_API_BASE = "https://adnet.vivo.com.cn"

# 本系统 adformat -> vivo positionType（附录 广告位类型）
VIVO_POSITION_TYPE = {
    "splash": 2,      # 开屏
    "banner": 3,      # banner
    "interstitial": 4,  # 插屏
    "native": 5,      # 原生
    "rewarded_video": 9,  # 激励视频
}

# 广告位场景：按 vivo 联盟要求默认使用「通用」
VIVO_SECOND_SCENE_DEFAULT = 1  # 1=通用

# 本系统 adformat -> vivo 渲染方式 renderType（附录）。原生必填；开屏可选。
# 原生: 1=模板渲染 2=自渲染 3=悬浮icon 4=互推盒子 5=退出弹窗
# 开屏: 21=点睛插屏 22=系统开屏
VIVO_RENDER_TYPE = {
    "splash": 22,         # 开屏-系统开屏
    "banner": None,       # banner 不传 renderType
    "interstitial": None,
    "native": 1,          # 原生-模板渲染
    "rewarded_video": None,
}

# 插屏素材类型（与 vivo 联盟后台一致）：半屏 780*800;1280*720;1080*1920 / 全屏视频
# 附录广告物料样式：interval_half_screen=插屏半屏，interval_full_screen=插屏全屏
VIVO_INTERSTITIAL_AD_NORMS_DEFAULT = ["interval_half_screen"]  # 默认半屏


def build_token(account_name: str, secret_key: str) -> str:
    """
    生成 vivo Open API 鉴权 token。
    token = base64(timestamp + "," + sign)，sign = sha256(accountName + secretKey + str(timestamp)).hexdigest()
    """
    timestamp = int(round(time.time() * 1000))
    sign = hashlib.sha256(
        (account_name + secret_key + str(timestamp)).encode("utf-8")
    ).hexdigest()
    plain = f"{timestamp},{sign}"
    return base64.b64encode(plain.encode("utf-8")).decode("ascii")


def _request(
    method: str,
    path: str,
    token: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any], str]:
    """
    发 vivo API 请求，path 如 /api/open/media/list。
    返回 (http_code, 完整响应 body, message)。业务成功需 body.code == 0。
    """
    url = (VIVO_API_BASE.rstrip("/") + path).split("?")[0]
    if params and method.upper() == "GET":
        from urllib.parse import urlencode
        url = url + "?" + urlencode(params)
    headers = {
        "token": token,
        "Content-Type": "application/json",
    }
    try:
        if method.upper() == "GET":
            resp = requests.get(url, headers=headers, timeout=30)
        else:
            resp = requests.post(
                url, headers=headers, json=json_body or {}, timeout=30
            )
        try:
            data = resp.json()
        except Exception:
            data = {}
        msg = (data.get("message") or "") if isinstance(data, dict) else ""
        return resp.status_code, (data if isinstance(data, dict) else {}), msg
    except Exception as e:
        return 0, {}, str(e)


def list_media(
    account_name: str,
    secret_key: str,
    *,
    package_name: str | None = None,
    media_id: str | None = None,
    page_index: int = 1,
    page_size: int = 20,
) -> tuple[bool, list[dict[str, Any]], str]:
    """
    媒体列表 GET /api/open/media/list。
    返回 (成功, list 每项含 mediaId/mediaName/packageName 等, message)。
    """
    token = build_token(account_name, secret_key)
    params = {
        "accountName": account_name,
        "pageIndex": page_index,
        "pageSize": page_size,
    }
    if package_name:
        params["packageName"] = package_name
    if media_id:
        params["mediaId"] = media_id
    code, body, msg = _request("GET", "/api/open/media/list", token, params=params)
    if code != 200:
        return False, [], msg or f"HTTP {code}"
    if body.get("code") != 0:
        return False, [], msg or f"code={body.get('code')}"
    payload = body.get("data") or {}
    lst = payload.get("list") if isinstance(payload, dict) else payload
    if isinstance(lst, list):
        return True, lst, msg
    return False, [], msg or "响应格式异常"


def create_media(
    account_name: str,
    secret_key: str,
    package_name: str,
    *,
    media_name: str | None = None,
    keywords: list[str] | None = None,
    app_detail_url: str | None = None,
    industry_id: int = 201,
    second_industry_id: int = 333,
    system_platform: int = 1,
) -> tuple[bool, str, str]:
    """
    创建媒体 POST /api/open/media/add。
    默认行业：201 休闲益智 / 333 益智。system_platform 1=vivo。
    返回 (成功, media_id, message)。
    """
    token = build_token(account_name, secret_key)
    body = {
        "accountName": account_name,
        "packageName": (package_name or "").strip()[:60],
        "keywords": (keywords or ["游戏"])[:10],
    }
    if media_name:
        body["mediaName"] = media_name.strip()
    if app_detail_url:
        body["appDetailUrl"] = app_detail_url.strip()
    body["industryId"] = industry_id
    body["secondIndustryId"] = second_industry_id
    body["systemPlatform"] = system_platform
    code, resp_body, msg = _request("POST", "/api/open/media/add", token, json_body=body)
    if code != 200:
        return False, "", msg or f"HTTP {code}"
    if resp_body.get("code") != 0:
        return False, "", msg or f"code={resp_body.get('code')}"
    payload = resp_body.get("data") or {}
    mid = payload.get("mediaId") if isinstance(payload, dict) else None
    if mid:
        return True, str(mid), msg
    return False, "", msg or "响应无 mediaId"


def create_position(
    account_name: str,
    secret_key: str,
    media_id: str,
    position_name: str,
    position_type: int,
    second_scene: int,
    *,
    access_type: int = 1,
    bid_mode: int = 0,
    orientation: int | None = None,
    render_type: int | None = None,
    render_styles: list[int] | None = None,
    ad_norms: list[str] | None = None,
) -> tuple[bool, str, str]:
    """
    创建广告位 POST /api/open/position/add。
    按 vivo 联盟要求：access_type 1=API；bid_mode 0=托管；展示方向 orientation 1=竖屏/2=横屏（默认竖屏）；
    广告场景点 second_scene 默认通用(1)；原生必传 render_type，可选 render_styles；banner 可传 render_styles（31/32/33）；插屏可传 ad_norms。
    返回 (成功, position_id, message)。
    """
    token = build_token(account_name, secret_key)
    body = {
        "accountName": account_name,
        "mediaId": (media_id or "").strip(),
        "positionName": (position_name or "").strip(),
        "positionType": position_type,
        "secondScene": second_scene,
        "accessType": access_type,
        "bidMode": bid_mode,
    }
    if orientation is not None:
        body["orientation"] = orientation
    if render_type is not None:
        body["renderType"] = render_type
    if render_styles:
        body["renderStyles"] = list(render_styles)
    if ad_norms:
        body["adNorms"] = list(ad_norms)
    code, resp_body, msg = _request("POST", "/api/open/position/add", token, json_body=body)
    if code != 200:
        return False, "", msg or f"HTTP {code}"
    if resp_body.get("code") != 0:
        return False, "", msg or f"code={resp_body.get('code')}"
    payload = resp_body.get("data") or {}
    pid = payload.get("positionId") if isinstance(payload, dict) else None
    if pid:
        return True, str(pid), msg
    return False, "", msg or "响应无 positionId"


def create_placements_vivo(
    account_name: str,
    secret_key: str,
    app_name: str,
    package_name: str,
    media_id: str | None,
    placements: list[dict[str, Any]],
    *,
    industry_id: int = 201,
    second_industry_id: int = 333,
) -> tuple[bool, list[str], str, str]:
    """
    在 vivo 联盟创建媒体（若未传 media_id 则先按 package_name 查或建）并批量创建广告位。
    placements 每项需含 name、adformat，可选 orientation（开屏时 1/2）。
    与 vivo 联盟后台一致：插屏默认 展示方向=竖屏、插屏素材类型=半屏（interval_half_screen）。
    返回 (成功, position_id 列表, 日志, 使用的 media_id 供回写应用)。
    """
    log_parts = []
    if not (account_name or "").strip() or not (secret_key or "").strip():
        return False, [], "account_name 或 secret_key 为空", ""

    media_id = (media_id or "").strip()
    package_name = (package_name or "").strip()
    app_name = (app_name or "").strip() or "应用"

    if not media_id and package_name:
        ok, media_list, msg = list_media(account_name, secret_key, package_name=package_name)
        if ok and media_list:
            for m in media_list:
                if (m.get("packageName") or "").strip() == package_name:
                    media_id = (m.get("mediaId") or "").strip()
                    log_parts.append(f"按包名找到已有媒体: {media_id}")
                    break
        if not media_id:
            ok_create, media_id, msg_create = create_media(
                account_name,
                secret_key,
                package_name,
                media_name=app_name,
                keywords=["游戏"],
                industry_id=industry_id,
                second_industry_id=second_industry_id,
            )
            if not ok_create:
                return False, [], "\n".join(log_parts) + "\n创建媒体失败: " + msg_create, ""
            log_parts.append(f"已创建媒体: {media_id}")

    if not media_id:
        return False, [], "\n".join(log_parts) + "\n无 media_id 且未提供 package_name，无法创建广告位", ""

    position_ids = []
    for item in placements:
        name = (item.get("name") or "").strip() or "广告位"
        adformat = (item.get("adformat") or "rewarded_video").strip().lower()
        position_type = VIVO_POSITION_TYPE.get(adformat, 9)
        # 广告场景点：按 vivo 联盟要求默认为「通用」
        second_scene = VIVO_SECOND_SCENE_DEFAULT
        # 展示方向：默认竖屏(1)，开屏必传
        orientation = item.get("orientation")
        if orientation is not None and isinstance(orientation, (int, float)):
            orientation = int(orientation)
        else:
            orientation = 1  # 竖屏
        # 渲染方式：原生可由调用方指定(1=模板 2=自渲染 3=悬浮icon)，开屏传 22=系统开屏
        render_type = VIVO_RENDER_TYPE.get(adformat)
        if adformat == "native":
            rt = item.get("vivo_native_render_type")
            if rt is not None and rt in (1, 2, 3):
                render_type = int(rt)
        # 渲染样式 renderStyles：原生、banner 由调用方传入（与 vivo 联盟后台一致可多选）
        render_styles = None
        def _parse_styles(s: str) -> list[int]:
            if not (s or "").strip():
                return []
            out = []
            for x in (s or "").replace("，", ",").split(","):
                x = x.strip()
                if x.isdigit():
                    out.append(int(x))
            return out
        if adformat == "native":
            render_styles = _parse_styles(item.get("vivo_native_render_styles") or "")
        elif adformat == "banner":
            render_styles = _parse_styles(item.get("vivo_banner_styles") or "")
        if render_styles == []:
            render_styles = None
        # 插屏：展示方向与插屏素材类型由调用方传入（与 vivo 联盟后台一致可自选）
        ad_norms = None
        if adformat == "interstitial":
            material = (item.get("vivo_interstitial_material") or "half").strip().lower()
            ad_norms = ["interval_full_screen"] if material == "full" else ["interval_half_screen"]
        ok, pid, msg = create_position(
            account_name,
            secret_key,
            media_id,
            name,
            position_type,
            second_scene,
            orientation=orientation,
            render_type=render_type,
            render_styles=render_styles,
            ad_norms=ad_norms,
        )
        if ok and pid:
            position_ids.append(pid)
            log_parts.append(f"创建广告位: {name} -> {pid}")
        else:
            log_parts.append(f"创建广告位失败: {name} -> {msg}")

    return len(position_ids) == len(placements), position_ids, "\n".join(log_parts), media_id
