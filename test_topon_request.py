#!/usr/bin/env python3
"""
直接调用 TopOn deal_placement 接口并打印完整请求与响应，便于排查。
使用方式：
  export TOPON_KEY="你的Publisher Key"
  export TOPON_APP_ID="你的应用ID"
  python3 test_topon_request.py

若返回 HTTP 600「publisher key is illegal」且提示切换域名：
  请到系统配置中把 Open API 域名在以下两者间切换后重试：
  - https://openapi.toponad.com
  - https://api.toponad.net
若返回 HTTP 601 一般为签名错误，请确认 Key 与鉴权文档一致。
"""
import os
import sys

# 确保能导入项目模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ad_id_auto import (
    BASE_URL,
    build_signature,
    create_placements_on_topon,
    _request_deal_placement,
)
import json

def main():
    key = (os.environ.get("TOPON_KEY") or "").strip() or "fake_key_for_test"
    app_id = (os.environ.get("TOPON_APP_ID") or "").strip() or "fake_app_id"
    base_url = (os.environ.get("TOPON_BASE_URL") or "").strip() or BASE_URL

    placements_payload = [
        {"name": "test_placement_auto", "adformat": "rewarded_video", "remark": "test"}
    ]
    print("=== 请求参数 ===")
    print("BASE_URL:", base_url)
    print("URL:", base_url.rstrip("/") + "/v1/deal_placement")
    print("TOPON_APP_ID:", app_id)
    print("TOPON_KEY:", key[:8] + "..." if len(key) > 8 else key)
    print("placements:", json.dumps(placements_payload, ensure_ascii=False, indent=2))
    print()

    ok, result_list, log = create_placements_on_topon(
        base_url, key, "", app_id, placements_payload
    )
    print("=== TopOn 响应 ===")
    print(log)
    print()
    print("成功:", ok)
    print("返回列表:", result_list)
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
