from __future__ import annotations

from app.db.database import query_one
from app.services import ticket_service
from app.utils import logger, now_iso

DEMO_TICKETS = [
    {
        "title": "财务部打印机无法连接",
        "description": "财务部 3 楼打印机显示脱机，重启后仍然无法连接，影响报销单据打印。",
        "category": "信息技术",
        "priority": "high",
        "requester": "demo-user",
        "status": "pending_approval",
    },
    {
        "title": "VPN 频繁掉线影响远程办公",
        "description": "在家办公时 VPN 每 10 分钟掉线一次，重连后仍不稳定，希望排查账号或网络策略。",
        "category": "信息技术",
        "priority": "medium",
        "requester": "demo-user",
        "status": "resolved",
    },
    {
        "title": "差旅报销发票抬头错误",
        "description": "9 月北京出差的高铁发票抬头写成了个人，需要了解换开流程并补充报销。",
        "category": "财务",
        "priority": "medium",
        "requester": "张伟",
        "status": "processing",
    },
    {
        "title": "新员工门禁权限申请",
        "description": "新入职同事需要开通 5 楼研发区门禁权限，工牌已领取但暂无法刷卡。",
        "category": "行政",
        "priority": "low",
        "requester": "李娜",
        "status": "resolved",
    },
    {
        "title": "采购 27 寸显示器两台",
        "description": "研发组需要采购两台 27 寸 4K 显示器用于前端适配测试，预算 4000 元以内。",
        "category": "采购",
        "priority": "medium",
        "requester": "王强",
        "status": "pending_approval",
    },
    {
        "title": "社保缴纳基数咨询与更正",
        "description": "发现本年度社保缴纳基数与工资条不一致，希望 HR 协助核对并更正。",
        "category": "人力资源",
        "priority": "medium",
        "requester": "陈静",
        "status": "closed",
    },
    {
        "title": "会议室投影仪无信号",
        "description": "8 楼大会议室投影仪无法识别 HDMI 信号，下午有客户来访需要支持。",
        "category": "行政",
        "priority": "high",
        "requester": "赵磊",
        "status": "rejected",
    },
]


def seed_demo_data() -> int:
    existing = query_one("SELECT COUNT(*) AS c FROM tickets")
    if existing and int(existing["c"]) > 0:
        return 0
    created = 0
    for item in DEMO_TICKETS:
        try:
            ticket = ticket_service.create_ticket(
                title=item["title"],
                description=item["description"],
                category=item["category"],
                priority=item["priority"],
                requester=item["requester"],
            )
            created += 1
            status = item["status"]
            if status == "pending_approval":
                continue
            if status == "rejected":
                ticket_service.approve_ticket(ticket["code"], "reject", "demo-approver", "信息不足，请联系提单人补充现场照片")
                continue
            ticket_service.approve_ticket(ticket["code"], "approve", "demo-approver", "审批通过，请按 SLA 处理")
            if status in ("processing", "resolved", "closed"):
                ticket_service.update_status(ticket["code"], "processing", "service-desk", "已接单处理")
            if status in ("resolved", "closed"):
                ticket_service.update_status(ticket["code"], "resolved", "service-desk", "问题已解决并回访")
            if status == "closed":
                ticket_service.update_status(ticket["code"], "closed", "service-desk", "工单关闭")
        except Exception as exc:  # noqa: BLE001
            logger.warning("演示工单创建失败: %s", exc)
    logger.info("已生成 %s 张演示工单（%s）", created, now_iso())
    return created
