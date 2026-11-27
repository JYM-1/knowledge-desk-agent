from __future__ import annotations

import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(".recording/web")
OUT.mkdir(parents=True, exist_ok=True)

OVERLAY = r"""
() => {
  if (document.querySelector('#demo-caption')) return;
  const style = document.createElement('style');
  style.textContent = `
    #demo-caption {
      position: fixed; left: 50%; bottom: 118px; transform: translateX(-50%) translateY(8px);
      max-width: 760px; padding: 9px 16px 9px 10px; border: 1px solid rgba(105,177,255,.45);
      border-radius: 6px; background: rgba(9, 17, 31, .92); color: #e2e8f0;
      font: 13px/1.5 "Microsoft YaHei", sans-serif; z-index: 99999; opacity: 0;
      pointer-events: none; transition: opacity .18s ease, transform .18s ease;
      box-shadow: 0 12px 32px rgba(0,0,0,.35); white-space: nowrap;
    }
    #demo-caption.show { opacity: 1; transform: translateX(-50%) translateY(0); }
    #demo-caption span {
      display: inline-block; margin-right: 10px; padding: 1px 6px; border-radius: 3px;
      color: #0b1120; background: #69b1ff; font-family: Consolas, monospace; font-size: 11px;
    }
    #demo-cursor {
      position: fixed; left: 0; top: 0; width: 18px; height: 18px; border-radius: 50%;
      border: 2px solid #69b1ff; background: rgba(22, 93, 255, .25);
      box-shadow: 0 0 0 4px rgba(22, 93, 255, .12); z-index: 100000;
      pointer-events: none; transition: transform .32s cubic-bezier(.2,.8,.2,1);
    }
    #demo-cursor.click { animation: demo-click .3s ease-out; }
    @keyframes demo-click {
      0% { box-shadow: 0 0 0 4px rgba(22,93,255,.2); }
      60% { box-shadow: 0 0 0 16px rgba(22,93,255,.08); }
      100% { box-shadow: 0 0 0 4px rgba(22,93,255,.12); }
    }
  `;
  document.head.appendChild(style);
  const caption = document.createElement('div');
  caption.id = 'demo-caption';
  document.body.appendChild(caption);
  const cursor = document.createElement('div');
  cursor.id = 'demo-cursor';
  cursor.style.transform = 'translate(20px, 20px)';
  document.body.appendChild(cursor);
}
"""


