"""自由型：開獎日曆與銷售額——每個開獎日的銷售額畫在日曆上，加上歷年總銷售額。

不是選號策略，是看「什麼時候大家買得多」：頭獎累積越高、銷售額越高；大樂透春節期間天天開，日曆上會連成一串。
開獎為隨機，統計不能預測中獎。
"""

import pandas as pd

from labs_lotto.lab.base import Report

META = {"title": "開獎日曆與銷售額", "games": ["super638", "lotto649"]}
PARAMS = {"years": 4}

WEEK = "一二三四五六日"


def build(ctx):
    rows = ctx.conn.execute(
        """SELECT period, draw_date, sell_amount FROM draws
           WHERE game = %s AND period <= %s ORDER BY period""", (ctx.game.code, ctx.as_of)).fetchall()
    df = pd.DataFrame(rows, columns=["期別", "開獎日", "銷售額"])
    df["開獎日"] = pd.to_datetime(df["開獎日"])
    df["銷售額（萬）"] = (df["銷售額"].fillna(0) / 1e4).round(0).astype(int)
    df["星期"] = df["開獎日"].dt.day_of_week.map(lambda d: WEEK[d])
    df["年"] = df["開獎日"].dt.year

    last_year = int(df["年"].max())
    years = list(range(last_year - int(ctx.params["years"]) + 1, last_year + 1))
    recent = df[df["年"].isin(years)]
    vmax = int(recent["銷售額（萬）"].quantile(0.98))
    vmin = int(recent["銷售額（萬）"].quantile(0.02))

    calendars, series = [], []
    for i, y in enumerate(years):
        calendars.append({"range": str(y), "top": 40 + i * 150, "left": 48, "right": 16, "cellSize": ["auto", 15]})
        d = recent[recent["年"] == y]
        series.append({
            "name": str(y), "type": "heatmap", "coordinateSystem": "calendar", "calendarIndex": i,
            "data": [[t.strftime("%Y-%m-%d"), int(v)] for t, v in zip(d["開獎日"], d["銷售額（萬）"])],
        })
    cal_chart = {
        "title": f"近 {len(years)} 年每個開獎日的銷售額（萬元）", "dataset": "daily",
        "height": 40 + len(years) * 150 + 40, "heightCompact": 640,
        "option": {
            "tooltip": {"trigger": "item"},
            "visualMap": {"min": vmin, "max": vmax, "calculable": False, "orient": "horizontal", "left": "center",
                          "bottom": 0, "text": ["銷售額高", "低"], "scheme": "sequential"},
            "calendar": calendars, "series": series,
        },
    }

    yearly = (df.groupby("年").agg(期數=("期別", "count"), 總銷售額億=("銷售額", "sum")).reset_index())
    total = yearly.pop("總銷售額億")
    yearly["總銷售額（億）"] = (total / 1e8).round(2)
    yearly["每期平均（萬）"] = (total / 1e4 / yearly["期數"]).round(0)   # 用原始總額算，不用四捨五入過的億
    yearly["年"] = yearly["年"].astype(str)
    # 只有部分月份的年份（最早一年、今年）期數少，總額不能直接比
    year_chart = {
        "title": "歷年每期平均銷售額（萬元）", "dataset": "yearly",
        "option": {
            "tooltip": {"trigger": "axis"}, "legend": {},
            "xAxis": {"type": "category", "name": "年"},
            "yAxis": [{"type": "value", "name": "每期平均（萬）"}],
            "series": [{"name": "每期平均銷售額（實際）", "type": "bar", "encode": {"x": "年", "y": "每期平均（萬）"}}],
        },
    }

    daily = df[df["年"].isin(years)][["期別", "開獎日", "星期", "銷售額（萬）"]].sort_values("期別", ascending=False)
    daily["開獎日"] = daily["開獎日"].dt.strftime("%Y-%m-%d")
    top = df.sort_values("銷售額", ascending=False).head(10)[["期別", "開獎日", "星期", "銷售額（萬）"]].copy()
    top["開獎日"] = top["開獎日"].dt.strftime("%Y-%m-%d")

    off = df[~df["星期"].isin({"super638": ["一", "四"], "lotto649": ["二", "五"]}[ctx.game.code])]
    routine = '週一、四' if ctx.game.code == 'super638' else '週二、五'
    desc = (
        "銷售額跟著頭獎累積金額起落：頭獎越大、買的人越多，和開出哪些號碼無關。\n\n"
        f"截至第 {ctx.as_of} 期，共 {len(df)} 期。日曆顏色越深，當天賣得越多"
        f"（色階取近 {len(years)} 年的 2%–98%）。\n\n"
        f"不在例行開獎日（{routine}）的開獎共 {len(off)} 次"
        + ("，都是春節期間的加開。" if len(off) else "。")
        + "\n\n開獎為隨機，統計不能預測中獎。"
    )
    return Report(
        datasets={"daily": daily, "yearly": yearly, "top": top},
        charts=[cal_chart, year_chart,
                {"title": "歷年總銷售額與每期平均（最早一年和今年只有部分月份）", "dataset": "yearly", "type": "table"},
                {"title": "銷售額最高的 10 期", "dataset": "top", "type": "table"},
                {"title": f"近 {len(years)} 年每期銷售額", "dataset": "daily", "type": "table"}],
        description=desc,
    )
