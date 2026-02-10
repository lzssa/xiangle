"""
FastAPI 后端：广告位自动化工具 API
- 应用与广告位 CRUD、任务创建与查询、系统配置
- 创建任务时可调用 TopOn 批量创建广告位
- 同时托管前端静态文件，访问 http://localhost:8000 即可使用
- 应用/广告位/任务/配置会持久化到 workflow_agent_data.json，重启不丢失
运行方式：在项目根目录执行  python start.py  或  uvicorn backend:app --reload --port 8000
"""
import json
import os
import threading
import time
import uuid
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from ad_id_auto import (
        create_placements_on_topon,
        create_adsource_topon_v3,
        get_mediation_group_first,
        bind_adsource_to_default_segment,
        list_apps_topon,
        create_app_on_topon_v3,
        TOPON_V3_API_BASE,
    )
except ImportError:
    create_placements_on_topon = None
    create_adsource_topon_v3 = None
    get_mediation_group_first = None
    bind_adsource_to_default_segment = None
    list_apps_topon = None
    create_app_on_topon_v3 = None
    TOPON_V3_API_BASE = "https://api.toponad.net"

try:
    from ad_network_xiaomi import create_placements_xiaomi, test_login_xiaomi, get_xiaomi_password_from_env, ADFORMAT_TO_XIAOMI
except ImportError:
    create_placements_xiaomi = None
    test_login_xiaomi = None
    get_xiaomi_password_from_env = lambda: ""
    ADFORMAT_TO_XIAOMI = {}

try:
    from ad_network_vivo import create_placements_vivo
except ImportError:
    create_placements_vivo = None

# 广告版位中文名（与 ad_network_xiaomi 一致，供命名用）
_ADFORMAT_LABEL = {
    "rewarded_video": "激励视频", "interstitial": "插屏", "banner": "横幅",
    "splash": "开屏", "native": "原生",
}
_ADFORMAT_LABEL.update(ADFORMAT_TO_XIAOMI or {})


def _strip_channel_suffix(app_name: str) -> str:
    """去掉应用名中的渠道后缀，命名与选应用时用基础游戏名。"""
    if not app_name or not isinstance(app_name, str):
        return (app_name or "").strip()
    import re
    s = app_name.strip()
    for pattern in (r"[—\-]\s*小米\s*$", r"[—\-]\s*mi\s*$", r"_小米$", r"_mi$", r"[—\-][^\s—\-]+$"):
        s = re.sub(pattern, "", s, flags=re.IGNORECASE).strip()
    return s or app_name.strip()


def _adnetwork_placement_name(app_name: str, adformat: str, index: int) -> str:
    """广告联盟广告位命名：游戏名_广告类型_001递增（如 指尖钢琴_插屏_001）"""
    label = _ADFORMAT_LABEL.get((adformat or "").strip(), adformat or "激励视频")
    base_name = _strip_channel_suffix(app_name or "")
    safe_name = base_name or (app_name or "应用").strip() or "应用"
    return f"{safe_name}_{label}_{index:03d}"

# ---------------------------------------------------------------------------
# Pydantic 模型（与前端数据结构一致）
# ---------------------------------------------------------------------------


class AppCreate(BaseModel):
    name: str
    topon_app_id: str = ""
    channel: str = "xiaomi"
    publisher_entity: str = ""  # 上架主体，用于与系统配置中账号的「备注」匹配
    xiaomi_topon_network_id: int = 0
    xiaomi_app_id: str = ""
    xiaomi_app_name: str = ""
    # TopOn 自动创建应用所需（留空则不同步到 TopOn）
    package_name: str = ""  # 包名/Bundle ID，必填时才在 TopOn 创建
    platform: int = 1  # 1=Android, 2=iOS
    store_on_sale: int = 1  # 1=否, 2=是
    store_url: str = ""
    category: str = "Game"
    sub_category: str = "Casual"
    screen_orientation: int = 3  # 1=竖屏, 2=横屏, 3=所有
    coppa: int = 1
    ccpa: int = 1
    vivo_media_id: str = ""  # vivo 联盟媒体 ID，建位后回写便于下次复用


class AppUpdate(BaseModel):
    name: Optional[str] = None
    topon_app_id: Optional[str] = None
    channel: Optional[str] = None
    publisher_entity: Optional[str] = None
    xiaomi_topon_network_id: Optional[int] = None
    xiaomi_app_id: Optional[str] = None
    xiaomi_app_name: Optional[str] = None
    package_name: Optional[str] = None
    platform: Optional[int] = None
    store_on_sale: Optional[int] = None
    store_url: Optional[str] = None
    category: Optional[str] = None
    sub_category: Optional[str] = None
    screen_orientation: Optional[int] = None
    coppa: Optional[int] = None
    ccpa: Optional[int] = None
    vivo_media_id: Optional[str] = None


class AppOut(BaseModel):
    id: str
    name: str
    topon_app_id: str = ""
    channel: str = "xiaomi"
    publisher_entity: str = ""
    xiaomi_topon_network_id: int = 0
    xiaomi_app_id: str = ""
    xiaomi_app_name: str = ""
    package_name: str = ""
    platform: int = 1
    store_on_sale: int = 1
    store_url: str = ""
    category: str = "Game"
    sub_category: str = "Casual"
    screen_orientation: int = 3
    coppa: int = 1
    ccpa: int = 1
    vivo_media_id: str = ""


class AdNetworkUnitItem(BaseModel):
    """已创建的联盟广告位：unit_id、是否已回填至 TopOn、对应的 TopOn placement_id"""
    unit_id: str = ""
    backfilled: bool = False
    topon_placement_id: str = ""


class PlacementCreate(BaseModel):
    name: str
    adformat: str = "rewarded_video"
    rule_remark: str = ""
    ad_network_count: int = Field(1, ge=1)
    enabled: bool = True
    xiaomi_specific_type: str = ""  # 小米联盟创建版位时的「具体类型」文案，如 半屏插屏、激励视频-竖版
    xiaomi_screen_orientation: str = ""  # 小米联盟「屏幕方向」：竖版 / 横版
    vivo_display_orientation: int = 1  # vivo 展示方向：1=竖屏 2=横屏（插屏/开屏等）
    vivo_interstitial_material: str = "half"  # vivo 插屏素材类型：half=半屏 full=全屏
    vivo_native_render_type: int = 1  # vivo 原生渲染方式：1=模板渲染 2=自渲染 3=悬浮icon
    vivo_native_render_styles: str = ""  # vivo 原生广告样式，逗号分隔 renderStyles 如 "1,2,3,4,5,6,7"
    vivo_banner_styles: str = ""  # vivo banner 样式，逗号分隔 如 "31,32,33"（窄/宽/中）