def run() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            record_video_dir=str(OUT),
            record_video_size={"width": 1440, "height": 900},
        )
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(1000)
        page.evaluate(OVERLAY)

        def caption(step: str, text: str, wait: int = 700) -> None:
            page.evaluate(
                "([s, t]) => { const c = document.querySelector('#demo-caption'); c.innerHTML = `<span>${s}</span>${t}`; c.classList.add('show'); }",
                [step, text],
            )
            page.wait_for_timeout(wait)

        def move(selector: str) -> None:
            locator = page.locator(selector).first
            locator.scroll_into_view_if_needed()
            box = locator.bounding_box()
            if not box:
                return
            x = box["x"] + box["width"] / 2
            y = box["y"] + box["height"] / 2
            page.evaluate(
                "([x, y]) => { const c = document.querySelector('#demo-cursor'); c.style.transform = `translate(${x - 9}px, ${y - 9}px)`; }",
                [x, y],
            )
            page.wait_for_timeout(320)

        def click(selector: str, wait: int = 450) -> None:
            move(selector)
            page.locator(selector).first.click()
            page.evaluate(
                "() => { const c = document.querySelector('#demo-cursor'); c.classList.add('click'); setTimeout(() => c.classList.remove('click'), 300); }"
            )
            page.wait_for_timeout(wait)

        def fill(selector: str, value: str) -> None:
            move(selector)
            page.locator(selector).first.click()
            page.locator(selector).first.fill(value)
            page.wait_for_timeout(250)

        def send(text: str) -> None:
            before = page.locator(".message.assistant").count()
            fill("#chat-input", text)
            click("#send-btn")
            page.wait_for_function(
                f"() => document.querySelectorAll('.message.assistant').length > {before}",
                timeout=40000,
            )
            page.wait_for_function(
                "() => !document.querySelector('.typing-row')",
                timeout=40000,
            )
            page.wait_for_timeout(700)

        try:
            caption("01", "Web 端演示：企业知识库智能问答与工单处理 Agent", 1200)

            caption("02", "深色 / 浅色主题切换")
            click(".theme-toggle", 700)
            click(".theme-toggle", 500)

            caption("03", "制度问答：回答必须带知识库原文引用")
            send("年假有多少天？怎么计算？")
            page.locator(".message.assistant").last.evaluate(
                "el => el.scrollIntoView({block: 'start'})"
            )
            page.wait_for_timeout(500)
            caption("04", "点开 [n] 或来源卡片，查看文档、章节、原文与相关度")
            page.locator(".message.assistant").last.locator(".source-card").first.click()
            page.wait_for_timeout(600)
            page.locator(".evidence").evaluate("el => { el.scrollTop = el.scrollHeight; }")
            caption("05", "证据夹：引用依据、工作流节点与终端式处理轨迹", 1500)

            caption("06", "低置信度问题：两次扩展检索后明确拒答，不编造制度")
            send("公司年会有抽奖奖品吗？")
            page.wait_for_timeout(600)

            caption("07", "回答反馈：有帮助 / 需改进")
            page.locator(".message.assistant").last.locator('[data-feedback="1"]').click()
            page.wait_for_timeout(500)

            caption("08", "写操作先暂停：创建工单等待人工确认")
            send("财务部三楼打印机坏了，帮我报修")
            page.wait_for_selector(".pending-card")
            page.locator(".pending-card").last.scroll_into_view_if_needed()
            page.wait_for_timeout(700)
            caption("09", "确认执行后才调用工具；工单进入待审批")
            click('[data-confirm="confirm"]')
            page.wait_for_function("() => document.body.innerText.includes('工单已创建')", timeout=30000)
            page.wait_for_timeout(700)
            code_match = re.search(r"T\d{8}[A-Z0-9]{4}", page.locator("#chat-scroll").inner_text())
            if not code_match:
                raise RuntimeError("未找到创建后的工单号")
            code = code_match.group(0)

            caption("10", "工单调度：审批与状态流转")
            click('[data-view="tickets"]', 900)
            page.wait_for_selector(f'[data-open-ticket="{code}"]')
            click(f'[data-open-ticket="{code}"]', 700)
            caption("11", "审批通过：待审批 → 已通过 → 处理中 → 已解决", 900)
            click('[data-ticket-action="approve"]', 900)
            page.wait_for_timeout(400)
            click(f'[data-open-ticket="{code}"]', 500)
            click('[data-ticket-action="processing"]', 800)
            page.wait_for_timeout(400)
            click(f'[data-open-ticket="{code}"]', 500)
            click('[data-ticket-action="resolved"]', 800)
            page.wait_for_timeout(400)
            click(f'[data-open-ticket="{code}"]', 500)
            click('[data-ticket-action="closed"]', 900)

            caption("12", "新建工单表单：人工提报", 700)
            click("#new-ticket-btn", 700)
            fill('#new-ticket-form input[name="title"]', "测试：会议室投影仪无信号")
            fill(
                '#new-ticket-form textarea[name="description"]',
                "8 楼大会议室投影仪无法识别 HDMI 信号，下午客户来访需要使用。",
            )
            click('button[form="new-ticket-form"]', 1200)
            new_code = page.evaluate(
                "() => { const card = Array.from(document.querySelectorAll('.ticket-card')).find(c => c.innerText.includes('会议室投影仪无信号')); return card ? card.dataset.openTicket : ''; }"
            )
            if new_code:
                click(f'[data-open-ticket="{new_code}"]', 600)
                caption("13", "驳回路径：人工审批可以拦截写操作", 700)
                fill("#ticket-comment", "信息不足，请补充现场照片")
                click('[data-ticket-action="reject"]', 900)

            caption("14", "工单搜索与我的工单筛选", 600)
            fill("#ticket-search", "投影仪")
            page.wait_for_timeout(800)
            page.locator("#ticket-mine").check()
            page.wait_for_timeout(600)
            page.locator("#ticket-mine").uncheck()
            fill("#ticket-search", "")
            page.wait_for_timeout(500)

            caption("15", "知识档案：文本入库、文件上传、检索与重建索引", 700)
            click('[data-view="knowledge"]', 900)
            click("#toggle-text-form", 500)
            fill('#text-doc-form input[name="title"]', "演示用访客登记规范")
            fill('#text-doc-form input[name="category"]', "行政")
            fill(
                '#text-doc-form textarea[name="content"]',
                "## 访客登记\n\n访客需提前 1 个工作日由接待人登记，入楼出示有效证件并领取临时访客卡，离开时归还。",
            )
            click('#text-doc-form button[type="submit"]', 1300)
            page.set_input_files(
                "#file-input",
                {
                    "name": "演示_会议室使用规范.md",
                    "mimeType": "text/markdown",
                    "buffer": "## 会议室使用\n\n会议室需提前在 OA 预订，使用完毕后关闭投影、空调和灯光。".encode("utf-8"),
                },
            )
            page.wait_for_timeout(1800)
            caption("16", "文档列表与检索预览", 600)
            fill("#kb-search-input", "访客登记")
            page.press("#kb-search-input", "Enter")
            page.wait_for_selector("#kb-search-panel:not([hidden])")
            page.wait_for_timeout(900)
            caption("17", "重建索引：重新解析内置制度文档", 600)
            click("#reindex-btn", 2200)
            caption("18", "删除文档：同时清理分块与向量", 600)
            row = page.locator("#doc-tbody tr").filter(has_text="演示用访客登记规范").first
            row.locator("[data-delete-doc]").click()
            page.wait_for_selector(".modal")
            click("[data-confirm-generic]", 1200)

            caption("19", "服务看板：引用覆盖率、意图分布、工单流转", 800)
            click('[data-view="dashboard"]', 1200)
            page.locator("#main").evaluate("el => { el.scrollTop = 420; }")
            page.wait_for_timeout(900)

            caption("20", "深色 / 浅色双主题，工作流与状态色保持一致", 700)
            click(".theme-toggle", 1300)
            click(".theme-toggle", 800)
            caption("21", "演示结束：引用可追溯、写操作可确认、过程可回看", 1400)
        except Exception:
            page.screenshot(path=str(OUT / "error.png"), full_page=True)
            raise
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    run()
