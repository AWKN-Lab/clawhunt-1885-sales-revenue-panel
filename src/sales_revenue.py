"""招商与营收面板聚合计算（ClawHunt #1885 样品，任务编码 S3-DASH-017）。

对应任务约定的接口：GET /api/dash/sales-revenue?site_id=&period=
返回：线索数、线索 -> 参观转化率、参观 -> 签约转化率、签约数、
签约额（合同首年金额，多年合同按年拆分，单位分）、平均签约周期
（线索创建到签约的中位天数）、本期会籍费确认额（分）、
季度目标完成度（目标来自 S3-SALES）、招商漏斗六个阶段数量。

口径规则（与业务员工作台的业绩看板使用同一组口径编码）：
  - 金额一律以「分」存整数，计算全程使用整数运算，不出现浮点数。
  - 转化率以万分比整数（bps）返回：rate_bps = 分子 * 10000 // 分母，
    分母为 0 时返回 0，前端格式化为百分比。
  - 多年合同按年拆分：首年金额 = 合同总金额（分）// 合同年数；
    只把首年金额计入本期签约额，其余年份不计入。
  - 平均签约周期取中位数：奇数个取中间值，偶数个取中间两数之和整除 2；
    无签约时为 0。
  - 季度目标完成度 = 签约额 * 10000 // 季度目标额（分），目标额为 0 时返回 0。

只用虚构测试数据，不含任何真实个人信息、企业信息与客户名称。
依赖 S3-SALES（季度目标）与 S2-CRM（合同、会籍）的数据此处用
接口桩 / 内存实现，见 stubs.py；真实对接点写在 README。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 招商漏斗六个阶段（固定顺序）。
FUNNEL_STAGES = ("new", "contacted", "visit_booked", "quoted", "contract", "signed")
FUNNEL_STAGE_NAMES = {
    "new": "新线索",
    "contacted": "已联系",
    "visit_booked": "预约参观",
    "quoted": "方案报价",
    "contract": "合同",
    "signed": "已签约",
}

# 口径库编码：与业务员工作台的业绩看板共用同一组编码。
CALIBER_LEAD_TO_VISIT = "DASH_LEAD_TO_VISIT"
CALIBER_VISIT_TO_SIGN = "DASH_VISIT_TO_SIGN"
CALIBER_SIGNED_AMOUNT_FIRST_YEAR = "DASH_SIGNED_AMOUNT_FIRST_YEAR"
CALIBER_MEDIAN_SIGN_CYCLE = "DASH_MEDIAN_SIGN_CYCLE"
CALIBER_MEMBERSHIP_FEE = "DASH_MEMBERSHIP_FEE"
CALIBER_TARGET_COMPLETION = "DASH_TARGET_COMPLETION"
CALIBER_FUNNEL = "DASH_FUNNEL"


@dataclass
class Contract:
    """一份合同：总金额（分）与年数。多年合同按年拆分。"""

    total_cents: int
    years: int

    def __post_init__(self) -> None:
        if not isinstance(self.total_cents, int) or isinstance(self.total_cents, bool):
            raise ValueError("total_cents must be an integer number of cents")
        if not isinstance(self.years, int) or isinstance(self.years, bool) or self.years < 1:
            raise ValueError("years must be a positive integer")


@dataclass
class Lead:
    """一条线索（虚构数据）：阶段、创建日、参观日、签约日、合同。"""

    lead_id: str
    stage: str
    created_day: int  # 期内第几天（相对日序，整数）
    visited_day: int | None = None
    signed_day: int | None = None
    contract: Contract | None = None

    def __post_init__(self) -> None:
        if self.stage not in FUNNEL_STAGES:
            raise ValueError(f"unknown funnel stage: {self.stage}")
        if self.signed_day is not None and self.created_day is None:
            raise ValueError("signed lead must have created_day")


@dataclass
class SiteData:
    """一个场地一期的数据：线索、会籍费确认额、季度目标额（分）。"""

    site_id: str
    period: str
    leads: list[Lead] = field(default_factory=list)
    membership_fee_cents: int = 0
    quarterly_target_cents: int = 0


def first_year_amount_cents(contract: Contract) -> int:
    """多年合同按年拆分，只取首年金额（分，整数除法）。"""
    return contract.total_cents // contract.years


def rate_bps(numerator: int, denominator: int) -> int:
    """转化率（万分比整数）：分子 * 10000 // 分母；分母为 0 返回 0。"""
    if denominator == 0:
        return 0
    return numerator * 10000 // denominator


def median_days(values: list[int]) -> int:
    """中位天数：奇数个取中间值，偶数个取中间两数之和整除 2；空列表返回 0。"""
    if not values:
        return 0
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) // 2


def funnel_counts(leads: list[Lead]) -> dict[str, int]:
    """招商漏斗六个阶段数量。"""
    counts = {stage: 0 for stage in FUNNEL_STAGES}
    for lead in leads:
        counts[lead.stage] += 1
    return counts


def aggregate(site: SiteData) -> dict:
    """聚合一期面板数据。所有金额字段为整数分，转化率为万分比整数。"""
    leads = site.leads
    total_leads = len(leads)
    visited = [lead for lead in leads if lead.visited_day is not None]
    signed = [lead for lead in leads if lead.signed_day is not None]
    signed_amount_cents = sum(
        first_year_amount_cents(lead.contract)
        for lead in signed
        if lead.contract is not None
    )
    cycles = [lead.signed_day - lead.created_day for lead in signed]
    funnel = funnel_counts(leads)
    return {
        "site_id": site.site_id,
        "period": site.period,
        "lead_count": total_leads,
        "lead_to_visit_bps": rate_bps(len(visited), total_leads),
        "visit_to_sign_bps": rate_bps(len(signed), len(visited)),
        "signed_count": len(signed),
        "signed_amount_cents": signed_amount_cents,
        "median_sign_cycle_days": median_days(cycles),
        "membership_fee_cents": site.membership_fee_cents,
        "quarterly_target_cents": site.quarterly_target_cents,
        "target_completion_bps": rate_bps(
            signed_amount_cents, site.quarterly_target_cents
        ),
        "funnel": {FUNNEL_STAGE_NAMES[stage]: funnel[stage] for stage in FUNNEL_STAGES},
    }


# 口径库计算函数注册：编码 -> 计算函数，与业务员工作台共用同一组编码。
CALIBER_REGISTRY = {
    CALIBER_LEAD_TO_VISIT: lambda site: aggregate(site)["lead_to_visit_bps"],
    CALIBER_VISIT_TO_SIGN: lambda site: aggregate(site)["visit_to_sign_bps"],
    CALIBER_SIGNED_AMOUNT_FIRST_YEAR: lambda site: aggregate(site)["signed_amount_cents"],
    CALIBER_MEDIAN_SIGN_CYCLE: lambda site: aggregate(site)["median_sign_cycle_days"],
    CALIBER_MEMBERSHIP_FEE: lambda site: aggregate(site)["membership_fee_cents"],
    CALIBER_TARGET_COMPLETION: lambda site: aggregate(site)["target_completion_bps"],
    CALIBER_FUNNEL: lambda site: aggregate(site)["funnel"],
}


def compute_by_caliber(code: str, site: SiteData):
    """按口径库编码取数；未知编码抛 KeyError。"""
    return CALIBER_REGISTRY[code](site)
