#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MLeague 逆转条件计算器 - 核心计算引擎
"""

import math
from typing import List, Tuple, Optional

# ============================================================
# 常量
# ============================================================

FU_VALUES = [20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120]
HAN_MIN = 1
HAN_MAX = 13
MANGAN_BASE = 2000
HANEMAN_BASE = 3000
BAIMAN_BASE = 4000
SANBAIMAN_BASE = 6000
YAKUMAN_BASE = 8000
UMA = [15000, 5000, -5000, -15000]
PLAYER_NAMES = ["东家", "南家", "西家", "北家"]
INITIAL_TOTAL = 100000


def ceil_100(x: int) -> int:
    return math.ceil(x / 100) * 100


def get_base_and_level(fu: int, han: int) -> Tuple[int, str]:
    if han >= 5:
        if han == 5: return MANGAN_BASE, "满贯"
        elif han <= 7: return HANEMAN_BASE, "跳满"
        elif han <= 10: return BAIMAN_BASE, "倍满"
        elif han <= 12: return SANBAIMAN_BASE, "三倍满"
        else: return YAKUMAN_BASE, "役满"
    base = fu * (2 ** (2 + han))
    if base >= 2000: return MANGAN_BASE, "满贯"
    return base, f"{han}翻{fu}符"


def calc_ron_payment(is_dealer: bool, base: int, honba: int) -> Tuple[int, int]:
    bp = ceil_100(base * 6) if is_dealer else ceil_100(base * 4)
    pay = bp + honba * 300
    return pay, pay


def calc_tsumo_payments(is_dealer: bool, base: int, honba: int) -> Tuple[int, int, int]:
    if is_dealer:
        p = ceil_100(base * 2) + honba * 100
        return p, p, p * 3
    else:
        np = ceil_100(base) + honba * 100
        dp = ceil_100(base * 2) + honba * 100
        return np, dp, np * 2 + dp


def get_rank(scores: List[int]) -> List[int]:
    indexed = [(score, i) for i, score in enumerate(scores)]
    indexed.sort(key=lambda x: (-x[0], x[1]))
    rank = [0] * 4
    for pos, (_, idx) in enumerate(indexed):
        rank[idx] = pos
    return rank


def mleague_ml(points: int, rank_idx: int) -> float:
    """
    本局MLeague积分 = (点数 - 30000)/1000 + 马点
    马点: 1位+15.0, 2位+5.0, 3位-5.0, 4位-15.0
    """
    return (points - 30000 + UMA[rank_idx]) / 1000.0


class Scenario:
    def __init__(self, han: int, fu: int, level: str, win_type: str,
                 dealt_by: Optional[int], total: int, payments: dict,
                 new_scores: List[int]):
        self.han = han
        self.fu = fu
        self.level = level
        self.win_type = win_type
        self.dealt_by = dealt_by
        self.total = total
        self.payments = payments
        self.new_scores = new_scores
        self.new_rank = get_rank(new_scores)


def generate_scenarios(scores: List[int], dealer: int, target: int,
                       honba: int, kyoutaku: int) -> List[Scenario]:
    scenarios = []
    is_target_dealer = (target == dealer)
    for han in range(HAN_MIN, HAN_MAX + 1):
        for fu in FU_VALUES:
            base, level = get_base_and_level(fu, han)

            # 自摸
            np, dp, tbk = calc_tsumo_payments(is_target_dealer, base, honba)
            total = tbk + kyoutaku * 1000
            pmt = {i: 0 for i in range(4)}
            for i in range(4):
                if i == target: pmt[i] = 0
                elif i == dealer: pmt[i] = dp
                else: pmt[i] = np
            ns = scores[:]
            for i in range(4): ns[i] -= pmt[i]
            ns[target] += total
            scenarios.append(Scenario(han, fu, level, '自摸', None, total, pmt, ns))

            # 直击
            for d in range(4):
                if d == target: continue
                rp, _ = calc_ron_payment(is_target_dealer, base, honba)
                total = rp + kyoutaku * 1000
                ns = scores[:]
                ns[target] += total
                ns[d] -= rp
                pmt = {i: 0 for i in range(4)}
                pmt[d] = rp
                scenarios.append(Scenario(han, fu, level, '直击', d, total, pmt, ns))
    return scenarios


def find_min_scenario(scenarios: List[Scenario]) -> Optional[Scenario]:
    if not scenarios: return None
    return min(scenarios, key=lambda x: (x.han, x.fu))


def get_han_fu_summary(scenarios: List[Scenario]) -> str:
    if not scenarios: return "不可能"

    hf = {}
    for s in scenarios:
        if s.han not in hf or s.fu < hf[s.han][0]:
            hf[s.han] = (s.fu, s.total)

    all_fu_start = None
    for h in sorted(hf):
        if hf[h][0] == 20:
            all_fu_start = h
            break

    parts = []
    show_han = sorted(hf)
    if len(show_han) > 6:
        show_han = show_han[:5] + [show_han[-1]]

    for h in show_han:
        if all_fu_start and h >= all_fu_start:
            continue
        f, total = hf[h]
        if h >= 5:
            parts.append("%d翻(%s,%d点)" % (h, "满贯" if h == 5 else str(h)+"翻", total))
        else:
            parts.append("%d翻%d符(%d点)" % (h, f, total))

    if all_fu_start:
        _, total = hf[all_fu_start]
        parts.append("%d翻+(全符数,≥%d点)" % (all_fu_start, total))

    return " | ".join(parts)