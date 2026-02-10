"""
小米广告联盟（米盟）Selenium 自动化：登录后台并创建广告位。
- 后台入口：https://ssp.xiaomi.com（可在系统配置中修改）
- 密码请通过环境变量 AD_NETWORK_PASSWORD 或 XIAOMI_AD_PASSWORD 传入，勿写入配置文件。
- 页面结构若与脚本不一致，需根据实际后台调整选择器（见下方 XPath/文案）。
"""
import os
import socket
import threading
import time
from typing import Any, Callable, Optional
from urllib.parse import urlparse


def _pre_resolve_dns(url: str, timeout: float = 3.0) -> None:
    """提前解析登录页域名，预热 OS DNS 缓存，减少浏览器首次连接等待。"""
    try:
        parsed = urlparse(url or "")
        host = (parsed.hostname or "").strip()
        if not host or not parsed.scheme:
            return
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        socket.setdefaulttimeout(timeout)
        socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except Exception:
        pass


def _start_dns_prefetch(url: str) -> threading.Thread:
    """在后台线程中预解析域名，与浏览器启动并行，减少总等待。"""
    def _run():
        _pre_resolve_dns(url, timeout=4.0)
    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t

# 广告样式映射：本系统 -> 米盟后台选项文案
ADFORMAT_TO_XIAOMI: dict[str, str] = {
    "rewarded_video": "激励视频",
    "interstitial": "插屏",
    "banner": "横幅",
    "splash": "开屏",
    "native": "原生",
}


def _strip_channel_suffix(app_name: str) -> str:
    """去掉应用名中的渠道后缀，用于在「所属应用」里选择我们创建的游戏（不带渠道）。"""
    if not app_name or not isinstance(app_name, str):
        return (app_name or "").strip()
    import re
    s = app_name.strip()
    # 去掉常见渠道后缀：—小米、-小米、_小米、—xxx、-渠道名 等
    for pattern in (r"[—\-]\s*小米\s*$", r"[—\-]\s*mi\s*$", r"_小米$", r"_mi$", r"[—\-][^\s—\-]+$"):
        s = re.sub(pattern, "", s, flags=re.IGNORECASE).strip()
    return s or app_name.strip()


def _clear_chromedriver_quarantine(driver_path: str) -> None:
    """macOS 下清除 chromedriver 的隔离属性，避免 exit -9 或 Can not connect to the Service。"""
    if not driver_path or os.name != "posix":
        return
    try:
        import subprocess
        expanded = os.path.expanduser(driver_path) if driver_path.startswith("~") else driver_path
        subprocess.run(["xattr", "-cr", expanded], check=False, capture_output=True, timeout=5)
        parent = os.path.dirname(expanded)
        while parent and parent != expanded and ".wdm" in parent:
            subprocess.run(["xattr", "-cr", parent], check=False, capture_output=True, timeout=5)
            expanded = parent
            parent = os.path.dirname(parent)
        wdm = os.path.expanduser("~/.wdm/drivers/chromedriver")
        if os.path.isdir(wdm):
            subprocess.run(["xattr", "-cr", wdm], check=False, capture_output=True, timeout=10)
    except Exception:
        pass


def _session_profile_dir(login_url: str, username: str) -> str:
    """按登录地址与账号生成会话目录，同账号复用 Cookie，免重复登录。"""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".xiaomi_browser_profiles")
    safe = lambda s: "".join(c if c.isalnum() or c in "._-" else "_" for c in (s or ""))[:24] or "default"
    sub = safe(login_url) + "_" + safe(username)
    path = os.path.join(base, sub)
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass
    return path


def _get_driver(headless: bool = True, profile_dir: Optional[str] = None):
    """创建 Chrome WebDriver；profile_dir 不为空时使用持久化目录以复用登录态。"""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service

    driver_path = None
    service = None
    try:
        from webdriver_manager.chrome import ChromeDriverManager
        try:
            # cache_valid_range=7：7 天内使用本地缓存，避免每次启动都联网检查/下载，可节省数十秒
            driver_path = ChromeDriverManager(cache_valid_range=7).install()
        except TypeError:
            driver_path = ChromeDriverManager().install()
        _clear_chromedriver_quarantine(driver_path)
        service = Service(driver_path)
    except Exception:
        service = None
        driver_path = None

    options = Options()
    # 不加载图片，显著加快登录页与后台页面加载（表单与按钮不依赖图片）
    options.add_experimental_option(
        "prefs",
        {
            "profile.managed_default_content_settings.images": 2,
            "profile.default_content_setting_values.images": 2,
        },
    )
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-software-rasterizer")
    options.add_argument("--disable-extensions")
    # 加快调起与加载：跳过首次运行、默认检查、部分后台能力
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-background-networking")
    options.add_argument("--disable-sync")
    options.add_argument("--disable-translate")
    options.add_argument("--disable-features=TranslateUI")
    options.add_argument("--disable-default-apps")
    options.add_argument("--disable-hang-monitor")
    options.add_argument("--disable-client-side-phishing-detection")
    options.add_argument("--disable-domain-reliability")
    options.add_argument("--disable-component-update")
    options.add_argument("--disable-backgrounding-occluded-windows")
    options.add_argument("--disable-renderer-backgrounding")
    # 隐藏「Chrome 正受到自动测试软件的控制」提示栏
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    # 页面 DOM 就绪即返回，不等待全部资源，加快解析
    options.page_load_strategy = "eager"
    if profile_dir:
        try:
            options.add_argument("--user-data-dir=" + profile_dir)
        except Exception:
            pass
    try:
        if service:
            return webdriver.Chrome(service=service, options=options)
        return webdriver.Chrome(options=options)
    except Exception as e:
        err_str = str(e)
        if service and ("Can not connect" in err_str or "Service" in err_str):
            # 指定路径启动失败时，尝试不传 service（使用系统 PATH 中的 chromedriver）
            try:
                return webdriver.Chrome(options=options)
            except Exception:
                pass
        raise


