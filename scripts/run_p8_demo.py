"""Produce fresh, reviewable reports without making a model request."""

import argparse
import html
import socket
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

import httpx
from playwright.sync_api import sync_playwright

from acceptance_fixture.case_files import check_archive, load_json, save_json
from acceptance_fixture.case_runner import run_case
from acceptance_fixture.cli import port_number

CASES = (
    ("正常新建", "DEV-01", False, "full", "PASS"),
    ("提示成功但没有保存", "DEV-01", True, "full", "FAIL"),
    ("总数正确但有重复和遗漏", "DEV-06", True, "full", "FAIL"),
    ("填完表单但没有提交", "DEV-01", False, "partial", "INCONCLUSIVE"),
)
LABELS = {"PASS": "通过", "FAIL": "发现问题", "INCONCLUSIVE": "无法判断"}


@contextmanager
def fixture(port, batch):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as error:
            raise RuntimeError(f"演示站端口 {port} 无法绑定。请换一个空闲端口。") from error
    command = [sys.executable, "-m", "acceptance_fixture.cli", "serve", "--port", str(port)]
    with (batch / "fixture.log").open("xb") as log, subprocess.Popen(
        command, stdout=log, stderr=subprocess.STDOUT,
    ) as process:
        try:
            deadline = monotonic() + 15
            with httpx.Client(trust_env=False, timeout=1) as client:
                while process.poll() is None and monotonic() < deadline:
                    try:
                        response = client.get(f"http://127.0.0.1:{port}/healthz")
                        if response.is_success and response.json() == {"status": "ok"}:
                            break
                    except (httpx.TransportError, ValueError):
                        pass
                    sleep(0.25)
                else:
                    raise RuntimeError("演示站没有就绪。请查看 fixture.log。")
            if process.poll() is not None:
                raise RuntimeError("演示站已退出。请查看 fixture.log。")
            yield
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def write_index(batch, cases):
    rows = "\n".join(
        f'<li><a href="{html.escape(case["report"])}">{html.escape(case["name"])}</a>'
        f' · {html.escape(LABELS[case["verdict"]])}</li>'
        for case in cases
    )
    document = f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>网页自动验收演示</title>
<style>
body {{font: 17px/1.7 system-ui, sans-serif; color: #203330; margin: 48px auto; max-width: 720px; padding: 0 20px}}
li {{padding: 6px 0}} a {{color: #225f57}}
</style>
<h1>网页自动验收演示</h1>
<p>打开任意报告查看实际操作、逐项结论和原始证据。</p>
<ul>{rows}</ul>
</html>
"""
    (batch / "index.html").write_text(document, encoding="utf-8")


def run(batch: Path, port: int):
    cases = []
    output = batch / "cases"
    with fixture(port, batch), sync_playwright() as playwright, playwright.chromium.launch() as browser:
        chromium = browser.version
        for name, case_id, fault, exercise, expected in CASES:
            folder, result = run_case(browser, port, case_id, output=output, fault=fault, exercise=exercise)
            cases.append({"name": name, "case_id": case_id, "run_id": folder.name, "verdict": result["verdict"],
                          "expected": expected, "reason": result["reason"], "report": f"cases/{folder.name}/report.html"})
            save_json(batch / "demo.json", {"chromium": chromium, "cases": cases})
    for case in cases:
        folder = output / case["run_id"]
        result = check_archive(folder)
        if result != load_json(folder / "result.json") or result["verdict"] != case["expected"]:
            raise RuntimeError(f"{case['name']}的复核未达到预期。请查看 {folder}。")
    write_index(batch, cases)
    for case in cases:
        print(f"{case['name']} · {LABELS[case['verdict']]}")
    print(batch / "index.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--port", type=port_number, required=True)
    args = parser.parse_args()
    run(args.batch, args.port)


if __name__ == "__main__":
    main()
