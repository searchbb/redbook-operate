#!/usr/bin/env python3
"""scripts/ 手机号环境变量与敏感信息测试（Issue #75 / #107）"""
import os
import subprocess
import sys

SCRIPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts")
SEND_CODE = os.path.join(SCRIPTS_DIR, "send_code.py")
SEND_SMS = os.path.join(SCRIPTS_DIR, "send_sms.py")
SEND_SMS_V2 = os.path.join(SCRIPTS_DIR, "send_sms_v2.py")
RAW_PHONE = "198" + "9883" + "4315"  # 拼接构造，避免完整字面量入库

ALL_SCRIPTS = sorted(
    os.path.join(root, name)
    for root, _dirs, files in os.walk(SCRIPTS_DIR)
    for name in files
    if name.endswith(".py")
)


def _run_without_phone(script):
    env = {k: v for k, v in os.environ.items() if k != "XHS_PHONE"}
    return subprocess.run(
        [sys.executable, script],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


class TestPhoneEnvMissing:
    def test_send_code_exits_with_error(self):
        r = _run_without_phone(SEND_CODE)
        assert r.returncode != 0
        assert "XHS_PHONE" in (r.stderr + r.stdout)

    def test_send_sms_exits_with_error(self):
        r = _run_without_phone(SEND_SMS)
        assert r.returncode != 0
        assert "XHS_PHONE" in (r.stderr + r.stdout)

    def test_send_sms_v2_exits_with_error(self):
        r = _run_without_phone(SEND_SMS_V2)
        assert r.returncode != 0
        assert "XHS_PHONE" in (r.stderr + r.stdout)


class TestMaskFormat:
    def test_mask_format_11_digits(self):
        phone = RAW_PHONE
        masked = phone[:3] + "****" + phone[-4:]
        assert masked == "198****4315"

    def test_mask_hides_middle_digits(self):
        masked = RAW_PHONE[:3] + "****" + RAW_PHONE[-4:]
        assert RAW_PHONE[3:7] not in masked
        assert masked[3:7] == "****"


class TestSourceClean:
    def test_no_raw_phone_in_sources(self):
        for script in (SEND_CODE, SEND_SMS, SEND_SMS_V2):
            with open(script, encoding="utf-8") as f:
                assert RAW_PHONE not in f.read(), f"{script} 含原始手机号"

    def test_send_sms_v2_uses_masked_echo(self):
        with open(SEND_SMS_V2, encoding="utf-8") as f:
            src = f.read()
        assert "PHONE[:3]" in src and "PHONE[-4:]" in src

    def test_scripts_read_env_var(self):
        for script in (SEND_CODE, SEND_SMS, SEND_SMS_V2):
            with open(script, encoding="utf-8") as f:
                src = f.read()
            assert 'os.environ.get("XHS_PHONE", "")' in src, f"{script} 未通过环境变量读取手机号"

    def test_no_raw_phone_in_all_scripts(self):
        """全 scripts/（含 archive/）不得出现原始手机号字面量"""
        for script in ALL_SCRIPTS:
            with open(script, encoding="utf-8") as f:
                assert RAW_PHONE not in f.read(), f"{script} 含原始手机号"
