"""聚合接口适配层（ClawHunt #1885 样品）。

对应任务约定的接口：
  GET /api/dash/sales-revenue?site_id=&period=

本样品不用 Web 框架依赖：handle_sales_revenue() 是该接口的纯函数等价实现，
返回 (http_status, body)，使用统一响应信封 {code, message, data}，
状态码与错误码映射与 FastAPI 实现一致；生产接线时把本函数体原样挂到
FastAPI 路由上（见 README 的接线示例）。权限依赖与缓存由生产路由层提供，
本样品在接口层只做参数校验与取数。
"""

from __future__ import annotations

from .sales_revenue import aggregate
from .stubs import load_site_data

ERROR_MISSING_PARAM = "DASH_SALES_REVENUE_MISSING_PARAM"
ERROR_SITE_NOT_FOUND = "DASH_SALES_REVENUE_SITE_NOT_FOUND"


def handle_sales_revenue(site_id: str | None, period: str | None):
    """处理一次聚合查询，返回 (http_status, envelope)。"""
    if not site_id or not period:
        return 400, {
            "code": 400,
            "message": "missing required query param: site_id and period",
            "data": None,
            "error_code": ERROR_MISSING_PARAM,
        }
    site = load_site_data(site_id, period)
    if site is None:
        return 404, {
            "code": 404,
            "message": "site or period not found",
            "data": None,
            "error_code": ERROR_SITE_NOT_FOUND,
        }
    return 200, {"code": 0, "message": "ok", "data": aggregate(site)}
