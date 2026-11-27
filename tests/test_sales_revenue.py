"""招商与营收面板聚合接口测试（ClawHunt #1885，任务编码 S3-DASH-017）。

虚构数据集（site-demo / 2026-Q3，见 src/stubs.py）手工计算：
  线索 10 条；参观 5 条；签约 2 条；
  线索 -> 参观转化率 5 * 10000 // 10 = 5000 bps；
  参观 -> 签约转化率 2 * 10000 // 5 = 4000 bps；
  签约周期 5 天与 15 天，中位数 (5 + 15) // 2 = 10 天；
  签约额：3 年期 360000 分首年 120000 分 + 1 年期 240000 分 = 360000 分；
  会籍费确认额 80000 分；季度目标 480000 分，完成度 7500 bps；
  漏斗：新线索 3、已联系 2、预约参观 1、方案报价 2、合同 0、已签约 2。
只用虚构测试数据。
"""

from __future__ import annotations

from src.api import handle_sales_revenue
from src.sales_revenue import (
    CALIBER_FUNNEL,
    CALIBER_LEAD_TO_VISIT,
    CALIBER_MEDIAN_SIGN_CYCLE,
    CALIBER_MEMBERSHIP_FEE,
    CALIBER_REGISTRY,
    CALIBER_SIGNED_AMOUNT_FIRST_YEAR,
    CALIBER_TARGET_COMPLETION,
    CALIBER_VISIT_TO_SIGN,
    Contract,
    Lead,
    SiteData,
    aggregate,
    compute_by_caliber,
    first_year_amount_cents,
    funnel_counts,
    median_days,
    rate_bps,
)
from src.stubs import DEMO_PERIOD, DEMO_SITE_ID, demo_site_data


def demo():
    return demo_site_data()


# --- AC1：虚构的 3 年期合同只把首年金额计入本期签约额 ---

def test_first_year_three_year_contract():
    assert first_year_amount_cents(Contract(total_cents=360000, years=3)) == 120000


def test_first_year_three_year_contract_not_total():
    assert first_year_amount_cents(Contract(total_cents=360000, years=3)) != 360000


def test_first_year_two_year_contract():
    assert first_year_amount_cents(Contract(total_cents=200000, years=2)) == 100000


def test_first_year_one_year_contract_full():
    assert first_year_amount_cents(Contract(total_cents=240000, years=1)) == 240000


def test_signed_amount_sums_first_year_only():
    assert aggregate(demo())["signed_amount_cents"] == 360000


def test_signed_amount_excludes_later_years():
    # 两份合同总额 600000 分，首年合计 360000 分：后两年 240000 分未计入。
    total = 360000 + 240000
    assert aggregate(demo())["signed_amount_cents"] == total - 240000


# --- AC2：所有金额字段都是整数分（Schema 测试） ---

AMOUNT_FIELDS = (
    "signed_amount_cents",
    "membership_fee_cents",
    "quarterly_target_cents",
)


def test_all_amount_fields_are_int_cents():
    data = aggregate(demo())
    for name in AMOUNT_FIELDS:
        assert type(data[name]) is int, f"{name} is not int: {data[name]!r}"


def test_no_float_anywhere_in_response():
    def walk(value):
        assert type(value) is not float, f"float found: {value!r}"
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    _, body = handle_sales_revenue(DEMO_SITE_ID, DEMO_PERIOD)
    walk(body["data"])


def test_rate_and_cycle_fields_are_int():
    data = aggregate(demo())
    for name in ("lead_to_visit_bps", "visit_to_sign_bps",
                 "target_completion_bps", "median_sign_cycle_days",
                 "lead_count", "signed_count"):
        assert type(data[name]) is int, f"{name} is not int"


def test_schema_amount_values():
    data = aggregate(demo())
    assert data["signed_amount_cents"] == 360000
    assert data["membership_fee_cents"] == 80000
    assert data["quarterly_target_cents"] == 480000


# --- AC3：虚构数据集上两个转化率与签约周期中位数与手工计算一致 ---

def test_lead_to_visit_rate_hand_computed():
    assert aggregate(demo())["lead_to_visit_bps"] == 5000


def test_visit_to_sign_rate_hand_computed():
    assert aggregate(demo())["visit_to_sign_bps"] == 4000


def test_median_sign_cycle_hand_computed():
    assert aggregate(demo())["median_sign_cycle_days"] == 10


def test_median_odd_count():
    assert median_days([3, 7, 20]) == 7


def test_median_even_count_average_of_middle_two():
    assert median_days([7, 13]) == 10


def test_median_empty_is_zero():
    assert median_days([]) == 0


