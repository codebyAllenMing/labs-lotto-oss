"""兩個彩種的規則與 API 欄位對應。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Game:
    code: str
    name: str
    endpoint: str              # API 路徑最後一段
    result_key: str            # content 底下的陣列欄位
    main_max: int
    extra_zone: str            # second（獨立號碼池）/ special（與第一區同池）
    extra_max: int
    draw_dows: tuple[int, ...]  # ISO 星期，1=週一
    first_month: date
    tiers: dict[str, int]      # API 獎項欄位 -> 統一的 tier（1=頭獎）
    price: int                 # 每注價格（元）
    tier_since: dict[int, date] = field(default_factory=dict)  # 較晚才新增的獎項：之前的資料欄位為 0 代表「沒有這個獎」
    floating_tiers: tuple[int, ...] = ()   # 依比例分配、無人中獎會累積的獎項（其餘是固定獎金）
    fixed_prizes: dict[int, int] = field(default_factory=dict)  # 固定獎項的面額；只在當期沒人中、拿不到 per_prize 時使用
    # 頭獎保底（有人中頭獎、而且「本期提撥 + 上期累積」不到這個數時，頭獎總額補到這個數，由所有得主均分）。
    # ((起日, 金額), ...)，依起日排序；查詢用 jackpot_guarantee()。
    jackpot_floor: tuple[tuple[date, int], ...] = ()


def jackpot_guarantee(game: Game, on: date) -> int:
    """這一天開獎的頭獎保底總額（元），不是每注；沒有資料就是 0。"""
    amount = 0
    for since, value in game.jackpot_floor:
        if on >= since:
            amount = value
    return amount


SUPER638 = Game(
    code="super638",
    name="威力彩",
    endpoint="SuperLotto638Result",
    result_key="superLotto638Res",
    main_max=38,
    extra_zone="second",
    extra_max=8,
    draw_dows=(1, 4),
    first_month=date(2008, 1, 1),
    tiers={
        "super638JackpotAssign": 1,   # 6 + 第二區
        "super638SecondAssign": 2,    # 6
        "super638ThirdAssign": 3,     # 5 + 第二區
        "super638FourthAssign": 4,    # 5
        "super638FifthAssign": 5,     # 4 + 第二區
        "super638SixthAssign": 6,     # 4
        "super638SeventhAssign": 7,   # 3 + 第二區
        "super638EighthAssign": 8,    # 2 + 第二區
        "super638NinthAssign": 9,     # 3
        "super638NormalAssign": 10,   # 普獎：1 + 第二區
    },
    price=100,
    # 玖獎 2010-09 才新增（docs/rules.md）：99000071（2010-09-06）以前欄位都是 0，99000072（2010-09-09）起每期都有人中
    tier_since={9: date(2010, 9, 9)},
    floating_tiers=(1, 2),
    # 參～普獎面額（docs/rules.md §1，2010 年起的資料每期都是這個數）。2008～2009 參～柒獎其實也是依比例分配，
    # 但那段期間每期都有人中、用的是 per_prize，不會用到這裡的數字。
    fixed_prizes={3: 150_000, 4: 20_000, 5: 4_000, 6: 800, 7: 400, 8: 200, 9: 100, 10: 100},
    # 保底 2 億：台彩《電腦型彩券遊戲規則暨相關事項說明》（民國 113 年 1 月 1 日版）「當期頭獎分配加計上期頭獎累積獎金後，
    # 仍未達 2 億元時，以 2 億元整計算」；資料（有人中頭獎的 104 期）的頭獎總額 per_prize × winner_count 最低正好 2 億，
    # 2011 年起被補足的 9 次都補到 2 億整。2008-04～2010-06 另有 10 次補到 2.5～5 億（各期不同的促銷保證，見
    # docs/rules.md §1），沒人中的期別查不到當時的促銷金額，所以這裡只放 2 億。
    jackpot_floor=((date(2008, 1, 1), 200_000_000),),
)

LOTTO649 = Game(
    code="lotto649",
    name="大樂透",
    endpoint="Lotto649Result",
    result_key="lotto649Res",
    main_max=49,
    extra_zone="special",
    extra_max=49,
    draw_dows=(2, 5),
    first_month=date(2007, 1, 1),
    tiers={
        "jackpotAssign": 1,   # 6
        "secondAssign": 2,    # 5 + 特別號
        "thirdAssign": 3,     # 5
        "fourthAssign": 4,    # 4 + 特別號
        "fifthAssign": 5,     # 4
        "sixthAssign": 6,     # 3 + 特別號
        "seventhAssign": 7,   # 2 + 特別號
        "normalAssign": 8,    # 普獎：3
    },
    price=50,
    # 柒獎（2 + 特別號，400 元）2014-09 才新增：2007-01-02～2014-09-23 共 814 期都是 winner_count = 0（每期 200 多萬注，
    # 理論上每期都會有上萬注中），2014-09-26 起每期都有人中（docs/rules.md §1）
    tier_since={7: date(2014, 9, 26)},
    floating_tiers=(1, 2, 3, 4),
    fixed_prizes={5: 2_000, 6: 1_000, 7: 400, 8: 400},
    # 保底 1 億：出處同威力彩（大樂透頭獎 1 億元）。資料中被補足的 147 次都補到 1 億整（多人中時均分，
    # 例如 2 注各 5,000 萬、3 注各 33,333,333），2007 年第一年就有。
    jackpot_floor=((date(2007, 1, 1), 100_000_000),),
)

GAMES: dict[str, Game] = {g.code: g for g in (SUPER638, LOTTO649)}