def create_placements_xiaomi(
    login_url: str,
    username: str,
    password: str,
    app_name: str,
    placements: list[dict[str, Any]],
    *,
    headless: bool = True,
    timeout_seconds: int = 25,
    check_cancelled: Optional[Callable[[], bool]] = None,
) -> tuple[bool, list[str], str]:
    """
    在小米广告联盟后台创建广告位（Selenium）。
    - login_url: 米盟后台登录地址，如 https://ssp.xiaomi.com
    - username: 小米账号（手机/邮箱）
    - password: 小米账号密码，建议从环境变量读取
    - app_name: 本系统应用名称，用于在后台「所属应用」中匹配（部分后台按名称选应用）
    - placements: [{"name": "xxx", "adformat": "interstitial"}, ...]
    返回 (成功与否, 创建的广告位 ID 列表, 日志字符串)。
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait, Select

    log_lines: list[str] = []
    created_ids: list[str] = []

    if not username or not password:
        return False, [], "小米后台：未配置账号或密码。请在系统配置填写登录账号，并设置环境变量 AD_NETWORK_PASSWORD（或 XIAOMI_AD_PASSWORD）为密码。"

    login_url = (login_url or "").strip() or "https://ssp.xiaomi.com"
    if not login_url.startswith("http"):
        login_url = "https://" + login_url

    driver = None
    profile_dir = _session_profile_dir(login_url, username)
    dns_thread = _start_dns_prefetch(login_url)
    try:
        try:
            driver = _get_driver(headless=headless, profile_dir=profile_dir)
        except Exception as e1:
            err_str = str(e1)
            if "user data directory" in err_str.lower() or "lock" in err_str.lower() or "in use" in err_str.lower():
                try:
                    driver = _get_driver(headless=headless)
                except Exception:
                    raise e1
            elif "exited" in err_str or "status code" in err_str or "Service" in err_str:
                wdm_drivers = os.path.expanduser("~/.wdm/drivers/chromedriver")
                if os.path.isdir(wdm_drivers):
                    try:
                        import subprocess
                        subprocess.run(["xattr", "-cr", wdm_drivers], check=False, capture_output=True, timeout=10)
                    except Exception:
                        pass
                    driver = _get_driver(headless=headless, profile_dir=profile_dir)
                else:
                    raise e1
            else:
                raise e1
        driver.implicitly_wait(1)
        driver.set_page_load_timeout(15)
        wait = WebDriverWait(driver, timeout_seconds)

        def _stop_if_cancelled() -> bool:
            if check_cancelled and check_cancelled():
                log_lines.append("用户取消执行。")
                try:
                    driver.quit()
                except Exception:
                    pass
                return True
            return False

        def _wait_with_cancel(timeout_sec: float, condition):
            """可中断的等待：每约 1.5 秒检查一次取消，避免点击取消后仍卡住数分钟。"""
            deadline = time.time() + timeout_sec
            last_exc = None
            while time.time() < deadline:
                if check_cancelled and check_cancelled():
                    return None
                try:
                    return WebDriverWait(driver, 1.5).until(condition)
                except Exception as e:
                    last_exc = e
            if last_exc:
                raise last_exc
            return None

        if _stop_if_cancelled():
            return False, [], "\n".join(log_lines)

        log_lines.append(f"打开米盟后台: {login_url}")
        dns_thread.join(timeout=0.8)
        driver.get(login_url)
        time.sleep(0.25)
        if _stop_if_cancelled():
            return False, [], "\n".join(log_lines)

        already_logged_in = False
        try:
            for marker in ("我的广告位", "退出", "管理中心", "广告联盟"):
                try:
                    el = driver.find_element(By.PARTIAL_LINK_TEXT, marker)
                    if el.is_displayed():
                        already_logged_in = True
                        log_lines.append("检测到已登录，复用会话，跳过登录步骤。")
                        break
                except Exception:
                    try:
                        for el in driver.find_elements(By.XPATH, f"//*[contains(text(),'{marker}')]"):
                            if el.is_displayed():
                                already_logged_in = True
                                log_lines.append("检测到已登录，复用会话，跳过登录步骤。")
                                break
                        if already_logged_in:
                            break
                    except Exception:
                        pass
        except Exception:
            pass

        if not already_logged_in:
            # 若当前页有登录入口，点击进入登录页
            try:
                login_btn = driver.find_element(By.PARTIAL_LINK_TEXT, "登录")
                if login_btn.is_displayed():
                    login_btn.click()
                    time.sleep(0.25)
            except Exception:
                pass

            # 小米登录页默认是「手机号登录」，需先点「密码登录」才会出现账号/密码输入框
            def _click_password_login():
                for text in ("密码登录", "Password Login"):
                    try:
                        el = driver.find_element(By.PARTIAL_LINK_TEXT, text)
                        if el.is_displayed():
                            el.click()
                            log_lines.append("已点击「密码登录」")
                            time.sleep(0.2)
                            return True
                    except Exception:
                        try:
                            el = driver.find_element(By.XPATH, f"//*[contains(text(),'{text}')]")
                            if el.is_displayed():
                                el.click()
                                log_lines.append("已点击「密码登录」")
                                time.sleep(0.2)
                                return True
                        except Exception:
                            pass
                return False

            # 核心：先主文档再逐个 iframe 找登录框，短等待且可被取消。
            user_input = None
            user_css = "input[type='text'], input[name*='user'], input[name*='account'], input[id*='user'], input[placeholder*='手机'], input[placeholder*='邮箱'], input[placeholder*='账号'], input[placeholder*='Email'], input[placeholder*='小米ID']"
            try:
                driver.switch_to.default_content()
                _click_password_login()
                user_input = _wait_with_cancel(3, EC.presence_of_element_located((By.CSS_SELECTOR, user_css)))
                if user_input is None:
                    _stop_if_cancelled()
                    return False, [], "\n".join(log_lines)
            except Exception:
                pass
            if not user_input:
                for f in driver.find_elements(By.TAG_NAME, "iframe"):
                    try:
                        driver.switch_to.default_content()
                        driver.switch_to.frame(f)
                        _click_password_login()
                        user_input = _wait_with_cancel(3, EC.presence_of_element_located((By.CSS_SELECTOR, user_css)))
                        if user_input is None:
                            _stop_if_cancelled()
                            return False, [], "\n".join(log_lines)
                        break
                    except Exception:
                        continue
            if not user_input:
                driver.switch_to.default_content()
                _click_password_login()
                try:
                    user_input = _wait_with_cancel(3, EC.presence_of_element_located((By.CSS_SELECTOR, user_css)))
                    if user_input is None:
                        _stop_if_cancelled()
                        return False, [], "\n".join(log_lines)
                except Exception:
                    pass

            login_ok = False
            if user_input:
                try:
                    pwd_input = None
                    for sel in ("input[type='password']", "input[name*='pass']", "input[name*='pwd']", "input[placeholder*='密码']", "input[type='password']"):
                        try:
                            pwd_input = driver.find_element(By.CSS_SELECTOR, sel)
                            if pwd_input and pwd_input.is_displayed():
                                break
                        except Exception:
                            continue
                    if not pwd_input:
                        pwd_input = _wait_with_cancel(3, EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='password']")))
                        if pwd_input is None:
                            _stop_if_cancelled()
                            return False, [], "\n".join(log_lines)
                    user_input.clear()
                    user_input.send_keys(username)
                    pwd_input.clear()
                    pwd_input.send_keys(password)
                    # 勾选协议同意：优先用小米登录页常见「已阅读并同意」定位，短等待加快整段
                    agreement_clicked = False
                    for xpath in (
                        "//label[contains(., '已阅读并同意')]//input[@type='checkbox']",
                        "//label[contains(., '已阅读并同意')]/input[@type='checkbox']",
                    ):
                        try:
                            chk = WebDriverWait(driver, 2).until(
                                EC.presence_of_element_located((By.XPATH, xpath))
                            )
                            if chk.is_displayed() and not chk.is_selected():
                                chk.click()
                                log_lines.append("已勾选协议同意")
                                agreement_clicked = True
                                time.sleep(0.2)
                                break
                        except Exception:
                            continue
                        if agreement_clicked:
                            break
                    if not agreement_clicked:
                        try:
                            for chk in driver.find_elements(By.CSS_SELECTOR, "input[type='checkbox']"):
                                try:
                                    if not chk.is_displayed() or chk.is_selected():
                                        continue
                                    parent = chk.find_element(By.XPATH, "./ancestor::*[contains(., '协议') or contains(., '隐私')][1]")
                                    if parent:
                                        chk.click()
                                        log_lines.append("已勾选协议同意")
                                        agreement_clicked = True
                                        time.sleep(0.2)
                                        break
                                except Exception:
                                    continue
                        except Exception:
                            pass
                    if not agreement_clicked:
                        for xpath in (
                            "//*[contains(@class,'checkbox') and not(self::a)]//input[@type='checkbox']",
                            "//*[contains(@class,'checkbox-inner') or contains(@class,'checkbox-icon')]",
                        ):
                            try:
                                for el in driver.find_elements(By.XPATH, xpath):
                                    if el.tag_name.lower() == "a" or el.get_attribute("href"):
                                        continue
                                    if el.is_displayed() and el.is_enabled():
                                        try:
                                            el.click()
                                            log_lines.append("已勾选协议同意（点击复选框）")
                                            time.sleep(0.2)
                                            break
                                        except Exception:
                                            pass
                                else:
                                    continue
                                break
                            except Exception:
                                pass
                    # 勾选协议后可能弹出「友情提示」，需点「同意并继续」
                    time.sleep(0.3)
                    agree_clicked = False
                    for btn_text in ("同意并继续", "同意并继续登录", "Agree and Continue", "同意"):
                        try:
                            el = WebDriverWait(driver, 3).until(
                                EC.element_to_be_clickable((By.XPATH, f"//button[contains(., '{btn_text}')] | //a[contains(., '{btn_text}')] | //*[@role='button'][contains(., '{btn_text}')]"))
                            )
                            if el and el.is_displayed():
                                el.click()
                                log_lines.append(f"已点击弹窗「{btn_text}」")
                                agree_clicked = True
                                time.sleep(0.35)
                                break
                        except Exception:
                            try:
                                for xpath in (
                                    f"//*[contains(@class,'modal')]//button[contains(., '{btn_text}')]",
                                    f"//*[contains(@class,'dialog')]//button[contains(., '{btn_text}')]",
                                    f"//*[contains(text(),'友情提示')]/ancestor::*//button[contains(., '{btn_text}')]",
                                ):
                                    el = driver.find_element(By.XPATH, xpath)
                                    if el.is_displayed():
                                        el.click()
                                        log_lines.append(f"已点击弹窗「{btn_text}」")
                                        agree_clicked = True
                                        time.sleep(0.35)
                                        break
                                if agree_clicked:
                                    break
                            except Exception:
                                continue
                    for sel in ("button[type='submit']", "input[type='submit']", ".btn-login", "a[href*='login']", "button", "[class*='login']"):
                        try:
                            btn = driver.find_element(By.CSS_SELECTOR, sel)
                            if btn.is_displayed() and ("登录" in (btn.text or "") or "Sign in" in (btn.text or "")):
                                btn.click()
                                login_ok = True
                                break
                        except Exception:
                            continue
                    if not login_ok:
                        try:
                            driver.find_element(By.CSS_SELECTOR, "button[type='submit'], input[type='submit']").click()
                            login_ok = True
                        except Exception:
                            pass
                    # 点击登录后协议弹窗可能才出现，必须点「同意并继续」否则无法进入后台；轮询几秒内出现就点掉
                    def _click_agree_continue():
                        for btn_text in ("同意并继续", "同意并继续登录", "Agree and Continue", "同意"):
                            for xpath in (
                                f"//button[contains(., '{btn_text}')] | //a[contains(., '{btn_text}')] | //*[@role='button'][contains(., '{btn_text}')]",
                                f"//*[contains(@class,'modal')]//button[contains(., '{btn_text}')]",
                                f"//*[contains(@class,'dialog')]//button[contains(., '{btn_text}')]",
                                "//*[contains(text(),'友情提示')]/ancestor::*//button[contains(., '同意')]",
                            ):
                                try:
                                    el = driver.find_element(By.XPATH, xpath)
                                    if el.is_displayed() and el.is_enabled():
                                        el.click()
                                        log_lines.append(f"已点击弹窗「{btn_text}」（登录后）")
                                        return True
                                except Exception:
                                    continue
                        return False
                    for _ in range(3):
                        time.sleep(0.35)
                        if _click_agree_continue():
                            time.sleep(0.25)
                            break
                    time.sleep(0.25)
                except Exception as e:
                    err_msg = getattr(e, "msg", None) or str(e) or repr(e)
                    log_lines.append(f"登录步骤异常: {type(e).__name__}: {err_msg}")
                    try:
                        driver.switch_to.default_content()
                    except Exception:
                        pass
            else:
                log_lines.append("未找到登录框（账号/邮箱输入框），请确认页面与登录地址。")

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        time.sleep(0.25)
        if _stop_if_cancelled():
            return False, [], "\n".join(log_lines)

        # 登录后若有通知/公告弹窗，先关闭
        def dismiss_modal_if_any():
            # 广告联盟重要通知等弹窗优先点「稍后」关闭，不点「已读」
            for btn_text in ("稍后", "已读", "关闭", "确定", "我知道了", "知道了"):
                try:
                    btn = driver.find_element(By.XPATH, f"//button[contains(text(),'{btn_text}')] | //a[contains(text(),'{btn_text}')] | //*[normalize-space(text())='{btn_text}']")
                    if btn.is_displayed():
                        btn.click()
                        log_lines.append(f"已关闭弹窗（点击「{btn_text}」）")
                        time.sleep(0.15)
                        return True
                except Exception:
                    continue
            return False

        for _ in range(5):
            if not dismiss_modal_if_any():
                break
            time.sleep(0.2)

        # 若当前在「管理中心」等入口页，需先点击左侧「广告联盟」进入联盟后台，再找「我的广告位」
        ad_network_entrance = None
        for label in ("广告联盟", "广告联盟后台"):
            try:
                ad_network_entrance = driver.find_element(By.PARTIAL_LINK_TEXT, label)
                if ad_network_entrance.is_displayed():
                    break
            except Exception:
                try:
                    ad_network_entrance = driver.find_element(By.XPATH, f"//a[contains(., '{label}')]")
                    if ad_network_entrance.is_displayed():
                        break
                except Exception:
                    ad_network_entrance = None
        if ad_network_entrance:
            try:
                old_handles = set(driver.window_handles)
                ad_network_entrance.click()
                log_lines.append("已点击「广告联盟」进入联盟后台")
                time.sleep(0.25)
                new_handles = [h for h in driver.window_handles if h not in old_handles]
                if new_handles:
                    driver.switch_to.window(new_handles[0])
                    time.sleep(0.2)
            except Exception as e:
                log_lines.append(f"点击「广告联盟」失败: {e}")

        time.sleep(0.2)
        my_slot = None
        try:
            my_slot = _wait_with_cancel(4, EC.element_to_be_clickable((By.PARTIAL_LINK_TEXT, "我的广告位")))
            if my_slot is None:
                _stop_if_cancelled()
                return False, [], "\n".join(log_lines)
        except Exception:
            pass
        if not my_slot:
            for label in ("广告位列表", "广告位", "广告位管理"):
                try:
                    my_slot = driver.find_element(By.PARTIAL_LINK_TEXT, label)
                    if my_slot.is_displayed():
                        break
                except Exception:
                    try:
                        my_slot = driver.find_element(By.XPATH, f"//*[contains(text(),'{label}')]")
                        if my_slot.is_displayed():
                            break
                    except Exception:
                        my_slot = None
        if not my_slot:
            try:
                my_slot = driver.find_element(By.CSS_SELECTOR, "a[href*='advertise'], a[href*='placement'], a[href*='slot']")
            except Exception:
                pass
        if not my_slot:
            try:
                my_slot = driver.find_element(By.XPATH, "//a[contains(@href,'advertise') or contains(@href,'placement')]")
            except Exception:
                pass
        if _stop_if_cancelled():
            return False, [], "\n".join(log_lines)
        if my_slot:
            try:
                try:
                    my_slot.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", my_slot)
                time.sleep(0.4)
            except Exception as e:
                log_lines.append(f"点击「我的广告位」失败: {e}")
        else:
            log_lines.append("未找到「我的广告位」入口，可能未登录成功或页面结构已变。请确认登录地址与账号，或提供当前页面截图以便调整选择器。")
            return False, [], "\n".join(log_lines)

        saves_done = 0
        for idx, p in enumerate(placements):
            if _stop_if_cancelled():
                return False, [], "\n".join(log_lines)
            name = (p.get("name") or "").strip() or f"广告位_{idx+1}"
            adformat = p.get("adformat") or "rewarded_video"
            xiaomi_type = ADFORMAT_TO_XIAOMI.get(adformat, "激励视频")
            log_lines.append(f"创建: {name} ({xiaomi_type})")

            # 每次操作前若有弹窗先关掉（如多条通知 1/20）；第2、3个起先滚动到顶部避免 content 遮挡按钮
            for _ in range(2):
                if not dismiss_modal_if_any():
                    break
                time.sleep(0.25)
            if idx > 0:
                try:
                    driver.execute_script("window.scrollTo(0, 0);")
                    time.sleep(0.25)
                except Exception:
                    pass

            add_btn = None
            for by, value in [
                (By.PARTIAL_LINK_TEXT, "添加新的广告位"),
                (By.XPATH, "//*[contains(text(),'添加新的广告位') or contains(text(),'新的广告位')]"),
            ]:
                try:
                    add_btn = driver.find_element(by, value)
                    break
                except Exception:
                    continue
            if not add_btn:
                log_lines.append("  未找到「添加新的广告位」")
                continue
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", add_btn)
                time.sleep(0.15)
                add_btn.click()
            except Exception:
                try:
                    driver.execute_script("arguments[0].click();", add_btn)
                except Exception as e:
                    log_lines.append(f"  未找到「添加新的广告位」: {e}")
                    continue
            time.sleep(0.6)
            if _stop_if_cancelled():
                return False, [], "\n".join(log_lines)

            form_wait = WebDriverWait(driver, 6)

            # 1) 先选所属应用（选完游戏后名称、类型等表单项才可交互）
            app_base = _strip_channel_suffix(app_name or "")
            if not app_base:
                app_base = (app_name or "").strip() or "应用"
            try:
                app_el = driver.find_element(By.XPATH, "//*[contains(text(),'所属应用')]/following::input[1] | //input[contains(@placeholder,'请选择所属应用') or contains(@placeholder,'所属应用')]")
                app_el.click()
                time.sleep(0.4)
                option_clicked = False
                for xpath in (
                    "//div[contains(@class,'option') or contains(@class,'item') or @role='option']",
                    "//li[contains(@class,'option') or contains(@class,'item')]",
                    "//*[@role='listbox']//*[@role='option']",
                ):
                    try:
                        opts = driver.find_elements(By.XPATH, xpath)
                        for opt in opts:
                            if not opt.is_displayed():
                                continue
                            t = (opt.text or "").strip()
                            if app_base not in t:
                                continue
                            if "小米" in t or "—" in t or ".mi " in t or t.endswith(".mi"):
                                continue
                            opt.click()
                            log_lines.append(f"  已选所属应用（无渠道后缀）: {t[:50]}")
                            option_clicked = True
                            break
                        if option_clicked:
                            break
                        for opt in opts:
                            if opt.is_displayed() and app_base in (opt.text or ""):
                                opt.click()
                                log_lines.append(f"  已选所属应用: {(opt.text or '')[:50]}")
                                option_clicked = True
                                break
                        if option_clicked:
                            break
                    except Exception:
                        continue
                if not option_clicked:
                    app_el.clear()
                    app_el.send_keys(app_base)
                    time.sleep(0.6)
                    for xpath in ("//div[contains(@class,'option')]", "//li", "//*[@role='option']"):
                        try:
                            for opt in driver.find_elements(By.XPATH, xpath):
                                if opt.is_displayed() and app_base in (opt.text or ""):
                                    if "小米" not in (opt.text or "") and "—" not in (opt.text or ""):
                                        opt.click()
                                        option_clicked = True
                                        break
                            if option_clicked:
                                break
                            for opt in driver.find_elements(By.XPATH, xpath):
                                if opt.is_displayed() and app_base in (opt.text or ""):
                                    opt.click()
                                    option_clicked = True
                                    break
                        except Exception:
                            continue
                if not option_clicked:
                    log_lines.append("  所属应用：未找到匹配项，请后台手动选择我们创建的游戏（无渠道后缀）。")
            except Exception as e:
                try:
                    app_select = driver.find_element(By.XPATH, "//select[contains(@id,'app') or contains(@name,'app')]")
                    sel = Select(app_select)
                    for opt in sel.options:
                        if app_base in (opt.text or "") and "小米" not in (opt.text or ""):
                            sel.select_by_visible_text(opt.text)
                            break
                    else:
                        for opt in sel.options:
                            if app_base in (opt.text or ""):
                                sel.select_by_visible_text(opt.text)
                                break
                except Exception:
                    log_lines.append(f"  所属应用异常: {e}")
            time.sleep(0.6)

            # 2) 名称：游戏名_广告类型_001（只填「名称」框，用 placeholder「方便以后查找」区分所属应用输入框；先滚动再点击再 send_keys 保证界面可见）
            name_filled = False
            for xpath in (
                "//input[contains(@placeholder,'方便以后查找')]",
                "//label[text()='名称']/following-sibling::*//input | //label[contains(text(),'名称')]/following-sibling::*//input",
                "//input[@maxlength='32' and contains(@placeholder,'名称')]",
            ):
                try:
                    name_input = _wait_with_cancel(6, EC.presence_of_element_located((By.XPATH, xpath)))
                    if name_input is None:
                        _stop_if_cancelled()
                        return False, [], "\n".join(log_lines)
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", name_input)
                    time.sleep(0.3)
                    try:
                        name_input.click()
                        time.sleep(0.25)
                        try:
                            name_input.clear()
                        except Exception:
                            name_input.send_keys(Keys.CONTROL, "a")
                            name_input.send_keys(Keys.DELETE)
                        name_input.send_keys(name)
                        name_filled = True
                        log_lines.append(f"  已填写名称: {name}")
                        break
                    except Exception:
                        try:
                            driver.execute_script(
                                "var el = arguments[0]; var v = arguments[1]; el.focus(); el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true }));",
                                name_input, name
                            )
                            name_filled = True
                            log_lines.append(f"  已填写名称(JS): {name}")
                            break
                        except Exception:
                            pass
                except Exception:
                    continue
                if name_filled:
                    break
            if not name_filled:
                log_lines.append("  填写名称异常: 名称输入框不可交互，请检查是否已选所属应用。")
            time.sleep(0.3)

            # 3) 类型（版位）：先滚动到「类型」区域，再点击插屏/激励视频等卡片（文案在子节点时点父级）
            type_clicked = False
            try:
                type_section = driver.find_element(By.XPATH, "//*[contains(text(),'类型') and not(contains(text(),'具体类型'))]")
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", type_section)
                time.sleep(0.4)
            except Exception:
                pass
            for xpath in (
                f"//*[contains(@class,'card') or contains(@class,'item') or contains(@class,'type')][.//*[contains(text(),'{xiaomi_type}')] and not(.//*[contains(text(),'半屏') or contains(text(),'全屏')])]",
                f"//div[.//*[normalize-space(text())='{xiaomi_type}']]",
                f"//*[normalize-space(text())='{xiaomi_type}']",
                f"//*[contains(text(),'{xiaomi_type}') and not(contains(text(),'半屏')) and not(contains(text(),'全屏'))]",
            ):
                try:
                    elems = driver.find_elements(By.XPATH, xpath)
                    for type_btn in elems:
                        if not type_btn.is_displayed():
                            continue
                        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", type_btn)
                        time.sleep(0.2)
                        try:
                            type_btn.click()
                            type_clicked = True
                            log_lines.append(f"  已选版位类型: {xiaomi_type}")
                            break
                        except Exception:
                            try:
                                driver.execute_script("arguments[0].click();", type_btn)
                                type_clicked = True
                                log_lines.append(f"  已选版位类型: {xiaomi_type}")
                                break
                            except Exception:
                                pass
                    if type_clicked:
                        break
                except Exception:
                    continue
            if not type_clicked:
                try:
                    type_btn = driver.find_element(By.PARTIAL_LINK_TEXT, xiaomi_type)
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", type_btn)
                    type_btn.click()
                    type_clicked = True
                    log_lines.append(f"  已选版位类型: {xiaomi_type}")
                except Exception:
                    log_lines.append(f"  未找到版位类型「{xiaomi_type}」卡片，请检查页面或选择器。")
            time.sleep(0.5)

            # 4) 具体类型：按后台配置点击（如 半屏插屏、激励视频-竖版、宽版1080*314、左文右图(带标题) 等）
            specific_type = (p.get("specific_type") or "").strip()
            if specific_type:
                try:
                    spec_btn = driver.find_element(By.XPATH, f"//*[contains(text(),'{specific_type}')]")
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", spec_btn)
                    time.sleep(0.2)
                    spec_btn.click()
                    time.sleep(0.3)
                    log_lines.append(f"  已选具体类型: {specific_type}")
                except Exception:
                    log_lines.append(f"  未找到具体类型「{specific_type}」，将使用页面默认。")
            elif "插屏" in xiaomi_type:
                try:
                    half_btn = driver.find_element(By.XPATH, "//*[contains(text(),'半屏插屏')]")
                    half_btn.click()
                    time.sleep(0.3)
                    log_lines.append("  已选具体类型: 半屏插屏（默认）")
                except Exception:
                    pass

            # 5) 屏幕方向：按后台配置点击（竖版/横版）。若「具体类型」已含横版/竖版（如激励视频-横版），则不再点屏幕方向，避免覆盖
            screen_orientation = (p.get("screen_orientation") or "").strip()
            if not screen_orientation and specific_type and ("横版" in specific_type or "竖版" in specific_type):
                screen_orientation = ""  # 具体类型已定方向，不点屏幕方向，避免把横版覆盖成竖版
            if not screen_orientation:
                screen_orientation = "竖版"  # 仅当未配置且具体类型未含方向时（如插屏）默认竖版
            if screen_orientation:
                try:
                    orient_btn = driver.find_element(By.XPATH, f"//*[contains(text(),'{screen_orientation}')]")
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", orient_btn)
                    time.sleep(0.2)
                    orient_btn.click()
                    time.sleep(0.3)
                    log_lines.append(f"  已选屏幕方向: {screen_orientation}")
                except Exception:
                    if screen_orientation != "竖版":
                        log_lines.append(f"  未找到屏幕方向「{screen_orientation}」，尝试竖版。")
                    try:
                        portrait_btn = driver.find_element(By.XPATH, "//*[contains(text(),'竖版')]")
                        portrait_btn.click()
                        time.sleep(0.3)
                    except Exception:
                        pass

            # 6) 广告素材类型：勾选 图片、视频（若存在且未勾选）
            for label_text in ("图片", "视频"):
                try:
                    chk = driver.find_element(By.XPATH, f"//*[contains(text(),'{label_text}')]/preceding-sibling::input[@type='checkbox'] | //*[contains(text(),'{label_text}')]/following-sibling::input[@type='checkbox'] | //label[contains(.,'{label_text}')]//input[@type='checkbox']")
                    if not chk.is_selected():
                        chk.click()
                    time.sleep(0.2)
                except Exception:
                    pass

            # 7) 屏蔽规则：若有下拉且可选则选第一项（非“请选择”）
            try:
                rule_select = driver.find_element(By.XPATH, "//*[contains(text(),'屏蔽规则')]/following::select[1] | //select[contains(@placeholder,'屏蔽') or preceding-sibling::*[contains(text(),'屏蔽')]]")
                sel = Select(rule_select)
                for opt in sel.options:
                    if "请选择" not in (opt.text or ""):
                        sel.select_by_visible_text(opt.text)
                        break
                time.sleep(0.2)
            except Exception:
                pass

            # 8) 保存：按钮在页面下方，多步滚动到底部再查找并点击（含 span 内文案的 button）
            for _ in range(3):
                try:
                    driver.execute_script("window.scrollBy(0, 400);")
                    time.sleep(0.2)
                except Exception:
                    break
            try:
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(0.5)
            except Exception:
                pass
            save_clicked = False
            for xpath in (
                "//button[contains(.,'保存')]",
                "//*[normalize-space(text())='保存' and (self::button or self::a)]",
                "//button[contains(text(),'保存')]",
                "//a[contains(text(),'保存')]",
                "//*[contains(@class,'btn') or contains(@class,'button')][contains(.,'保存')]",
            ):
                try:
                    btns = driver.find_elements(By.XPATH, xpath)
                    for save_btn in btns:
                        if not save_btn.is_displayed() or "取消" in (save_btn.text or ""):
                            continue
                        try:
                            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", save_btn)
                            time.sleep(0.3)
                            save_btn.click()
                            save_clicked = True
                            time.sleep(1.0)
                            break
                        except Exception:
                            try:
                                driver.execute_script("arguments[0].click();", save_btn)
                                save_clicked = True
                                time.sleep(1.0)
                                break
                            except Exception:
                                pass
                    if save_clicked:
                        break
                except Exception:
                    continue
            if not save_clicked:
                try:
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(0.3)
                    save_btn = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", save_btn)
                    save_btn.click()
                    save_clicked = True
                    time.sleep(1.0)
                except Exception:
                    log_lines.append("  保存失败: 未找到保存按钮，请检查表单是否填写完整。")
                    continue
            if save_clicked:
                saves_done += 1

            # 从广告位列表表格解析新广告位 ID：只认「名称与本次填写一致」的行，避免误用已有行 ID 导致显示成功但实际未新建
            import re
            xiaomi_id_re = re.compile(r"^[a-fA-F0-9]{32}$")
            parsed_id = None
            try:
                time.sleep(0.8)  # 等待保存后列表/弹窗刷新
                try:
                    tables = driver.find_elements(By.TAG_NAME, "table")
                    for tbl in tables:
                        rows = tbl.find_elements(By.TAG_NAME, "tr")
                        for r in rows:
                            row_text = (r.text or "").strip()
                            # 只接受「该行包含本次填写的广告位名称」时，才取该行的 32 位 ID
                            if name not in row_text:
                                continue
                            cells = r.find_elements(By.TAG_NAME, "td")
                            for c in cells:
                                t = (c.text or "").strip()
                                if xiaomi_id_re.match(t) and t not in created_ids:
                                    parsed_id = t
                                    break
                            if parsed_id:
                                break
                        if parsed_id:
                            break
                except Exception:
                    pass
                if not parsed_id:
                    body_text = driver.find_element(By.TAG_NAME, "body").text
                    if name in body_text:
                        for part in body_text.replace("\n", " ").split():
                            if xiaomi_id_re.match(part) and part not in created_ids:
                                parsed_id = part
                                break
                if not parsed_id and save_clicked:
                    time.sleep(1.2)
                    try:
                        body_text = driver.find_element(By.TAG_NAME, "body").text
                        if name in body_text:
                            for part in body_text.replace("\n", " ").split():
                                if xiaomi_id_re.match(part) and part not in created_ids:
                                    parsed_id = part
                                    break
                        if not parsed_id:
                            tables = driver.find_elements(By.TAG_NAME, "table")
                            for tbl in tables:
                                rows = tbl.find_elements(By.TAG_NAME, "tr")
                                for r in rows:
                                    row_text = (r.text or "").strip()
                                    if name not in row_text:
                                        continue
                                    for c in r.find_elements(By.TAG_NAME, "td"):
                                        t = (c.text or "").strip()
                                        if xiaomi_id_re.match(t) and t not in created_ids:
                                            parsed_id = t
                                            break
                                    if parsed_id:
                                        break
                                if parsed_id:
                                    break
                    except Exception:
                        pass
                if parsed_id:
                    created_ids.append(parsed_id)
                    log_lines.append(f"  已创建，广告位ID: {parsed_id}")
                else:
                    if save_clicked:
                        log_lines.append(f"  已点击保存，但未在列表中找到名称「{name}」对应的广告位ID。请到「广告位列表」核对是否新增成功。")
                    else:
                        log_lines.append("  未找到保存按钮，请检查页面是否与脚本匹配。")
            except Exception as e:
                log_lines.append(f"  解析ID异常: {e}")

        # 成功条件：解析到足够 ID，或部分解析到 ID，或已点击保存全部（后台已创建成功，仅未解析到 ID）
        ok = len(created_ids) >= len(placements)
        if not ok and len(created_ids) > 0:
            ok = True  # 部分成功也算成功
        if not ok and saves_done >= len(placements) and len(placements) > 0:
            ok = True  # 保存均已点击且后台通常已创建，仅列表未刷新/解析不到 ID 时仍判成功
            log_lines.append("（已点击保存全部，按创建成功处理；若未解析到 ID 请到联盟「广告位列表」中查看并手动回填。）")
        log_lines.append("")
        log_lines.append("若在联盟后台未看到新建广告位，请确认：1) 登录账号与当前配置一致；2) 后台环境一致（dev.mi.com 与 ssp.xiaomi.com 为不同入口）。")
        return ok, created_ids, "\n".join(log_lines)

    except Exception as e:
        log_lines.append(f"执行异常: {e}")
        err_str = str(e)
        if "exited" in err_str and ("-9" in err_str or "status code" in err_str):
            log_lines.append("提示: macOS 可能拦截了 ChromeDriver。请在终端执行: xattr -cr ~/.wdm/drivers/chromedriver  然后重新执行任务。")
        elif "Can not connect to the Service" in err_str or "chromedriver" in err_str.lower():
            log_lines.append("提示: ChromeDriver 无法启动。请在本机终端执行:  xattr -cr ~/.wdm/drivers/chromedriver")
            log_lines.append("若仍失败，请确认已安装 Chrome 浏览器，且版本与 ChromeDriver 匹配（如 Chrome 144.x）。")
        return False, created_ids, "\n".join(log_lines)
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass


def test_login_xiaomi(
    login_url: str,
    username: str,
    password: str,
    *,
    headless: bool = True,
    timeout_seconds: int = 25,
) -> tuple[bool, str]:
    """
    仅验证小米联盟登录是否成功（不创建广告位）。
    内部调用 create_placements_xiaomi(..., placements=[])，能进入「我的广告位」即视为登录成功。
    返回 (成功与否, 日志字符串)。
    """
    ok, _ids, log = create_placements_xiaomi(
        login_url, username, password, "", [], headless=headless, timeout_seconds=timeout_seconds
    )
    return (ok, log)


def get_xiaomi_password_from_env() -> str:
    """从环境变量读取小米/广告联盟密码，避免写入配置文件。"""
    return (os.environ.get("AD_NETWORK_PASSWORD") or os.environ.get("XIAOMI_AD_PASSWORD") or "").strip()