def test_rate_zero_denominator_is_zero():
    assert rate_bps(3, 0) == 0


# --- 漏斗、会籍费、目标完成度 ---

def test_funnel_counts():
    assert aggregate(demo())["funnel"] == {
        "新线索": 3, "已联系": 2, "预约参观": 1,
        "方案报价": 2, "合同": 0, "已签约": 2,
    }


def test_funnel_total_equals_lead_count():
    data = aggregate(demo())
    assert sum(data["funnel"].values()) == data["lead_count"] == 10


def test_membership_fee_sum():
    assert aggregate(demo())["membership_fee_cents"] == 80000


def test_target_completion_hand_computed():
    assert aggregate(demo())["target_completion_bps"] == 7500


def test_target_zero_completion_zero():
    site = SiteData(site_id="x", period="p", leads=[], quarterly_target_cents=0)
    assert aggregate(site)["target_completion_bps"] == 0


# --- 接口层：信封、参数校验、空数据 ---

def test_envelope_shape():
    status, body = handle_sales_revenue(DEMO_SITE_ID, DEMO_PERIOD)
    assert status == 200
    assert body["code"] == 0
    assert body["message"] == "ok"
    assert body["data"]["site_id"] == DEMO_SITE_ID
    assert body["data"]["period"] == DEMO_PERIOD


def test_missing_site_id_returns_400():
    status, body = handle_sales_revenue(None, DEMO_PERIOD)
    assert status == 400
    assert body["error_code"] == "DASH_SALES_REVENUE_MISSING_PARAM"


def test_missing_period_returns_400():
    status, body = handle_sales_revenue(DEMO_SITE_ID, "")
    assert status == 400
    assert body["error_code"] == "DASH_SALES_REVENUE_MISSING_PARAM"


def test_unknown_site_returns_404():
    status, body = handle_sales_revenue("site-nope", DEMO_PERIOD)
    assert status == 404
    assert body["error_code"] == "DASH_SALES_REVENUE_SITE_NOT_FOUND"


def test_empty_site_zero_rates():
    site = SiteData(site_id="empty", period="p", leads=[],
                    membership_fee_cents=0, quarterly_target_cents=100000)
    data = aggregate(site)
    assert data["lead_count"] == 0
    assert data["lead_to_visit_bps"] == 0
    assert data["visit_to_sign_bps"] == 0
    assert data["signed_count"] == 0
    assert data["signed_amount_cents"] == 0
    assert data["median_sign_cycle_days"] == 0
    assert data["target_completion_bps"] == 0
    assert sum(data["funnel"].values()) == 0


def test_leads_without_visit_zero_visit_rate():
    site = SiteData(site_id="x", period="p",
                    leads=[Lead("A", "new", created_day=1),
                           Lead("B", "contacted", created_day=2)])
    data = aggregate(site)
    assert data["lead_to_visit_bps"] == 0
    assert data["visit_to_sign_bps"] == 0


# --- 口径库注册与校验 ---

def test_caliber_registry_covers_all_codes():
    assert set(CALIBER_REGISTRY) == {
        CALIBER_LEAD_TO_VISIT, CALIBER_VISIT_TO_SIGN,
        CALIBER_SIGNED_AMOUNT_FIRST_YEAR, CALIBER_MEDIAN_SIGN_CYCLE,
        CALIBER_MEMBERSHIP_FEE, CALIBER_TARGET_COMPLETION, CALIBER_FUNNEL,
    }


def test_compute_by_caliber_matches_aggregate():
    site = demo()
    assert compute_by_caliber(CALIBER_LEAD_TO_VISIT, site) == 5000
    assert compute_by_caliber(CALIBER_VISIT_TO_SIGN, site) == 4000
    assert compute_by_caliber(CALIBER_SIGNED_AMOUNT_FIRST_YEAR, site) == 360000
    assert compute_by_caliber(CALIBER_MEDIAN_SIGN_CYCLE, site) == 10
    assert compute_by_caliber(CALIBER_MEMBERSHIP_FEE, site) == 80000
    assert compute_by_caliber(CALIBER_TARGET_COMPLETION, site) == 7500
    assert compute_by_caliber(CALIBER_FUNNEL, site)["已签约"] == 2


def test_invalid_contract_years_raises():
    try:
        Contract(total_cents=100000, years=0)
    except ValueError:
        return
    raise AssertionError("years=0 did not raise ValueError")


def test_median_even_count_mean_differs():
    # [1, 2, 3, 100] 中位数 (2 + 3) // 2 = 2，均值 106 // 4 = 26：两者不同。
    assert median_days([1, 2, 3, 100]) == 2