class PlacementUpdate(BaseModel):
    name: Optional[str] = None
    adformat: Optional[str] = None
    rule_remark: Optional[str] = None
    ad_network_count: Optional[int] = Field(None, ge=1)
    enabled: Optional[bool] = None
    ad_network_units: Optional[list] = None  # list of { unit_id, backfilled, topon_placement_id }
    xiaomi_specific_type: Optional[str] = None
    xiaomi_screen_orientation: Optional[str] = None
    vivo_display_orientation: Optional[int] = None
    vivo_interstitial_material: Optional[str] = None
    vivo_native_render_type: Optional[int] = None
    vivo_native_render_styles: Optional[str] = None
    vivo_banner_styles: Optional[str] = None


class PlacementOut(BaseModel):
    id: str
    app_id: str
    name: str
    adformat: str
    rule_remark: str = ""
    ad_network_count: int = 1
    enabled: bool = True
    ad_network_units: list = []  # list of { unit_id, backfilled, topon_placement_id }
    last_topon_placement_id: str = ""
    xiaomi_specific_type: str = ""
    xiaomi_screen_orientation: str = ""
    vivo_display_orientation: int = 1
    vivo_interstitial_material: str = "half"
    vivo_native_render_type: int = 1
    vivo_native_render_styles: str = ""
    vivo_banner_styles: str = ""


class TaskCreate(BaseModel):
    app_id: str
    mode: str = "full"
    placement_ids: list[str] = []
    headless: Optional[bool] = None  # False 时显示浏览器窗口，可实时观看操作步骤


class TestXiaomiLoginBody(BaseModel):
    headless: bool = True  # False 时弹出浏览器窗口，可实时观看操作步骤


class TestAdsourceCallbackBody(BaseModel):
    """测试回填：用指定 placement_id + 小米 unit_id + 应用(取米盟参数) 调 TopOn v3/units"""
    app_id: str
    placement_id: str
    unit_id: str  # 小米后台创建的广告位 ID（32 位）


class TaskOut(BaseModel):
    id: str
    app_id: str
    app_name: str
    mode: str
    placement_ids: list[str]
    status: str
    created_at: int
    log: str = ""


def _default_adnetwork_channels() -> dict:
    return {
        "xiaomi": {"login_url": "", "accounts": []},
        "oppo": {"login_url": "", "accounts": []},
        "vivo": {"login_url": "", "accounts": []},
    }


class SettingsOut(BaseModel):
    topon_key: str = ""
    topon_secret: str = ""
    topon_base_url: str = "https://openapi.toponad.com"
    topon_v3_base_url: str = ""  # 回填广告源 v3/units 的域名，留空则用 https://api.toponad.net
    adnetwork_url: str = ""
    adnetwork_username: str = ""
    adnetwork_channels: Optional[dict] = None  # 按渠道：{ xiaomi: { login_url, accounts: [{ id, name, username }] }, ... }


class SettingsUpdate(BaseModel):
    topon_key: Optional[str] = None
    topon_secret: Optional[str] = None
    topon_base_url: Optional[str] = None
    topon_v3_base_url: Optional[str] = None
    adnetwork_url: Optional[str] = None
    adnetwork_username: Optional[str] = None
    adnetwork_channels: Optional[dict] = None


# ---------------------------------------------------------------------------
# 内存存储（与前端 appState 对应）
# ---------------------------------------------------------------------------

def _new_id() -> str:
    return "id-" + str(uuid.uuid4())[:8] + str(int(time.time() * 1000))[-6:]


_DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "workflow_agent_data.json")

_DEFAULT_STORAGE: dict[str, Any] = {
    "apps": [],
    "placements": [],
    "tasks": [],
    "settings": {
        "topon_key": "",
        "topon_secret": "",
        "topon_base_url": "https://openapi.toponad.com",
        "topon_v3_base_url": "",
        "adnetwork_url": "",
        "adnetwork_username": "",
        "adnetwork_channels": _default_adnetwork_channels(),
    },
}


