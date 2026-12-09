# inventory-optimizer

[![CI](https://github.com/khalealpatel/inventory-optimizer/actions/workflows/ci.yml/badge.svg)](https://github.com/khalealpatel/inventory-optimizer/actions/workflows/ci.yml)

EOQ, safety stock and reorder points per SKU, simulated against a reorder-when-empty habit on 60 real products from a public retail dataset.

**On my portfolio:** [khalealpatel.com/projects/inventory-optimizer](https://khalealpatel.com/projects/inventory-optimizer)

![Stockout weeks before and after, across 60 SKUs](outputs/stockouts_before_after.png)

Ordering only when the shelf is empty causes stockouts and ties up cash in the wrong items. This project sets an order quantity, safety stock and reorder point for each SKU from its own demand history, then replays a year of demand under both policies to show what changes: stockout weeks, fill rate, carrying cost and lost margin.

Same approach I used in supply-chain internship work, run here on public data.

## Quickstart

```bash
git clone https://github.com/khalealpatel/inventory-optimizer.git && cd inventory-optimizer
pip install -r requirements.txt
python main.py
```

Runs offline in a few seconds: the processed 60-SKU CSV is committed. Charts and CSVs go to `outputs/`. Run `pytest` for the tests and `python data/fetch.py` to rebuild the data from the raw download.

## Results

Default settings (`config.toml`): order cost $50, holding 25% of unit cost per year, lead time 2 weeks, 95% service level, seed 2011. This is what `python main.py` prints:

| Measure | Before: reorder when empty | After: ROP + EOQ | Change |
|---|---:|---:|---:|
| Stockout SKU-weeks | 605 | 32 | -573 |
| Fill rate | 79.8% | 99.1% | +19.3 pts |
| Carrying cost / yr | $15,117 | $30,881 | +$15,764 |
| Ordering cost / yr | $30,800 | $19,650 | -$11,150 |
| Lost margin / yr | $135,398 | $6,990 | -$128,408 |
| Total cost / yr | $181,315 | $57,521 | -$123,794 |
| Orders placed | 616 | 393 | -223 |

$15,764 more carrying cost per year buys back $128,408 of lost margin.

**Carrying cost goes up, not down.** With a $50 order cost and unit costs near $1, EOQ lots run about 9.5 weeks of demand and safety stock adds about 2 more. The reorder-when-empty shelf holds less on average only because it sits empty about a fifth of the year. The optimized policy buys fill rate with inventory. A regression test pins this result.

### Service level sensitivity

| Service level | z | Safety stock (units) | Stockout SKU-weeks | Fill rate | Carrying | Ordering | Lost margin | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 90% | 1.29 | 24,075 | 37 | 99.0% | $29,099 | $19,450 | $7,644 | $56,192 |
| 95% | 1.65 | 30,793 | 32 | 99.1% | $30,881 | $19,650 | $6,990 | $57,521 |
| 99% | 2.33 | 43,484 | 22 | 99.4% | $35,006 | $20,100 | $5,363 | $60,468 |

![Annual cost by service level](outputs/service_level_tradeoff.png)

Going from 90% to 99% adds about $5.9k of carrying cost to save about $2.3k of lost margin. On these cost assumptions the lowest total cost is at 90%; 95% is a common default, not the optimum here. A higher margin or a penalty for stockouts beyond lost margin would push the optimum up.

### On-hand inventory, three example SKUs

![On-hand inventory by week for three SKUs](outputs/on_hand_examples.png)

The three highest-ranked SKUs by number of invoices (set in `config.toml`). The orange line hits zero and stays there for a lead time after each reorder; the blue line reorders when it crosses the dashed reorder point. Per-SKU parameters and results for all 60 SKUs are in `outputs/policy_by_sku.csv`.

## Method

For each SKU, from its 52 weeks of demand:

| Piece | Formula |
|---|---|
| Weekly demand mean, std dev | d̄ = mean of the 52 weeks, σ_d = sample standard deviation (n - 1) |
| Annual demand | D = sum of the 52 weeks |
| Holding cost per unit per year | H = holding rate × unit cost |
| Economic order quantity | EOQ = √(2DS / H), rounded up to a whole unit |
| z for the service level | inverse normal, rounded up to two decimals like a printed z table (90% = 1.29, 95% = 1.65, 99% = 2.33) |
| Safety stock | SS = z × σ_d × √L |
| Reorder point | ROP_t = d_t × L + SS, where d_t is that week's forecast |
| Forecast | 8-week moving average of the latest weeks, deseasonalized, times a seasonal index (week-of-year mean over overall mean, from a centered 5-week window) |

S is the order cost and L the lead time in weeks.

**Policies**

- **Before (reorder when empty):** at the end of any week with nothing on hand, order 4 weeks of average demand.
- **After (reorder point):** at the end of any week where on hand plus on order is at or below the reorder point, order the EOQ.

**Simulation** (52 weeks per SKU)

- Demand for simulated week t is a historical week drawn at random from weeks t-2 to t+2, so the season is kept but the sequence varies. The draw is seeded per SKU, so both policies face exactly the same demand.
- Each week: receive arrivals, ship min(on hand, demand), count unmet demand as lost (no backorders), then review and order. Orders arrive L weeks later. Both policies start with 4 weeks of average demand on hand.
- Stockout week: any week with unmet demand. Fill rate: units shipped / units demanded.
- Carrying cost: average of opening and closing on hand each week × unit cost × holding rate / 52.
- Ordering cost: orders × S.
- Lost margin: unmet units × (price - cost) = unmet units × unit cost × (1/0.6 - 1).

## Data

**Source:** Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Transactions from a UK online gift wholesaler, 2009-12-01 to 2011-12-09.

`data/fetch.py` downloads https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip, caches it in `data/raw/` (git-ignored) and writes `data/processed/skus_weekly.csv` (committed):

1. Keep `Country = United Kingdom`.
2. Drop cancellations (invoice starts with `C`).
3. Drop rows with quantity of 0 or less.
4. Drop non-merchandise codes (anything not starting with five digits: postage, carriage, bank charges, fees, manual adjustments).
5. Keep the last 52 complete Monday-to-Sunday weeks: 2010-12-06 to 2011-12-04.
6. Rank stock codes by distinct invoices in that window; keep the top 60.
7. Sum units per SKU per week; weeks with no sales are 0.
8. Unit cost = median unit price (prices above 0) × 0.6, rounded to cents.

Last run: 1,067,371 rows read; removed 86,041 non-UK, 16,650 cancellations, 3,457 with quantity ≤ 0 and 2,707 non-merchandise; 958,516 kept. Result: 60 SKUs, 776,090 units, unit cost 0.33 to 7.65, 296 of 3,120 SKU-weeks with zero sales (mostly the Christmas shutdown).

## Architecture

```
data/fetch.py ──download + cache──▶ data/raw/online_retail_II.xlsx   (git-ignored)
      │
      └─ inventory_optimizer.data ──filter, window, top 60──▶ data/processed/skus_weekly.csv
                                                                        │
config.toml ─▶ inventory_optimizer.config (Params)                       │
                     │                                                  ▼
                     ├──────────────▶ inventory_optimizer.model      load_skus()
                     │                (EOQ, SS, ROP, forecast)           │
                     │                         │                        │
                     └──────────────▶ inventory_optimizer.simulate ◀────┘
                                      (naive vs ROP, 52 weeks, seeded)
                                               │
                     ┌─────────────────────────┼──────────────────────────┐
                     ▼                         ▼                          ▼
          inventory_optimizer.report  inventory_optimizer.sensitivity  inventory_optimizer.charts
          (tables, CSVs)              (90/95/99% reruns)               (PNGs)
                     └─────────────────────────┼──────────────────────────┘
                                               ▼
                         main.py ─▶ inventory_optimizer.cli ─▶ terminal + outputs/
```

```
├── config.toml               all cost and policy assumptions
├── main.py                   python main.py
├── data/
│   ├── fetch.py              download, cache, rebuild the CSV
│   └── processed/skus_weekly.csv
├── src/inventory_optimizer/  data, config, model, simulate, sensitivity, report, charts, cli
├── tests/                    pytest: data, model math, simulation, end-to-end fixture
└── outputs/                  charts and CSVs from the default run
```

## Assumptions and limitations

- **Unit cost is an assumption:** median selling price × 0.6, i.e. a 40% gross margin. The dataset has prices, not costs. Lost margin scales directly with this factor.
- **Lead time, holding rate and order cost are assumed**, the same for every SKU (2 weeks, 25% a year, $50 an order). Real lead times vary by supplier and are themselves uncertain; safety stock here covers demand variability only.
- **One wholesaler, 2010-2011.** 60 high-volume SKUs from one UK gift business. Slow movers and intermittent demand are not represented.
- **In-sample test.** Policy parameters are fit on the same year the simulation replays (resampled within ±2 weeks), so the after-policy result is optimistic compared with forecasting a year it has not seen.
- **Currency:** prices are in pounds and are read as dollars, 1:1, with no exchange rate.
- **Lost sales, no backorders,** and no capacity, budget or minimum-order constraints.
- **The baseline is a simple habit:** it looks only at the shelf, so it can place a second order while the first is still in transit. That is part of what "order when empty" costs.
- Demand standard deviation is taken over the whole year including the seasonal swing, which inflates safety stock for strongly seasonal SKUs.

## Next steps

- Out-of-sample backtest: fit on 2010, simulate 2011 actuals.
- SKU-specific lead times and lead-time variability (σ_LT) in safety stock.
- Choose the service level per SKU from its margin and holding cost instead of one global target (ABC/XYZ segmentation).
- Intermittent-demand forecasting (Croston / SBA) for lumpy SKUs.
- Budget or warehouse-space constraint across SKUs.
- Several seeds with confidence intervals on the before/after gap.

## License

Code: MIT, see [LICENSE](LICENSE). Data: CC BY 4.0, UCI Machine Learning Repository (citation above).
