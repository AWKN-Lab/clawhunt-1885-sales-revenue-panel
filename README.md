# clawhunt-1885-sales-revenue-panel

ClawHunt #1885 样品仓（任务编码 S3-DASH-017）：会员空间平台 · 招商与营收面板的聚合接口。

实现 `GET /api/dash/sales-revenue?site_id=&period=` 的聚合计算：线索数、线索 → 参观转化率、参观 → 签约转化率、签约数、签约额（合同首年金额，多年合同按年拆分，单位分）、平均签约周期（线索创建到签约的中位天数）、本期会籍费确认额（分）、季度目标完成度（目标来自 S3-SALES）、招商漏斗六个阶段数量。所有金额以整数分返回，由前端格式化，计算全程使用整数运算。
只用虚构测试数据，不含任何真实个人信息、企业信息与客户名称。

## 口径规则

| 指标 | 口径编码 | 计算 |
|---|---|---|
| 线索 → 参观转化率 | DASH_LEAD_TO_VISIT | 参观数 * 10000 // 线索数（万分比整数，分母 0 返回 0） |
| 参观 → 签约转化率 | DASH_VISIT_TO_SIGN | 签约数 * 10000 // 参观数（万分比整数，分母 0 返回 0） |
| 签约额 | DASH_SIGNED_AMOUNT_FIRST_YEAR | 各签约合同首年金额之和；首年金额 = 合同总金额（分）// 合同年数 |
| 平均签约周期 | DASH_MEDIAN_SIGN_CYCLE | 签约周期（签约日 − 创建日）的中位数；奇数个取中间值，偶数个取中间两数之和整除 2；无签约时为 0 |
| 本期会籍费确认额 | DASH_MEMBERSHIP_FEE | 本期会籍费确认额之和（分） |
| 季度目标完成度 | DASH_TARGET_COMPLETION | 签约额 * 10000 // 季度目标额（分），目标额为 0 返回 0 |
| 招商漏斗 | DASH_FUNNEL | 六个阶段数量：新线索、已联系、预约参观、方案报价、合同、已签约 |

口径编码与业务员工作台的业绩看板共用同一组编码，计算函数在 `src/sales_revenue.py` 的 `CALIBER_REGISTRY` 注册，按编码取数用 `compute_by_caliber(code, site)`。

## 虚构数据集（site-demo / 2026-Q3，手工可算）

10 条线索：新线索 3、已联系 2、预约参观 1、方案报价 2、合同 0、已签约 2；参观 5 条，签约 2 条；签约周期 5 天与 15 天，中位数 (5 + 15) // 2 = 10 天；合同：3 年期总 360000 分首年 120000 分，1 年期总 240000 分，签约额合计 360000 分；会籍费确认额 80000 分；季度目标额 480000 分，完成度 360000 * 10000 // 480000 = 7500 bps。

## 运行与测试

```bash
bash setup.sh
```

一键自测分三步：1/3 pytest；2/3 变异自证；3/3 MANIFEST 核验。
全部通过打印 `SELFTEST: PASS`。首次运行会自动建仓内 `.venv` 并安装 pytest。

也可直接跑：

```bash
python3 -m pytest -q tests/                 # 32 个测试
python3 scripts/mutation_check.py           # 变异自证（3 个变异均须被测试抓住）
```

## 验收结果（本机实测，见 evidence/ 原始日志）

- pytest：32 passed（见 `evidence/pytest-20261127.log`）。
- 变异自证：MUTATION CHECK: PASS，3/3 变异均被对应测试抓住（见 `evidence/mutation-check-20261127.log`）。
- 一键复跑：SELFTEST: PASS（见 `evidence/selftest-setup-sh-20261127.log`）。

验收标准对照：

1. 虚构的 3 年期合同只把首年金额计入本期签约额——`test_first_year_three_year_contract` 通过：3 年期 360000 分只计首年 120000 分；签约额合计 360000 分，后两年 240000 分未计入。
2. 所有金额字段都是整数分——`test_all_amount_fields_are_int_cents` 与 `test_no_float_anywhere_in_response` 通过：签约额、会籍费、季度目标额均为 int，整份响应无浮点数。
3. 虚构数据集上两个转化率与签约周期中位数与手工计算一致——`test_lead_to_visit_rate_hand_computed`（5000 bps）、`test_visit_to_sign_rate_hand_computed`（4000 bps）、`test_median_sign_cycle_hand_computed`（10 天）全部通过。

## 文件说明

- `src/sales_revenue.py`：聚合计算本体（首年金额、万分比转化率、中位签约周期、漏斗计数、口径库注册）。
- `src/api.py`：聚合接口适配层，`handle_sales_revenue()` 返回 `(http_status, envelope)`，使用统一响应信封，与约定接口的映射一致。
- `src/stubs.py`：S3-SALES（季度目标）与 S2-CRM（合同、会籍）的内存桩与虚构数据集。
- `tests/test_sales_revenue.py`：31 个 pytest 测试。
- `scripts/mutation_check.py`：变异自证脚本。
- `MANIFEST`：交付文件 SHA256 清单（不含 MANIFEST 自身与自测输出日志 `evidence/selftest-setup-sh-20261127.log`——后者是自测的输出文件，写入即改变自身哈希，无法列入清单自证）。

## 生产接线（FastAPI）

`handle_sales_revenue()` 是约定接口的纯函数等价实现，生产时挂到 FastAPI 路由即可：

```python
from fastapi import APIRouter, Depends
from src.api import handle_sales_revenue

router = APIRouter()

@router.get("/api/dash/sales-revenue")
def sales_revenue(site_id: str, period: str, actor=Depends(get_current_actor)):
    status, payload = handle_sales_revenue(site_id, period)
    return JSONResponse(status_code=status, content=payload)
```

其中 `load_site_data` / `get_quarterly_target_cents` 替换为 S3-SALES 与 S2-CRM 的真实调用，`get_current_actor` 走统一权限依赖，缓存走 Redis；业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除），金额以「分」存整数，配置与密钥只从环境变量读取。

## 未做项（诚实记录）

- 未接真实 FastAPI / PostgreSQL / Redis：样品用内存模型与纯函数接口层，状态码与信封映射与约定一致，生产接线见上节。
- 未接真实 S3-SALES 与 S2-CRM：用内存桩代替，对接点见 `src/stubs.py`。
- 未做前端与小程序侧：本单范围是聚合接口与口径库计算函数注册。