def _load_storage() -> dict[str, Any]:
    """从本地 JSON 文件加载，没有或异常则返回默认空数据"""
    if not os.path.isfile(_DATA_FILE):
        return json.loads(json.dumps(_DEFAULT_STORAGE))
    try:
        with open(_DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        raw_settings = data.get("settings") or {}
        settings = {**_DEFAULT_STORAGE["settings"], **raw_settings}
        if not settings.get("adnetwork_channels"):
            settings["adnetwork_channels"] = _default_adnetwork_channels()
            if raw_settings.get("adnetwork_url") or raw_settings.get("adnetwork_username"):
                ch = settings["adnetwork_channels"]
                ch["xiaomi"] = {
                    "login_url": (raw_settings.get("adnetwork_url") or "").strip(),
                    "accounts": (
                        [{"id": _new_id(), "name": "默认", "username": (raw_settings.get("adnetwork_username") or "").strip() }]
                        if raw_settings.get("adnetwork_username")
                        else []
                    ),
                }
        return {"apps": data.get("apps", []), "placements": data.get("placements", []), "tasks": data.get("tasks", []), "settings": settings}
    except Exception:
        return json.loads(json.dumps(_DEFAULT_STORAGE))


def _save_storage() -> None:
    """把当前 storage 写入本地 JSON 文件"""
    try:
        with open(_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(storage, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[backend] 持久化失败: {e}")


storage: dict[str, Any] = _load_storage()


# ---------------------------------------------------------------------------
# FastAPI 应用
# ---------------------------------------------------------------------------

app = FastAPI(title="广告位自动化 API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- 应用 ----------

@app.get("/api/apps", response_model=list[AppOut])
def list_apps():
    """获取应用列表"""
    return storage["apps"]


def _ensure_topon_app_id(item: dict, settings: dict) -> None:
    """若 item 无 topon_app_id 但有 package_name，则先查 TopOn 列表再决定创建并回填 topon_app_id。"""
    if (item.get("topon_app_id") or "").strip():
        return
    pkg = (item.get("package_name") or "").strip()
    if not pkg or not list_apps_topon or not create_app_on_topon_v3:
        return
    topon_key = (settings.get("topon_key") or "").strip()
    topon_secret = (settings.get("topon_secret") or "").strip()
    base_url = (settings.get("topon_base_url") or "https://openapi.toponad.com").strip()
    if not topon_key:
        return
    ok, app_list, _ = list_apps_topon(base_url, topon_key, topon_secret)
    if ok and app_list:
        for app in app_list:
            if (app.get("package_name") or "").strip() == pkg:
                item["topon_app_id"] = str(app.get("app_id") or app.get("id") or "")
                return
    ok, uuid_val, _, _ = create_app_on_topon_v3(
        base_url, topon_key, topon_secret,
        platform=item.get("platform", 1),
        name=(item.get("name") or "").strip() or pkg,
        package_name=pkg,
        store_on_sale=item.get("store_on_sale", 1),
        store_type=item.get("store_type"),
        store_url=(item.get("store_url") or "").strip() or None,
        category=(item.get("category") or "Game").strip() or "Game",
        sub_category=(item.get("sub_category") or "Casual").strip() or "Casual",
        screen_orientation=item.get("screen_orientation", 3),
        coppa=item.get("coppa", 1),
        ccpa=item.get("ccpa", 1),
    )
    if ok and uuid_val:
        item["topon_app_id"] = uuid_val


@app.post("/api/apps", response_model=AppOut)
def create_app(body: AppCreate):
    """新增应用；若未填 topon_app_id 但填了 package_name，则自动在 TopOn 创建并回填 app_id。"""
    app_id = _new_id()
    item = {
        "id": app_id,
        "name": body.name,
        "topon_app_id": body.topon_app_id or "",
        "channel": body.channel or "xiaomi",
        "publisher_entity": getattr(body, "publisher_entity", "") or "",
        "xiaomi_topon_network_id": getattr(body, "xiaomi_topon_network_id", 0) or 0,
        "xiaomi_app_id": getattr(body, "xiaomi_app_id", "") or "",
        "xiaomi_app_name": getattr(body, "xiaomi_app_name", "") or "",
        "package_name": getattr(body, "package_name", "") or "",
        "platform": getattr(body, "platform", 1),
        "store_on_sale": getattr(body, "store_on_sale", 1),
        "store_url": getattr(body, "store_url", "") or "",
        "category": getattr(body, "category", "Game") or "Game",
        "sub_category": getattr(body, "sub_category", "Casual") or "Casual",
        "screen_orientation": getattr(body, "screen_orientation", 3),
        "coppa": getattr(body, "coppa", 1),
        "ccpa": getattr(body, "ccpa", 1),
        "vivo_media_id": getattr(body, "vivo_media_id", "") or "",
    }
    settings = storage.get("settings", {})
    _ensure_topon_app_id(item, settings)
    storage["apps"].append(item)
    _save_storage()
    return item


@app.get("/api/apps/{app_id}", response_model=AppOut)
def get_app(app_id: str):
    """获取单个应用"""
    for a in storage["apps"]:
        if a["id"] == app_id:
            return a
    raise HTTPException(status_code=404, detail="应用不存在")


@app.put("/api/apps/{app_id}", response_model=AppOut)
def update_app(app_id: str, body: AppUpdate):
    """更新应用；若 topon_app_id 仍为空且提供了 package_name，则自动在 TopOn 创建并回填。"""
    for a in storage["apps"]:
        if a["id"] == app_id:
            if body.name is not None:
                a["name"] = body.name
            if body.topon_app_id is not None:
                a["topon_app_id"] = body.topon_app_id
            if body.channel is not None:
                a["channel"] = body.channel
            if body.publisher_entity is not None:
                a["publisher_entity"] = body.publisher_entity
            if body.xiaomi_topon_network_id is not None:
                a["xiaomi_topon_network_id"] = body.xiaomi_topon_network_id
            if body.xiaomi_app_id is not None:
                a["xiaomi_app_id"] = body.xiaomi_app_id
            if body.xiaomi_app_name is not None:
                a["xiaomi_app_name"] = body.xiaomi_app_name
            if body.package_name is not None:
                a["package_name"] = body.package_name
            if body.platform is not None:
                a["platform"] = body.platform
            if body.store_on_sale is not None:
                a["store_on_sale"] = body.store_on_sale
            if body.store_url is not None:
                a["store_url"] = body.store_url
            if body.category is not None:
                a["category"] = body.category
            if body.sub_category is not None:
                a["sub_category"] = body.sub_category
            if body.screen_orientation is not None:
                a["screen_orientation"] = body.screen_orientation
            if body.coppa is not None:
                a["coppa"] = body.coppa
            if body.ccpa is not None:
                a["ccpa"] = body.ccpa
            if body.vivo_media_id is not None:
                a["vivo_media_id"] = body.vivo_media_id
            # 若仍无 TopOn app_id 但有包名，尝试同步到 TopOn
            if not (a.get("topon_app_id") or "").strip() and (a.get("package_name") or "").strip():
                _ensure_topon_app_id(a, storage.get("settings", {}))
            _save_storage()
            return a
    raise HTTPException(status_code=404, detail="应用不存在")


@app.delete("/api/apps/{app_id}")
def delete_app(app_id: str):
    """删除应用（同时删除其广告位）"""
    storage["apps"] = [a for a in storage["apps"] if a["id"] != app_id]
    storage["placements"] = [p for p in storage["placements"] if p.get("app_id") != app_id]
    _save_storage()
    return {"ok": True}


# ---------- 广告位 ----------

@app.get("/api/placements", response_model=list[PlacementOut])
def list_all_placements(app_id: Optional[str] = None):
    """获取广告位列表，可选按 app_id 筛选"""
    if app_id is not None:
        return [p for p in storage["placements"] if p.get("app_id") == app_id]
    return storage["placements"]


@app.get("/api/apps/{app_id}/placements", response_model=list[PlacementOut])
def list_placements(app_id: str):
    """获取某应用的广告位列表"""
    return [p for p in storage["placements"] if p.get("app_id") == app_id]


@app.post("/api/apps/{app_id}/placements", response_model=PlacementOut)
def create_placement(app_id: str, body: PlacementCreate):
    """新增广告位"""
    # 校验 app 存在
    if not any(a["id"] == app_id for a in storage["apps"]):
        raise HTTPException(status_code=404, detail="应用不存在")
    pid = _new_id()
    item = {
        "id": pid,
        "app_id": app_id,
        "name": body.name,
        "adformat": body.adformat or "rewarded_video",
        "rule_remark": body.rule_remark or "",
        "ad_network_count": body.ad_network_count,
        "enabled": body.enabled,
        "ad_network_units": [],
        "last_topon_placement_id": "",
        "xiaomi_specific_type": getattr(body, "xiaomi_specific_type", "") or "",
        "xiaomi_screen_orientation": getattr(body, "xiaomi_screen_orientation", "") or "",
        "vivo_display_orientation": getattr(body, "vivo_display_orientation", 1) or 1,
        "vivo_interstitial_material": (getattr(body, "vivo_interstitial_material", "") or "half").strip() or "half",
        "vivo_native_render_type": getattr(body, "vivo_native_render_type", 1) or 1,
        "vivo_native_render_styles": (getattr(body, "vivo_native_render_styles", "") or "").strip(),
        "vivo_banner_styles": (getattr(body, "vivo_banner_styles", "") or "").strip(),
    }
    storage["placements"].append(item)
    _save_storage()
    return item


@app.put("/api/placements/{placement_id}", response_model=PlacementOut)
def update_placement(placement_id: str, body: PlacementUpdate):
    """更新广告位"""
    for p in storage["placements"]:
        if p["id"] == placement_id:
            if body.name is not None:
                p["name"] = body.name
            if body.adformat is not None:
                p["adformat"] = body.adformat
            if body.rule_remark is not None:
                p["rule_remark"] = body.rule_remark
            if body.ad_network_count is not None:
                p["ad_network_count"] = body.ad_network_count
            if body.enabled is not None:
                p["enabled"] = body.enabled
            if body.ad_network_units is not None:
                p["ad_network_units"] = body.ad_network_units
            if body.xiaomi_specific_type is not None:
                p["xiaomi_specific_type"] = body.xiaomi_specific_type
            if body.xiaomi_screen_orientation is not None:
                p["xiaomi_screen_orientation"] = body.xiaomi_screen_orientation
            if body.vivo_display_orientation is not None:
                p["vivo_display_orientation"] = body.vivo_display_orientation
            if body.vivo_interstitial_material is not None:
                p["vivo_interstitial_material"] = (body.vivo_interstitial_material or "half").strip() or "half"
            if body.vivo_native_render_type is not None:
                p["vivo_native_render_type"] = body.vivo_native_render_type
            if body.vivo_native_render_styles is not None:
                p["vivo_native_render_styles"] = (body.vivo_native_render_styles or "").strip()
            if body.vivo_banner_styles is not None:
                p["vivo_banner_styles"] = (body.vivo_banner_styles or "").strip()
            _save_storage()
            return p
    raise HTTPException(status_code=404, detail="广告位不存在")


@app.delete("/api/placements/{placement_id}")
def delete_placement(placement_id: str):
    """删除广告位"""
    storage["placements"] = [p for p in storage["placements"] if p["id"] != placement_id]
    _save_storage()
    return {"ok": True}


# ---------- 任务 ----------

_task_queue_lock = threading.Lock()


def _start_next_pending_task() -> None:
    """若当前没有执行中的任务，则取队列中第一个 pending 任务设为 running 并启动执行。"""
    with _task_queue_lock:
        running = [t for t in storage["tasks"] if t.get("status") == "running"]
        if running:
            return
        pending = [t for t in storage["tasks"] if t.get("status") == "pending"]
        pending.sort(key=lambda t: t.get("created_at", 0))
        if not pending:
            return
        next_task = pending[0]
        next_task["status"] = "running"
        _save_storage()
        task_id = next_task["id"]
    threading.Thread(target=_run_task_async, args=(task_id,), daemon=True).start()


def _run_task_async(task_id: str) -> None:
    """在后台线程中执行任务逻辑，更新 task 的 log 与 status 并持久化。异常时也会写入失败状态，避免任务一直卡在执行中。"""
    task = next((t for t in storage["tasks"] if t["id"] == task_id), None)
    if not task or task.get("status") != "running":
        _start_next_pending_task()
        return
    try:
        app = next((a for a in storage["apps"] if a["id"] == task["app_id"]), None)
        if not app:
            task["log"] = task["log"] + "应用不存在。\n"
            task["status"] = "failed"
            return
        placement_ids = task.get("placement_ids") or []
        placements = [p for p in storage["placements"] if p["id"] in placement_ids]
        mode = task.get("mode") or "full"
        settings = storage["settings"]
        topon_app_id = (app.get("topon_app_id") or "").strip()
        topon_key = (settings.get("topon_key") or "").strip()
        topon_secret = (settings.get("topon_secret") or "").strip()
        base_url = (settings.get("topon_base_url") or "https://openapi.toponad.com").strip()

        topon_result_list: list[dict] = []
        if (
            create_placements_on_topon
            and topon_app_id
            and topon_key
            and mode in ("topon-only", "full")
        ):
            placements_payload = [
                {
                    "name": p["name"],
                    "adformat": p.get("adformat") or "rewarded_video",
                    "remark": (p.get("rule_remark") or "").strip(),
                }
                for p in placements
            ]
            ok, result_list, topon_log = create_placements_on_topon(
                base_url, topon_key, topon_secret or "", topon_app_id, placements_payload
            )
            if ok and result_list:
                topon_result_list = result_list
            task["log"] = task["log"] + "已调用 TopOn 接口创建广告位。\n--- TopOn 执行结果 ---\n" + topon_log
            if mode == "topon-only":
                task["status"] = "success" if ok else "failed"
        else:
            if mode in ("topon-only", "full"):
                if not topon_app_id:
                    task["log"] = task["log"] + "未调用 TopOn：该应用未填写 TopOn 应用 ID，请在「应用与广告位」中编辑应用并保存。\n"
                elif not topon_key:
                    task["log"] = task["log"] + "未调用 TopOn：系统配置中 Publisher Key 为空。请在「系统配置」中填写 Publisher Key 并点击保存，然后重新执行任务。\n"
                else:
                    task["log"] = task["log"] + "未调用 TopOn：条件不满足。\n"
            # 不在此处设置 success，等广告联盟逻辑跑完后再统一设置

        if mode in ("adnetwork-only", "full") and create_placements_xiaomi:
            app_channel = (app.get("channel") or "").strip().lower()
            if not app_channel and "小米" in (app.get("name") or ""):
                app_channel = "xiaomi"
            if app_channel == "xiaomi":
                channels = settings.get("adnetwork_channels") or _default_adnetwork_channels()
                xiaomi_cfg = channels.get("xiaomi") or {}
                accounts = xiaomi_cfg.get("accounts") or []
                ad_url = (xiaomi_cfg.get("login_url") or settings.get("adnetwork_url") or "").strip()
                # 根据应用「上架主体」与账号「备注」(name/remark) 匹配，未匹配则用第一个账号
                app_entity = (app.get("publisher_entity") or "").strip()
                chosen = None
                if app_entity and accounts:
                    for ac in accounts:
                        remark = (ac.get("remark") or ac.get("name") or "").strip()
                        if remark == app_entity:
                            chosen = ac
                            break
                if chosen is None and accounts:
                    chosen = accounts[0]
                ad_user = (chosen.get("username") or "").strip() if chosen else (settings.get("adnetwork_username") or "").strip()
                ad_pwd = (chosen.get("password") or "").strip() if chosen else ""
                if not ad_pwd and callable(get_xiaomi_password_from_env):
                    ad_pwd = (get_xiaomi_password_from_env() or "").strip()
                if ad_url and ad_user and ad_pwd:
                    ok_xiaomi = False
                    ids_xiaomi = []
                    match_hint = f"，匹配上架主体「{app_entity}」" if (app_entity and chosen) else ""
                    task["log"] = task["log"] + f"\n使用小米渠道配置执行（账号: {ad_user[:3]}***{match_hint}）。\n"
                    app_name_str = (app.get("name") or "").strip() or "应用"
                    idx = 0
                    xiaomi_placements = []
                    for p in placements:
                        adformat = (p.get("adformat") or "rewarded_video").strip()
                        count = max(1, int(p.get("ad_network_count") or 1))
                        specific_type = (p.get("xiaomi_specific_type") or "").strip()
                        screen_orientation = (p.get("xiaomi_screen_orientation") or "").strip()
                        for _ in range(count):
                            idx += 1
                            name = _adnetwork_placement_name(app_name_str, adformat, idx)
                            xiaomi_placements.append({
                                "name": name,
                                "adformat": adformat,
                                "specific_type": specific_type,
                                "screen_orientation": screen_orientation,
                            })
                    xiaomi_result = [None]

                    headless = task.get("headless", True)
                    task["log"] = task["log"] + f"\n小米建位：以【{'无头' if headless else '有窗（可实时观看）'}】模式启动浏览器。\n"
                    def _run_xiaomi():
                        xiaomi_result[0] = create_placements_xiaomi(
                            ad_url, ad_user, ad_pwd, app.get("name") or "", xiaomi_placements, headless=headless,
                            check_cancelled=lambda: next((t.get("cancelled") for t in storage["tasks"] if t["id"] == task_id), False),
                        )

                    xiaomi_timeout = int(os.environ.get("XIAOMI_AD_TIMEOUT_SECONDS", "600"))
                    xiaomi_timeout = max(300, min(1200, xiaomi_timeout))
                    xiaomi_thread = threading.Thread(target=_run_xiaomi)
                    xiaomi_thread.start()
                    xiaomi_thread.join(timeout=xiaomi_timeout)
                    if xiaomi_thread.is_alive():
                        task["log"] = task["log"] + f"\n--- 小米广告联盟执行结果 ---\n执行超时（{xiaomi_timeout // 60} 分钟），请检查网络或小米后台是否可访问；可设置环境变量 XIAOMI_AD_TIMEOUT_SECONDS 延长超时（单位秒，默认 600）。\n"
                        task["status"] = "failed"
                    elif xiaomi_result[0] is not None:
                        ok_xiaomi, ids_xiaomi, xiaomi_log = xiaomi_result[0]
                        task["log"] = task["log"] + "\n--- 小米广告联盟执行结果 ---\n" + xiaomi_log
                        if not ok_xiaomi and task.get("status") != "failed":
                            task["status"] = "failed"
                        elif ids_xiaomi:
                            task["log"] = task["log"] + "\n创建的广告位 ID: " + ", ".join(ids_xiaomi)
                        # full 模式：将小米广告位 ID 回填到 TopOn 广告源（v3/units），参数取自当前应用配置
                        if (
                            mode == "full"
                            and ok_xiaomi
                            and ids_xiaomi
                            and topon_result_list
                            and create_adsource_topon_v3
                        ):
                            xiaomi_app_id = (app.get("xiaomi_app_id") or "").strip()
                            xiaomi_app_name = (app.get("xiaomi_app_name") or "").strip() or app_name_str
                            topon_network_id = int(app.get("xiaomi_topon_network_id") or 0)
                            v3_base = (settings.get("topon_v3_base_url") or "").strip() or (settings.get("topon_base_url") or "").strip() or TOPON_V3_API_BASE
                            if topon_network_id and xiaomi_app_id:
                                id_offset = 0
                                adsource_ok = 0
                                for i, p in enumerate(placements):
                                    if i >= len(topon_result_list):
                                        break
                                    placement_id = (topon_result_list[i].get("placement_id") or "").strip()
                                    if not placement_id:
                                        continue
                                    mediation_group_id = None
                                    if get_mediation_group_first:
                                        mediation_group_id = get_mediation_group_first(
                                            v3_base, placement_id, topon_key, topon_secret or ""
                                        )
                                    count_i = max(1, int(p.get("ad_network_count") or 1))
                                    for j in range(count_i):
                                        if id_offset + j >= len(ids_xiaomi):
                                            break
                                        unit_id = ids_xiaomi[id_offset + j]
                                        name = f"小米_{unit_id[:8]}"
                                        sort_price = j + 1
                                        ok_ad, adsource_log, adsource_id = create_adsource_topon_v3(
                                            v3_base,
                                            topon_key,
                                            topon_secret or "",
                                            placement_id,
                                            name,
                                            topon_network_id,
                                            {"app_id": xiaomi_app_id, "app_name": xiaomi_app_name, "unit_id": unit_id},
                                        )
                                        if ok_ad:
                                            adsource_ok += 1
                                            if adsource_id and mediation_group_id and bind_adsource_to_default_segment:
                                                ok_bind, bind_log = bind_adsource_to_default_segment(
                                                    v3_base,
                                                    placement_id,
                                                    adsource_id,
                                                    mediation_group_id,
                                                    sort_price,
                                                    topon_key,
                                                    topon_secret or "",
                                                )
                                                if ok_bind:
                                                    task["log"] = task["log"] + f"  已加入默认分组并设排序价格 {sort_price}。\n"
                                                else:
                                                    task["log"] = task["log"] + "  加入默认分组失败: " + (bind_log or "").strip()[:200] + "\n"
                                        task["log"] = task["log"] + f"\n回填 TopOn 广告源 {placement_id} <- {unit_id}: {'成功' if ok_ad else '失败'}\n"
                                        if not ok_ad and adsource_log:
                                            task["log"] = task["log"] + adsource_log.strip() + "\n"
                                    id_offset += count_i
                                task["log"] = task["log"] + f"\nTopOn 广告源回填: 成功 {adsource_ok}/{len(ids_xiaomi)} 个。\n"
                            elif topon_network_id or xiaomi_app_id:
                                task["log"] = task["log"] + "\n未回填 TopOn 广告源: 请在该应用配置中填写 TopOn 小米 Network ID 与米盟 APP ID。\n"
                    else:
                        task["log"] = task["log"] + "\n--- 小米广告联盟执行结果 ---\n执行过程中发生异常，请重试或查看后端日志。\n"
                        task["status"] = "failed"
                    # 将本次创建的联盟广告位 ID 写回各 placement 的 ad_network_units
                    if ids_xiaomi:
                        id_offset = 0
                        for i, p in enumerate(placements):
                            count_i = max(1, int(p.get("ad_network_count") or 1))
                            unit_ids_slice = ids_xiaomi[id_offset : id_offset + count_i] if id_offset < len(ids_xiaomi) else []
                            topon_placement_id = ""
                            if i < len(topon_result_list):
                                topon_placement_id = (topon_result_list[i].get("placement_id") or "").strip()
                            backfilled = mode == "full" and bool(topon_placement_id)
                            for sp in storage["placements"]:
                                if sp["id"] == p["id"]:
                                    existing = sp.get("ad_network_units") or []
                                    by_unit = {u.get("unit_id"): dict(u) for u in existing if u.get("unit_id")}
                                    for uid in unit_ids_slice:
                                        by_unit[uid] = {"unit_id": uid, "backfilled": backfilled, "topon_placement_id": topon_placement_id}
                                    sp["ad_network_units"] = list(by_unit.values())
                                    sp["last_topon_placement_id"] = topon_placement_id or sp.get("last_topon_placement_id") or ""
                                    break
                            id_offset += count_i
                else:
                    hint = "未调用小米广告联盟：请在「系统配置」- 小米渠道中填写登录地址、至少一个账号与密码，并点击「保存配置」后再重新执行任务。"
                    if ad_url and ad_user and not ad_pwd:
                        hint = "未调用小米广告联盟：未检测到密码。请在账号旁的「密码」框填写后点击「保存配置」，或设置环境变量 XIAOMI_AD_PASSWORD，然后重新执行任务。"
                    task["log"] = task["log"] + "\n" + hint + "\n"
            elif app_channel == "vivo" and create_placements_vivo:
                channels = settings.get("adnetwork_channels") or _default_adnetwork_channels()
                vivo_cfg = channels.get("vivo") or {}
                accounts = vivo_cfg.get("accounts") or []
                app_entity = (app.get("publisher_entity") or "").strip()
                chosen = None
                if app_entity and accounts:
                    for ac in accounts:
                        remark = (ac.get("remark") or ac.get("name") or "").strip()
                        if remark == app_entity:
                            chosen = ac
                            break
                if chosen is None and accounts:
                    chosen = accounts[0]
                account_name = (chosen.get("username") or "").strip() if chosen else ""
                secret_key = (chosen.get("password") or "").strip() if chosen else ""
                package_name = (app.get("package_name") or "").strip()
                if account_name and secret_key:
                    match_hint = f"，匹配上架主体「{app_entity}」" if (app_entity and chosen) else ""
                    task["log"] = task["log"] + f"\n使用 vivo 渠道 Open API 执行（账号: {account_name[:3]}***{match_hint}）。\n"
                    app_name_str = (app.get("name") or "").strip() or "应用"
                    vivo_placements = []
                    for p in placements:
                        adformat = (p.get("adformat") or "rewarded_video").strip()
                        count = max(1, int(p.get("ad_network_count") or 1))
                        orientation = int(p.get("vivo_display_orientation") or 1)
                        material = (p.get("vivo_interstitial_material") or "half").strip().lower() or "half"
                        for _ in range(count):
                            name = _adnetwork_placement_name(app_name_str, adformat, len(vivo_placements) + 1)
                            vivo_placements.append({
                                "name": name,
                                "adformat": adformat,
                                "orientation": orientation,
                                "vivo_interstitial_material": material if adformat == "interstitial" else None,
                                "vivo_native_render_type": int(p.get("vivo_native_render_type") or 1),
                                "vivo_native_render_styles": (p.get("vivo_native_render_styles") or "").strip(),
                                "vivo_banner_styles": (p.get("vivo_banner_styles") or "").strip(),
                            })
                    ok_vivo, ids_vivo, vivo_log, media_id_used = create_placements_vivo(
                        account_name,
                        secret_key,
                        app_name_str,
                        package_name,
                        (app.get("vivo_media_id") or "").strip() or None,
                        vivo_placements,
                    )
                    task["log"] = task["log"] + "\n--- vivo 广告联盟执行结果 ---\n" + vivo_log
                    if not ok_vivo and task.get("status") != "failed":
                        task["status"] = "failed"
                    elif ids_vivo:
                        task["log"] = task["log"] + "\n创建的广告位 ID: " + ", ".join(ids_vivo)
                    if media_id_used:
                        for a in storage["apps"]:
                            if a["id"] == app_id:
                                a["vivo_media_id"] = media_id_used
                                break
                        _save_storage()
                    if ids_vivo:
                        id_offset = 0
                        for i, p in enumerate(placements):
                            count_i = max(1, int(p.get("ad_network_count") or 1))
                            unit_ids_slice = ids_vivo[id_offset : id_offset + count_i] if id_offset < len(ids_vivo) else []
                            topon_placement_id = (topon_result_list[i].get("placement_id") or "").strip() if (i < len(topon_result_list)) else ""
                            backfilled = mode == "full" and bool(topon_placement_id)
                            for sp in storage["placements"]:
                                if sp["id"] == p["id"]:
                                    existing = sp.get("ad_network_units") or []
                                    by_unit = {u.get("unit_id"): dict(u) for u in existing if u.get("unit_id")}
                                    for uid in unit_ids_slice:
                                        by_unit[uid] = {"unit_id": uid, "backfilled": backfilled, "topon_placement_id": topon_placement_id}
                                    sp["ad_network_units"] = list(by_unit.values())
                                    if topon_placement_id:
                                        sp["last_topon_placement_id"] = topon_placement_id
                                    break
                            id_offset += count_i
                else:
                    task["log"] = task["log"] + "\n未调用 vivo 广告联盟：请在「系统配置」- vivo 渠道中添加至少一个账号（用户名=联盟账户名，密码=Open API 密钥），并填写上架主体匹配备注后重试。\n"
            elif app_channel and app_channel not in ("xiaomi", "vivo"):
                task["log"] = task["log"] + f"\n当前支持小米、vivo 渠道自动化，应用渠道为「{app.get('channel')}」时暂不执行广告联盟建位。\n"

        if task.get("status") != "failed":
            task["status"] = "success"
    except Exception as e:
        task["log"] = task["log"] + "\n--- 执行异常 ---\n" + (str(e) or repr(e)) + "\n"
        task["status"] = "failed"
    finally:
        if task.get("cancelled"):
            task["status"] = "cancelled"
            task["log"] = task["log"] + "\n用户取消执行。\n"
        _save_storage()
        _start_next_pending_task()


@app.post("/api/tasks", response_model=TaskOut)
def create_task(body: TaskCreate):
    """
    创建执行任务并立即返回；实际执行在后台线程中完成，前端可轮询 GET /api/tasks/{id} 获取最新状态与日志。
    """
    app = next((a for a in storage["apps"] if a["id"] == body.app_id), None)
    if not app:
        raise HTTPException(status_code=404, detail="应用不存在")
    if not body.placement_ids:
        raise HTTPException(status_code=400, detail="请至少选择一个广告位")

    placements = [p for p in storage["placements"] if p["id"] in body.placement_ids]
    total_slots = sum(p.get("ad_network_count", 1) for p in placements)

    task_id = _new_id()
    now_ms = int(time.time() * 1000)
    log = (
        f"任务 {task_id} 已创建。\n"
        f"应用：{app['name']}\n模式：{body.mode}\n广告位数量：{len(placements)}\n"
        f"预计在广告联盟创建的广告位 ID 总数：{total_slots}\n\n"
    )

    task = {
        "id": task_id,
        "app_id": body.app_id,
        "app_name": app["name"],
        "mode": body.mode,
        "placement_ids": body.placement_ids,
        "status": "pending",
        "created_at": now_ms,
        "log": log,
        "headless": body.headless if body.headless is not None else True,
    }
    storage["tasks"].append(task)
    _save_storage()
    _start_next_pending_task()
    return task


@app.post("/api/test-topon")
def test_topon(body: TaskCreate):
    """
    真实环境测试：用当前选中的应用和广告位直接调用 TopOn 创建广告位，不写入任务记录。
    返回执行结果与日志，便于核对配置是否正确。
    """
    app = next((a for a in storage["apps"] if a["id"] == body.app_id), None)
    if not app:
        raise HTTPException(status_code=404, detail="应用不存在")
    if not body.placement_ids:
        raise HTTPException(status_code=400, detail="请至少选择一个广告位")

    placements = [p for p in storage["placements"] if p["id"] in body.placement_ids]
    topon_app_id = (app.get("topon_app_id") or "").strip()
    settings = storage["settings"]
    topon_key = (settings.get("topon_key") or "").strip()
    topon_secret = (settings.get("topon_secret") or "").strip()
    base_url = (settings.get("topon_base_url") or "https://openapi.toponad.com").strip()

    if not topon_app_id or not topon_key:
        return {
            "ok": False,
            "log": "请先在系统配置中填写 Publisher Key，并在该应用中填写 TopOn app_id。",
            "placements_created": [],
        }

    if not create_placements_on_topon:
        return {
            "ok": False,
            "log": "后端未加载 ad_id_auto 模块，无法调用 TopOn API。",
            "placements_created": [],
        }

    placements_payload = [
        {
            "name": p["name"],
            "adformat": p.get("adformat") or "rewarded_video",
            "remark": (p.get("rule_remark") or "").strip(),
        }
        for p in placements
    ]
    ok, result_list, topon_log = create_placements_on_topon(
        base_url, topon_key, topon_secret or "", topon_app_id, placements_payload
    )
    return {
        "ok": ok,
        "log": topon_log,
        "placements_created": result_list if ok else [],
    }


@app.post("/api/test-adsource-callback")
def test_adsource_callback(body: TestAdsourceCallbackBody):
    """
    仅测试回填：用指定的 TopOn placement_id、小米广告位 unit_id 和当前应用的米盟参数，
    调用 TopOn v3/units 添加广告源，返回成功与否和 TopOn 原始响应，便于排查回填失败原因。
    """
    app = next((a for a in storage["apps"] if a["id"] == body.app_id), None)
    if not app:
        raise HTTPException(status_code=404, detail="应用不存在")
    placement_id = (body.placement_id or "").strip()
    unit_id = (body.unit_id or "").strip()
    if not placement_id or not unit_id:
        raise HTTPException(status_code=400, detail="请填写 placement_id 与 unit_id")

    xiaomi_app_id = (app.get("xiaomi_app_id") or "").strip()
    xiaomi_app_name = (app.get("xiaomi_app_name") or "").strip() or (app.get("name") or "").strip()
    topon_network_id = int(app.get("xiaomi_topon_network_id") or 0)
    if not topon_network_id or not xiaomi_app_id:
        return {
            "ok": False,
            "log": "该应用未配置 TopOn 小米 Network ID 或米盟 APP ID，请在编辑应用中填写后再测试。",
        }

    settings = storage["settings"]
    topon_key = (settings.get("topon_key") or "").strip()
    topon_secret = (settings.get("topon_secret") or "").strip()
    v3_base = (settings.get("topon_v3_base_url") or "").strip() or (settings.get("topon_base_url") or "").strip() or TOPON_V3_API_BASE
    if not topon_key:
        return {"ok": False, "log": "请先在系统配置中填写 TopOn Publisher Key。"}

    if not create_adsource_topon_v3:
        return {"ok": False, "log": "后端未加载 ad_id_auto 模块，无法调用 TopOn Adsource API。"}

    name = f"小米_{unit_id[:8]}"
    ok_ad, adsource_log, adsource_id = create_adsource_topon_v3(
        v3_base,
        topon_key,
        topon_secret or "",
        placement_id,
        name,
        topon_network_id,
        {"app_id": xiaomi_app_id, "app_name": xiaomi_app_name, "unit_id": unit_id},
    )
    if ok_ad and adsource_id and get_mediation_group_first and bind_adsource_to_default_segment:
        mediation_group_id = get_mediation_group_first(v3_base, placement_id, topon_key, topon_secret or "")
        if mediation_group_id:
            ok_bind, bind_log = bind_adsource_to_default_segment(
                v3_base, placement_id, adsource_id, mediation_group_id, 1, topon_key, topon_secret or ""
            )
            if ok_bind:
                adsource_log = (adsource_log or "").strip() + "\n\n已加入默认分组并设置排序价格 1，TopOn 后台「默认分组」中应可见。"
            else:
                adsource_log = (adsource_log or "").strip() + "\n\n加入默认分组失败: " + (bind_log or "").strip()[:300]
        else:
            adsource_log = (adsource_log or "").strip() + "\n\n未获取到 mediation_group，未执行加入默认分组；请到 TopOn 后台手动添加。"
    elif ok_ad and adsource_log:
        adsource_log = (adsource_log or "").strip() + "\n\n说明：TopOn 创建后该广告源为「未绑定、未启用」状态，请到 TopOn 后台「聚合管理」→ 默认分组 →「添加广告源」中勾选并添加、设置排序价格后启用。"
    # 回填成功时更新该 placement 下对应 unit 的 backfilled 状态
    if ok_ad and unit_id:
        for sp in storage["placements"]:
            if sp.get("app_id") != body.app_id:
                continue
            if sp.get("last_topon_placement_id") == placement_id or placement_id in [
                (u.get("topon_placement_id") or "") for u in (sp.get("ad_network_units") or [])
            ]:
                for u in sp.get("ad_network_units") or []:
                    if (u.get("unit_id") or "") == unit_id:
                        u["backfilled"] = True
                        break
                _save_storage()
                break
    return {"ok": ok_ad, "log": adsource_log or ""}


def _mark_stale_running_tasks() -> None:
    """将超过 10 分钟仍为「执行中」的任务标为失败，避免一直显示执行中；并启动下一个排队任务。"""
    now_s = int(time.time())
    changed = False
    for t in storage["tasks"]:
        if t.get("status") != "running":
            continue
        created_s = int((t.get("created_at") or 0) / 1000)
        if now_s - created_s > 600:
            t["status"] = "failed"
            t["log"] = (t.get("log") or "") + "\n任务执行超时或服务曾重启，已自动标记为失败。\n"
            changed = True
    if changed:
        _save_storage()
        _start_next_pending_task()


@app.get("/api/tasks", response_model=list[TaskOut])
def list_tasks():
    """获取任务列表"""
    _mark_stale_running_tasks()
    return sorted(storage["tasks"], key=lambda t: t["created_at"], reverse=True)


@app.get("/api/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: str):
    """获取单个任务详情"""
    _mark_stale_running_tasks()
    for t in storage["tasks"]:
        if t["id"] == task_id:
            return t
    raise HTTPException(status_code=404, detail="任务不存在")


@app.post("/api/tasks/{task_id}/cancel", response_model=TaskOut)
def cancel_task(task_id: str):
    """取消任务：排队中的任务直接标为已取消并启动下一项；执行中的任务打标，线程结束后会写入已取消。"""
    _mark_stale_running_tasks()
    task = next((t for t in storage["tasks"] if t["id"] == task_id), None)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    status = task.get("status")
    if status == "pending":
        task["status"] = "cancelled"
        task["log"] = task["log"] + "\n用户取消执行。\n"
        _save_storage()
        _start_next_pending_task()
        return task
    if status == "running":
        task["cancelled"] = True
        _save_storage()
        return task
    raise HTTPException(status_code=400, detail="仅可取消「排队中」或「执行中」的任务")


# ---------- 系统配置 ----------

@app.get("/api/settings", response_model=SettingsOut)
def get_settings():
    """获取系统配置（敏感字段可做掩码）"""
    s = storage["settings"]
    channels = s.get("adnetwork_channels")
    if not channels:
        channels = _default_adnetwork_channels()
        if s.get("adnetwork_url") or s.get("adnetwork_username"):
            channels["xiaomi"] = {
                "login_url": (s.get("adnetwork_url") or "").strip(),
                "accounts": [{"id": _new_id(), "name": "默认", "username": (s.get("adnetwork_username") or "").strip() }] if s.get("adnetwork_username") else [],
            }
        s["adnetwork_channels"] = channels
    return s


@app.post("/api/settings", response_model=SettingsOut)
def update_settings(body: SettingsUpdate):
    """保存系统配置"""
    s = storage["settings"]
    if body.topon_key is not None:
        s["topon_key"] = body.topon_key
    if body.topon_secret is not None:
        s["topon_secret"] = body.topon_secret
    if body.topon_base_url is not None:
        s["topon_base_url"] = body.topon_base_url
    if body.topon_v3_base_url is not None:
        s["topon_v3_base_url"] = (body.topon_v3_base_url or "").strip()
    if body.adnetwork_url is not None:
        s["adnetwork_url"] = body.adnetwork_url
    if body.adnetwork_username is not None:
        s["adnetwork_username"] = body.adnetwork_username
    if body.adnetwork_channels is not None:
        s["adnetwork_channels"] = body.adnetwork_channels
    _save_storage()
    return storage["settings"]


@app.post("/api/settings/test")
def test_settings():
    """测试连接（TopOn / 广告联盟），当前仅返回模拟结果"""
    return {
        "ok": True,
        "message": "（演示）假设已成功连接 TopOn Open API。实际测试需在 backend 中调用真实接口。",
    }


@app.post("/api/test-xiaomi-login")
def api_test_xiaomi_login(body: Optional[TestXiaomiLoginBody] = None):
    """仅验证小米联盟登录是否成功（不创建广告位）。body.headless=False 时可弹出浏览器窗口实时观看操作。"""
    if not test_login_xiaomi:
        raise HTTPException(status_code=503, detail="小米联盟模块未安装或不可用")
    settings = storage["settings"]
    channels = settings.get("adnetwork_channels") or _default_adnetwork_channels()
    xiaomi_cfg = channels.get("xiaomi") or {}
    accounts = xiaomi_cfg.get("accounts") or []
    login_url = (xiaomi_cfg.get("login_url") or settings.get("adnetwork_url") or "").strip()
    username = (accounts[0].get("username") or "").strip() if accounts else (settings.get("adnetwork_username") or "").strip()
    password = (accounts[0].get("password") or "").strip() if accounts else ""
    if not password and callable(get_xiaomi_password_from_env):
        password = (get_xiaomi_password_from_env() or "").strip()
    if not login_url or not username:
        raise HTTPException(status_code=400, detail="请先在系统配置中填写小米联盟登录地址和登录账号")
    if not password:
        raise HTTPException(status_code=400, detail="请填写账号密码或设置环境变量 AD_NETWORK_PASSWORD / XIAOMI_AD_PASSWORD")

    verify_timeout = int(os.environ.get("XIAOMI_VERIFY_LOGIN_TIMEOUT_SECONDS", "300"))
    verify_timeout = max(90, min(600, verify_timeout))
    headless = body.headless if body is not None else True
    result = [None]
    def _run():
        try:
            result[0] = test_login_xiaomi(login_url, username, password, headless=headless, timeout_seconds=40)
        except Exception as e:
            result[0] = (False, str(e))

    t = threading.Thread(target=_run)
    t.start()
    t.join(timeout=verify_timeout)
    if t.is_alive():
        return {"ok": False, "log": f"验证超时（{verify_timeout} 秒）。请检查网络、小米后台是否可访问，或稍后重试。可设置环境变量 XIAOMI_VERIFY_LOGIN_TIMEOUT_SECONDS 延长（默认 300）。"}
    if result[0] is None:
        return {"ok": False, "log": "验证执行异常，未返回结果。"}
    ok, log = result[0]
    return {"ok": ok, "log": log}


# ---------- 健康检查 ----------

@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- 托管前端（同一端口访问） ----------

_frontend_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend")
if os.path.isdir(_frontend_dir):
    app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="frontend")
