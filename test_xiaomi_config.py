#!/usr/bin/env python3
"""用当前 workflow_agent_data.json 校验：任务执行时能否读到小米账号密码"""
import json
import os

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "workflow_agent_data.json")

def main():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    settings = data.get("settings") or {}
    channels = settings.get("adnetwork_channels") or {}
    xiaomi_cfg = channels.get("xiaomi") or {}
    accounts = xiaomi_cfg.get("accounts") or []
    ad_url = (xiaomi_cfg.get("login_url") or settings.get("adnetwork_url") or "").strip()
    ad_user = (accounts[0].get("username") or "").strip() if accounts else (settings.get("adnetwork_username") or "").strip()
    ad_pwd = (accounts[0].get("password") or "").strip() if accounts else ""

    print("从 workflow_agent_data.json 读取:")
    print("  login_url:", ad_url or "(空)")
    print("  username:", ad_user or "(空)")
    print("  password:", "***" if ad_pwd else "(空)")
    print()
    if ad_url and ad_user and ad_pwd:
        print("结论: 条件满足，应会调用小米广告联盟。若仍提示未调用，请重启后端再执行新任务。")
    else:
        print("结论: 缺少一项或多项，不会调用小米广告联盟。请检查配置并保存。")

if __name__ == "__main__":
    main()
