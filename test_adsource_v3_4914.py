#!/usr/bin/env python3
"""自测：TopOn v3/units 返回 4914（unit unique repeated）时视为回填成功。"""
import json
import sys
import os
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ad_id_auto import create_adsource_topon_v3


def test_4914_treated_as_success():
    # 模拟 TopOn 返回 HTTP 200 + errs: [{"Code": 4914, "Msg": "the unit unique is repeated"}]
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = json.dumps({
        "errs": [{"Code": 4914, "Msg": "the unit unique is repeated"}]
    }, ensure_ascii=False)
    mock_resp.json.return_value = json.loads(mock_resp.text)

    with patch("ad_id_auto.requests.post", return_value=mock_resp):
        ok, log, adsource_id = create_adsource_topon_v3(
            "https://api.toponad.net",
            "test_key",
            "test_secret",
            "test_placement_id",
            "小米_12345678",
            123,
            {"app_id": "a", "app_name": "b", "unit_id": "a" * 32},
        )
    assert ok is True, f"应视为成功，got ok={ok}, log={log}"
    assert "已存在" in log or "回填成功" in log, f"日志应包含已存在/回填成功，got: {log}"
    assert adsource_id is None
    print("test_4914_treated_as_success: OK")


def test_normal_error_still_fails():
    # 其他错误码仍为失败
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = json.dumps({
        "errs": [{"Code": 5000, "Msg": "other error"}]
    }, ensure_ascii=False)
    mock_resp.json.return_value = json.loads(mock_resp.text)

    with patch("ad_id_auto.requests.post", return_value=mock_resp):
        ok, log, adsource_id = create_adsource_topon_v3(
            "https://api.toponad.net", "k", "s", "pid", "n", 1, {"unit_id": "u"},
        )
    assert ok is False
    assert adsource_id is None
    print("test_normal_error_still_fails: OK")


if __name__ == "__main__":
    test_4914_treated_as_success()
    test_normal_error_still_fails()
    print("All tests passed.")
