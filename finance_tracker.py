"""
Personal Finance Tracker - Data Pipeline
=========================================
Loads transaction data, runs analytics, and generates
a rich HTML dashboard report.
"""

import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path


# ── 1. DATA LOADING ──────────────────────────────────────────────────────────

def load_transactions(filepath: str) -> list[dict]:
    """Load transactions from a CSV file."""
    transactions = []
    with open(filepath, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            transactions.append({
                "date":        datetime.strptime(row["date"], "%Y-%m-%d"),
                "description": row["description"],
                "category":    row["category"],
                "amount":      float(row["amount"]),
                "type":        row["type"],
            })
    transactions.sort(key=lambda x: x["date"])
    return transactions


# ── 2. ANALYTICS PIPELINE ────────────────────────────────────────────────────

def compute_summary(txns: list[dict]) -> dict:
    """High-level income / expense / savings summary."""
    total_income   = sum(t["amount"] for t in txns if t["type"] == "income")
    total_expenses = sum(abs(t["amount"]) for t in txns if t["type"] == "expense")
    net_savings    = total_income - total_expenses
    savings_rate   = (net_savings / total_income * 100) if total_income else 0
    return {
        "total_income":   round(total_income, 2),
        "total_expenses": round(total_expenses, 2),
        "net_savings":    round(net_savings, 2),
        "savings_rate":   round(savings_rate, 1),
        "num_transactions": len(txns),
    }


def monthly_breakdown(txns: list[dict]) -> list[dict]:
    """Income, expenses, and savings per calendar month."""
    months: dict = defaultdict(lambda: {"income": 0.0, "expenses": 0.0})
    for t in txns:
        key = t["date"].strftime("%Y-%m")
        if t["type"] == "income":
            months[key]["income"] += t["amount"]
        else:
            months[key]["expenses"] += abs(t["amount"])

    result = []
    for month, vals in sorted(months.items()):
        label = datetime.strptime(month, "%Y-%m").strftime("%b %Y")
        savings = vals["income"] - vals["expenses"]
        result.append({
            "month":    label,
            "income":   round(vals["income"], 2),
            "expenses": round(vals["expenses"], 2),
            "savings":  round(savings, 2),
        })
    return result


def category_breakdown(txns: list[dict]) -> list[dict]:
    """Total spend per category (expenses only), sorted descending."""
    cats: dict = defaultdict(float)
    for t in txns:
        if t["type"] == "expense":
            cats[t["category"]] += abs(t["amount"])
    total = sum(cats.values())
    return sorted(
        [{"category": k, "amount": round(v, 2),
          "pct": round(v / total * 100, 1) if total else 0}
         for k, v in cats.items()],
        key=lambda x: x["amount"], reverse=True
    )


def top_transactions(txns: list[dict], n: int = 5) -> list[dict]:
    """Top N largest expense transactions."""
    expenses = [t for t in txns if t["type"] == "expense"]
    expenses.sort(key=lambda x: x["amount"])   # most negative first
    return [
        {
            "date":        t["date"].strftime("%b %d, %Y"),
            "description": t["description"],
            "category":    t["category"],
            "amount":      round(abs(t["amount"]), 2),
        }
        for t in expenses[:n]
    ]


def cumulative_savings(txns: list[dict]) -> list[dict]:
    """Running balance (cumulative net cashflow) over time."""
    running = 0.0
    series  = []
    for t in txns:
        running += t["amount"]
        series.append({
            "date":   t["date"].strftime("%Y-%m-%d"),
            "balance": round(running, 2),
        })
    return series


def income_sources(txns: list[dict]) -> list[dict]:
    """Breakdown of income by description."""
    sources: dict = defaultdict(float)
    for t in txns:
        if t["type"] == "income":
            sources[t["description"]] += t["amount"]
    return sorted(
        [{"source": k, "amount": round(v, 2)} for k, v in sources.items()],
        key=lambda x: x["amount"], reverse=True
    )


def monthly_category_heatmap(txns: list[dict]) -> dict:
    """Spending per (month, category) for the heatmap grid."""
    grid: dict = defaultdict(lambda: defaultdict(float))
    months_set: set = set()
    cats_set:   set = set()

    for t in txns:
        if t["type"] == "expense":
            m = t["date"].strftime("%b %Y")
            c = t["category"]
            grid[m][c] += abs(t["amount"])
            months_set.add(m)
            cats_set.add(c)

    months = sorted(months_set, key=lambda x: datetime.strptime(x, "%b %Y"))
    cats   = sorted(cats_set)
    rows   = []
    for m in months:
        row = {"month": m}
        for c in cats:
            row[c] = round(grid[m].get(c, 0), 2)
        rows.append(row)
    return {"months": months, "categories": cats, "rows": rows}


# ── 3. REPORT ASSEMBLY ───────────────────────────────────────────────────────

def run_pipeline(csv_path: str) -> dict:
    """Execute all analytics steps and return a single results dict."""
    txns = load_transactions(csv_path)
    return {
        "summary":         compute_summary(txns),
        "monthly":         monthly_breakdown(txns),
        "categories":      category_breakdown(txns),
        "top_expenses":    top_transactions(txns, n=5),
        "savings_curve":   cumulative_savings(txns),
        "income_sources":  income_sources(txns),
        "heatmap":         monthly_category_heatmap(txns),
    }


# ── 4. DASHBOARD GENERATOR ───────────────────────────────────────────────────

CATEGORY_COLORS = {
    "Groceries":     "#10b981",
    "Dining":        "#f59e0b",
    "Transport":     "#3b82f6",
    "Shopping":      "#8b5cf6",
    "Utilities":     "#64748b",
    "Health":        "#ef4444",
    "Subscriptions": "#06b6d4",
    "Income":        "#22c55e",
}

def cat_color(cat: str) -> str:
    return CATEGORY_COLORS.get(cat, "#94a3b8")


def generate_html_dashboard(data: dict, output_path: str):
    s   = data["summary"]
    mo  = data["monthly"]
    ca  = data["categories"]
    te  = data["top_expenses"]
    sc  = data["savings_curve"]
    ins = data["income_sources"]
    hm  = data["heatmap"]

    # ── sparkline helpers ────────────────────────────────────────────────
    def mini_bar_chart(items, key, color="#10b981", height=40):
        vals = [i[key] for i in items]
        mx   = max(vals) if vals else 1
        bars = ""
        for v in vals:
            pct = v / mx * 100
            bars += f'<div style="flex:1;background:{color};height:{pct}%;border-radius:2px 2px 0 0;opacity:0.85;min-height:3px"></div>'
        return f'<div style="display:flex;align-items:flex-end;gap:3px;height:{height}px;width:100%">{bars}</div>'

    # Savings curve SVG sparkline
    sc_vals = [p["balance"] for p in sc]
    mn_v, mx_v = min(sc_vals), max(sc_vals)
    rng = mx_v - mn_v or 1
    W, H = 300, 60
    pts = []
    for i, v in enumerate(sc_vals):
        x = i / (len(sc_vals) - 1) * W
        y = H - (v - mn_v) / rng * H
        pts.append(f"{x:.1f},{y:.1f}")
    spark_path = " ".join(pts)

    # ── heatmap ──────────────────────────────────────────────────────────
    hm_months = hm["months"]
    hm_cats   = hm["categories"]
    hm_rows   = hm["rows"]
    all_vals  = [hm_rows[r][c] for r in range(len(hm_rows)) for c in hm_cats if hm_rows[r].get(c, 0) > 0]
    hm_max    = max(all_vals) if all_vals else 1

    hm_header = "".join(f'<th>{c}</th>' for c in hm_cats)
    hm_body   = ""
    for row in hm_rows:
        cells = ""
        for c in hm_cats:
            v = row.get(c, 0)
            intensity = int(v / hm_max * 200)
            bg = f"rgba(139,92,246,{v/hm_max:.2f})" if v > 0 else "#1e293b"
            cells += f'<td style="background:{bg};color:{"#fff" if v > hm_max*0.3 else "#94a3b8"};padding:6px 10px;text-align:center;font-size:11px;border:1px solid #0f172a">${v:,.0f}</td>'
        hm_body += f'<tr><td style="padding:6px 12px;font-weight:600;color:#94a3b8;font-size:12px;border:1px solid #0f172a;white-space:nowrap">{row["month"]}</td>{cells}</tr>'

    # ── monthly chart data for inline JS ─────────────────────────────────
    mo_labels  = json.dumps([m["month"]    for m in mo])
    mo_income  = json.dumps([m["income"]   for m in mo])
    mo_expense = json.dumps([m["expenses"] for m in mo])
    mo_savings = json.dumps([m["savings"]  for m in mo])

    cat_labels = json.dumps([c["category"] for c in ca])
    cat_vals   = json.dumps([c["amount"]   for c in ca])
    cat_colors = json.dumps([cat_color(c["category"]) for c in ca])

    sc_labels  = json.dumps([p["date"]    for p in sc])
    sc_values  = json.dumps([p["balance"] for p in sc])

    # ── category donut slices ─────────────────────────────────────────────
    total_exp  = sum(c["amount"] for c in ca)
    donut_slices = ""
    offset = 25   # start from top (circumference/4)
    r = 15.9155
    circumf = 2 * 3.14159 * r
    for c in ca:
        pct   = c["amount"] / total_exp if total_exp else 0
        dash  = pct * circumf
        gap   = circumf - dash
        color = cat_color(c["category"])
        donut_slices += f'<circle cx="21" cy="21" r="{r}" fill="none" stroke="{color}" stroke-width="6" stroke-dasharray="{dash:.3f} {gap:.3f}" stroke-dashoffset="-{offset:.3f}" />'
        offset += dash

    # ── top expenses rows ─────────────────────────────────────────────────
    te_rows = ""
    for i, t in enumerate(te):
        color = cat_color(t["category"])
        te_rows += f'''
        <tr class="te-row">
          <td style="padding:12px 16px;color:#e2e8f0;font-size:13px">{t["description"]}</td>
          <td style="padding:12px 16px;color:#94a3b8;font-size:12px">{t["date"]}</td>
          <td style="padding:12px 16px"><span style="background:{color}22;color:{color};padding:3px 10px;border-radius:20px;font-size:11px;font-weight:600">{t["category"]}</span></td>
          <td style="padding:12px 16px;color:#f87171;font-weight:700;font-size:14px;text-align:right">${t["amount"]:,.2f}</td>
        </tr>'''

    # ── income source rows ─────────────────────────────────────────────────
    ins_rows = ""
    total_inc = sum(i["amount"] for i in ins)
    for src in ins:
        pct = src["amount"] / total_inc * 100 if total_inc else 0
        ins_rows += f'''
        <div style="margin-bottom:14px">
          <div style="display:flex;justify-content:space-between;margin-bottom:4px">
            <span style="color:#e2e8f0;font-size:13px">{src["source"]}</span>
            <span style="color:#22c55e;font-weight:700;font-size:13px">${src["amount"]:,.2f}</span>
          </div>
          <div style="background:#1e293b;border-radius:4px;height:6px">
            <div style="background:linear-gradient(90deg,#22c55e,#10b981);width:{pct:.1f}%;height:100%;border-radius:4px"></div>
          </div>
        </div>'''

    # ── savings badge color ───────────────────────────────────────────────
    sr = s["savings_rate"]
    sr_color = "#22c55e" if sr >= 20 else "#f59e0b" if sr >= 10 else "#ef4444"
    sr_label = "Excellent" if sr >= 20 else "Good" if sr >= 10 else "Needs Work"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Personal Finance Tracker</title>
<link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Syne:wght@400;600;700;800&display=swap" rel="stylesheet">
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.0/chart.umd.min.js"></script>
<style>
  :root {{
    --bg:     #020817;
    --card:   #0f172a;
    --border: #1e293b;
    --green:  #22c55e;
    --red:    #ef4444;
    --blue:   #3b82f6;
    --purple: #8b5cf6;
    --gold:   #f59e0b;
    --text:   #e2e8f0;
    --muted:  #64748b;
  }}
  * {{ box-sizing:border-box; margin:0; padding:0 }}
  body {{ background:var(--bg); color:var(--text); font-family:'Syne',sans-serif; min-height:100vh }}
  
  /* noise texture overlay */
  body::before {{
    content:''; position:fixed; inset:0; pointer-events:none; z-index:0;
    background-image:url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='0.04'/%3E%3C/svg%3E");
    opacity:0.4;
  }}

  .wrap {{ position:relative;z-index:1; max-width:1200px; margin:0 auto; padding:40px 24px }}
  
  header {{ margin-bottom:40px }}
  .header-top {{ display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:16px }}
  .logo {{ display:flex; align-items:center; gap:12px }}
  .logo-mark {{ width:42px;height:42px;background:linear-gradient(135deg,var(--green),var(--blue));border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:22px }}
  h1 {{ font-size:28px; font-weight:800; letter-spacing:-0.5px }}
  h1 span {{ color:var(--green) }}
  .period-badge {{ background:var(--card);border:1px solid var(--border);border-radius:8px;padding:8px 16px;font-size:12px;color:var(--muted);font-family:'DM Mono',monospace }}

  /* KPI cards */
  .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:16px; margin-bottom:28px }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:22px; position:relative; overflow:hidden }}
  .kpi::after {{ content:''; position:absolute; top:-30px;right:-30px; width:100px;height:100px; border-radius:50%; opacity:0.06 }}
  .kpi.green::after {{ background:var(--green) }}
  .kpi.red::after   {{ background:var(--red) }}
  .kpi.blue::after  {{ background:var(--blue) }}
  .kpi.purple::after{{ background:var(--purple) }}
  .kpi-label {{ font-size:11px; color:var(--muted); letter-spacing:0.08em; text-transform:uppercase; margin-bottom:8px; font-family:'DM Mono',monospace }}
  .kpi-value {{ font-size:28px; font-weight:800; letter-spacing:-1px }}
  .kpi-value.green  {{ color:var(--green) }}
  .kpi-value.red    {{ color:var(--red) }}
  .kpi-value.blue   {{ color:var(--blue) }}
  .kpi-value.white  {{ color:#fff }}
  .kpi-sub {{ font-size:12px; color:var(--muted); margin-top:6px; font-family:'DM Mono',monospace }}

  /* Charts grid */
  .charts-grid {{ display:grid; grid-template-columns:2fr 1fr; gap:20px; margin-bottom:20px }}
  .charts-grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:20px; margin-bottom:20px }}
  @media(max-width:780px) {{ .charts-grid,.charts-grid2 {{ grid-template-columns:1fr }} }}

  .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:24px }}
  .card-title {{ font-size:13px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted); margin-bottom:20px; display:flex; align-items:center; gap:8px }}
  .card-title span {{ display:inline-block;width:8px;height:8px;border-radius:2px }}

  /* Table */
  table {{ width:100%; border-collapse:collapse }}
  .te-row:hover td {{ background:#ffffff08 }}
  th {{ font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:0.08em; padding:8px 16px; text-align:left; border-bottom:1px solid var(--border) }}

  /* Heatmap */
  .heatmap-wrap {{ overflow-x:auto }}
  .heatmap-wrap table {{ min-width:600px }}

  /* Savings rate ring */
  .sr-ring {{ display:flex; align-items:center; gap:20px; margin-top:8px }}
  .sr-label {{ font-size:36px; font-weight:800; color:{sr_color} }}
  .sr-desc {{ font-size:12px; color:var(--muted); font-family:'DM Mono',monospace; line-height:1.6 }}

  /* Animate in */
  @keyframes fadeUp {{ from {{ opacity:0; transform:translateY(16px) }} to {{ opacity:1; transform:translateY(0) }} }}
  .kpi {{ animation: fadeUp 0.5s ease forwards; opacity:0 }}
  .kpi:nth-child(1) {{ animation-delay:0.05s }}
  .kpi:nth-child(2) {{ animation-delay:0.10s }}
  .kpi:nth-child(3) {{ animation-delay:0.15s }}
  .kpi:nth-child(4) {{ animation-delay:0.20s }}
  .card {{ animation: fadeUp 0.5s ease 0.25s forwards; opacity:0 }}
</style>
</head>
<body>
<div class="wrap">

  <header>
    <div class="header-top">
      <div class="logo">
        <div class="logo-mark">💰</div>
        <div>
          <h1>Finance<span>Track</span></h1>
          <div style="font-size:12px;color:var(--muted);font-family:'DM Mono',monospace">Personal Analytics Dashboard</div>
        </div>
      </div>
      <div class="period-badge">JAN – JUN 2024 · {s["num_transactions"]} transactions</div>
    </div>
  </header>

  <!-- KPI Strip -->
  <div class="kpi-grid">
    <div class="kpi green">
      <div class="kpi-label">Total Income</div>
      <div class="kpi-value green">${s["total_income"]:,.0f}</div>
      <div class="kpi-sub">6-month period</div>
    </div>
    <div class="kpi red">
      <div class="kpi-label">Total Expenses</div>
      <div class="kpi-value red">${s["total_expenses"]:,.0f}</div>
      <div class="kpi-sub">across all categories</div>
    </div>
    <div class="kpi blue">
      <div class="kpi-label">Net Savings</div>
      <div class="kpi-value blue">${s["net_savings"]:,.0f}</div>
      <div class="kpi-sub">income − expenses</div>
    </div>
    <div class="kpi purple">
      <div class="kpi-label">Savings Rate</div>
      <div class="kpi-value" style="color:{sr_color}">{s["savings_rate"]}%</div>
      <div class="kpi-sub" style="color:{sr_color}">{sr_label}</div>
    </div>
  </div>

  <!-- Monthly Overview + Donut -->
  <div class="charts-grid">
    <div class="card">
      <div class="card-title"><span style="background:var(--blue)"></span>Monthly Cash Flow</div>
      <canvas id="monthlyChart" height="220"></canvas>
    </div>
    <div class="card">
      <div class="card-title"><span style="background:var(--purple)"></span>Spend by Category</div>
      <canvas id="donutChart" height="190"></canvas>
      <div style="margin-top:14px">
        {"".join(f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><div style="width:10px;height:10px;border-radius:2px;background:{cat_color(c["category"])}"></div><span style="font-size:11px;color:#94a3b8;flex:1">{c["category"]}</span><span style="font-size:11px;color:#e2e8f0;font-family:\'DM Mono\',monospace">{c["pct"]}%</span></div>' for c in ca)}
      </div>
    </div>
  </div>

  <!-- Cumulative Balance + Income Sources -->
  <div class="charts-grid2">
    <div class="card">
      <div class="card-title"><span style="background:var(--green)"></span>Cumulative Balance</div>
      <canvas id="balanceChart" height="200"></canvas>
    </div>
    <div class="card">
      <div class="card-title"><span style="background:var(--gold)"></span>Income Sources</div>
      {ins_rows}
      <div style="margin-top:16px;padding-top:16px;border-top:1px solid var(--border);display:flex;justify-content:space-between">
        <span style="font-size:12px;color:var(--muted)">Total Income</span>
        <span style="font-size:14px;font-weight:700;color:var(--green)">${total_inc:,.2f}</span>
      </div>
    </div>
  </div>

  <!-- Top Expenses -->
  <div class="card" style="margin-bottom:20px">
    <div class="card-title"><span style="background:var(--red)"></span>Top 5 Largest Expenses</div>
    <table>
      <thead><tr>
        <th>Description</th><th>Date</th><th>Category</th><th style="text-align:right">Amount</th>
      </tr></thead>
      <tbody>{te_rows}</tbody>
    </table>
  </div>

  <!-- Heatmap -->
  <div class="card">
    <div class="card-title"><span style="background:var(--purple)"></span>Monthly Spending Heatmap</div>
    <div class="heatmap-wrap">
      <table>
        <thead><tr><th>Month</th>{hm_header}</tr></thead>
        <tbody>{hm_body}</tbody>
      </table>
    </div>
  </div>

  <div style="text-align:center;margin-top:32px;font-size:11px;color:var(--muted);font-family:'DM Mono',monospace">
    Generated by Personal Finance Tracker Pipeline · {datetime.now().strftime("%B %d, %Y")}
  </div>
</div>

<script>
const chartDefaults = {{
  responsive: true,
  plugins: {{ legend: {{ display: false }}, tooltip: {{ backgroundColor:'#0f172a', borderColor:'#1e293b', borderWidth:1, titleColor:'#e2e8f0', bodyColor:'#94a3b8', padding:12 }} }},
  scales: {{
    x: {{ grid: {{ color:'#1e293b' }}, ticks: {{ color:'#64748b', font:{{ size:11 }} }} }},
    y: {{ grid: {{ color:'#1e293b' }}, ticks: {{ color:'#64748b', font:{{ size:11 }}, callback: v => '$'+v.toLocaleString() }} }},
  }}
}};

// Monthly Bar Chart
new Chart(document.getElementById('monthlyChart'), {{
  type: 'bar',
  data: {{
    labels: {mo_labels},
    datasets: [
      {{ label:'Income',   data:{mo_income},  backgroundColor:'#22c55e33', borderColor:'#22c55e', borderWidth:2, borderRadius:4 }},
      {{ label:'Expenses', data:{mo_expense}, backgroundColor:'#ef444433', borderColor:'#ef4444', borderWidth:2, borderRadius:4 }},
      {{ label:'Savings',  data:{mo_savings}, backgroundColor:'#3b82f633', borderColor:'#3b82f6', borderWidth:2, borderRadius:4, type:'line', tension:0.4, pointRadius:4, pointBackgroundColor:'#3b82f6', fill:false }},
    ]
  }},
  options: {{ ...chartDefaults, plugins: {{ ...chartDefaults.plugins, legend: {{ display:true, labels: {{ color:'#94a3b8', font:{{size:11}}, usePointStyle:true, pointStyleWidth:10 }} }} }} }}
}});

// Donut
new Chart(document.getElementById('donutChart'), {{
  type: 'doughnut',
  data: {{
    labels: {cat_labels},
    datasets: [{{ data:{cat_vals}, backgroundColor:{cat_colors}, borderWidth:0, hoverOffset:8 }}]
  }},
  options: {{
    responsive:true, cutout:'72%',
    plugins: {{ legend: {{ display:false }}, tooltip: {{ backgroundColor:'#0f172a', borderColor:'#1e293b', borderWidth:1, titleColor:'#e2e8f0', bodyColor:'#94a3b8', padding:12, callbacks: {{ label: ctx => ' $'+ctx.raw.toLocaleString() }} }} }}
  }}
}});

// Balance Line
new Chart(document.getElementById('balanceChart'), {{
  type: 'line',
  data: {{
    labels: {sc_labels},
    datasets: [{{
      data: {sc_values},
      borderColor:'#22c55e', borderWidth:2, tension:0.3, pointRadius:0,
      fill:true,
      backgroundColor: ctx => {{
        const g = ctx.chart.ctx.createLinearGradient(0,0,0,200);
        g.addColorStop(0,'rgba(34,197,94,0.2)');
        g.addColorStop(1,'rgba(34,197,94,0)');
        return g;
      }}
    }}]
  }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ display:false }},
      y: {{ grid:{{color:'#1e293b'}}, ticks:{{color:'#64748b',font:{{size:11}},callback:v=>'$'+v.toLocaleString()}} }}
    }}
  }}
}});
</script>
</body>
</html>"""

    Path(output_path).write_text(html, encoding="utf-8")
    print(f"✅  Dashboard written → {output_path}")


# ── 5. ENTRY POINT ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    CSV_PATH  = "transactions.csv"
    HTML_OUT  = "finance_dashboard.html"

    print("🔄  Running finance pipeline…")
    results = run_pipeline(CSV_PATH)

    s = results["summary"]
    print(f"\n📊  SUMMARY")
    print(f"   Income:    ${s['total_income']:,.2f}")
    print(f"   Expenses:  ${s['total_expenses']:,.2f}")
    print(f"   Savings:   ${s['net_savings']:,.2f}  ({s['savings_rate']}%)")

    print(f"\n📁  Top Categories:")
    for c in results["categories"][:3]:
        print(f"   {c['category']:<15} ${c['amount']:>8,.2f}  ({c['pct']}%)")

    generate_html_dashboard(results, HTML_OUT)
    print("\n✨  Done! Open finance_dashboard.html in your browser.")
