"""接口桩：S3-SALES（季度目标）与 S2-CRM（合同、会籍）。

样品用内存虚构数据集代替真实依赖；生产时把这里的函数换成
对 S3-SALES / S2-CRM 的真实调用，对接点：
  - get_quarterly_target_cents(site_id, period)：S3-SALES 季度目标额（分）。
  - load_site_data(site_id, period)：S2-CRM 合同与会籍数据。
虚构数据集（site-demo / 2026-Q3，手工可算）：
  10 条线索：新线索 3、已联系 2、预约参观 1、方案报价 2、合同 0、已签约 2；
  参观 5 条（预约参观 1 + 方案报价 2 + 已签约 2），签约 2 条；
  签约周期 5 天与 15 天，中位数 (5 + 15) // 2 = 10 天；
  合同：3 年期总 360000 分 -> 首年 120000 分；
        1 年期总 240000 分 -> 240000 分；签约额合计 360000 分；
  会籍费确认额 45000 + 35000 = 80000 分；
  季度目标额 480000 分，完成度 360000 * 10000 // 480000 = 7500 bps。
只用虚构测试数据，不含任何真实个人信息、企业信息与客户名称。
"""

from __future__ import annotations

from .sales_revenue import Contract, Lead, SiteData

DEMO_SITE_ID = "site-demo"
DEMO_PERIOD = "2026-Q3"
DEMO_QUARTERLY_TARGET_CENTS = 480000


def get_quarterly_target_cents(site_id: str, period: str) -> int:
    """S3-SALES 桩：返回季度目标额（分）。未知场地返回 0。"""
    if site_id == DEMO_SITE_ID and period == DEMO_PERIOD:
        return DEMO_QUARTERLY_TARGET_CENTS
    return 0


def demo_site_data() -> SiteData:
    """虚构数据集：site-demo / 2026-Q3（见模块文档的手工计算）。"""
    leads = [
        Lead("L01", "new", created_day=1),
        Lead("L02", "new", created_day=2),
        Lead("L03", "new", created_day=3),
        Lead("L04", "contacted", created_day=4),
        Lead("L05", "contacted", created_day=5),
        Lead("L06", "visit_booked", created_day=6, visited_day=9),
        Lead("L07", "quoted", created_day=7, visited_day=10),
        Lead("L08", "quoted", created_day=8, visited_day=11),
        Lead(
            "L09", "signed", created_day=10, visited_day=12, signed_day=15,
            contract=Contract(total_cents=360000, years=3),
        ),
        Lead(
            "L10", "signed", created_day=20, visited_day=23, signed_day=35,
            contract=Contract(total_cents=240000, years=1),
        ),
    ]
    return SiteData(
        site_id=DEMO_SITE_ID,
        period=DEMO_PERIOD,
        leads=leads,
        membership_fee_cents=80000,
        quarterly_target_cents=get_quarterly_target_cents(DEMO_SITE_ID, DEMO_PERIOD),
    )


def load_site_data(site_id: str, period: str) -> SiteData | None:
    """S2-CRM 桩：只认虚构演示场地，其余返回 None（接口层映射为 404）。"""
    if site_id == DEMO_SITE_ID and period == DEMO_PERIOD:
        return demo_site_data()
    return None
