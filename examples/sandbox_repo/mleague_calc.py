#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MLeague 逆転条件計算機
南四局の点数状況から、特定のプレイヤーが各順位を逆転するために必要な条件を計算します。

特徴:
  - 自摸・ロン（直撃相手指定）の全パターン
  - 合法符数（20,25,30,40,50,60,70,80,90,100,110,120）を網羅
  - 本場・場供（リーチ棒）を考慮
  - ツモ時の親・子の支払い差を正確に計算
  - MLeague ウマ（1位: +15000, 2位: +5000, 3位: -5000, 4位: -15000）対応
  - 和了者以外の点数がマイナスになる場合も正しく計算
  - 点数総和 + 場供 = 100000 を確認
  - 複数条件をまとめて表示、最小条件を強調
"""

import math
import sys
import argparse
from typing import List, Tuple, Dict, Optional

# ============================================================
# 定数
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
PLAYER_NAMES = ["東家", "南家", "西家", "北家"]
INITIAL_TOTAL = 100000  # 初期総配点 25000*4


def ceil_100(x: int) -> int:
    return math.ceil(x / 100) * 100


def get_base_and_level(fu: int, han: int) -> Tuple[int, str]:
    if han >= 5:
        if han == 5:
            return MANGAN_BASE, "満貫(5翻)"
        elif han <= 7:
            return HANEMAN_BASE, "跳満"
        elif han <= 10:
            return BAIMAN_BASE, "倍満"
        elif han <= 12:
            return SANBAIMAN_BASE, "三倍満"
        else:
            return YAKUMAN_BASE, "役満"
    base = fu * (2 ** (2 + han))
    if base >= 2000:
        return MANGAN_BASE, "満貫"
    return base, f"{han}翻{fu}符"


def calc_tsumo_payments(is_dealer: bool, base: int, honba: int) -> Tuple[int, int, int]:
    if is_dealer:
        pay = ceil_100(base * 2)
        total = pay * 3 + honba * 300
        return pay, pay, total
    else:
        non_dealer_pay = ceil_100(base)
        dealer_pay = ceil_100(base * 2)
        total = non_dealer_pay * 2 + dealer_pay + honba * 300
        return non_dealer_pay, dealer_pay, total


def calc_ron_payment(is_dealer: bool, base: int, honba: int) -> Tuple[int, int]:
    if is_dealer:
        pay = ceil_100(base * 6)
        total = pay + honba * 300
        return pay, total
    else:
        pay = ceil_100(base * 4)
        total = pay + honba * 300
        return pay, total


def get_rank(scores: List[int]) -> List[int]:
    indexed = [(score, i) for i, score in enumerate(scores)]
    indexed.sort(key=lambda x: (-x[0], x[1]))
    rank = [0] * 4
    for pos, (_, idx) in enumerate(indexed):
        rank[idx] = pos
    return rank


def get_uma_score(scores: List[int]) -> List[int]:
    rank = get_rank(scores)
    return [scores[i] + UMA[rank[i]] for i in range(4)]


def format_rank(rank: int) -> str:
    return f"{rank + 1}位"


def generate_scenarios(scores: List[int], dealer: int, target: int,
                       honba: int, kyoutaku: int) -> List[dict]:
    is_target_dealer = (target == dealer)
    scenarios = []

    for han in range(HAN_MIN, HAN_MAX + 1):
        for fu in FU_VALUES:
            base, level_name = get_base_and_level(fu, han)

            # ---- ツモ ----
            np, dp, total_before_kyo = calc_tsumo_payments(is_target_dealer, base, honba)
            total_tsumo = total_before_kyo + kyoutaku * 1000

            payments_tsumo = {}
            for i in range(4):
                if i == target:
                    payments_tsumo[i] = 0
                elif i == dealer:
                    payments_tsumo[i] = dp
                else:
                    payments_tsumo[i] = np

            new_scores_tsumo = scores.copy()
            for i in range(4):
                new_scores_tsumo[i] = scores[i] - payments_tsumo[i]
            new_scores_tsumo[target] = scores[target] + total_tsumo

            is_mangan_up = (base >= MANGAN_BASE)

            scenarios.append({
                'han': han, 'fu': fu, 'level': level_name,
                'win_type': 'ツモ', 'dealt_by': None,
                'total': total_tsumo, 'payments': payments_tsumo,
                'new_scores': new_scores_tsumo,
                'new_rank': get_rank(new_scores_tsumo),
                'new_uma_scores': get_uma_score(new_scores_tsumo),
                'is_mangan_up': is_mangan_up,
            })

            # ---- ロン ----
            for dealt_by in range(4):
                if dealt_by == target:
                    continue

                ron_pay, total_before_kyo_ron = calc_ron_payment(is_target_dealer, base, honba)
                total_ron = total_before_kyo_ron + kyoutaku * 1000

                new_scores_ron = scores.copy()
                new_scores_ron[target] = scores[target] + total_ron
                new_scores_ron[dealt_by] = scores[dealt_by] - ron_pay

                payments_ron = {i: 0 for i in range(4)}
                payments_ron[dealt_by] = ron_pay

                scenarios.append({
                    'han': han, 'fu': fu, 'level': level_name,
                    'win_type': 'ロン', 'dealt_by': dealt_by,
                    'total': total_ron, 'payments': payments_ron,
                    'new_scores': new_scores_ron,
                    'new_rank': get_rank(new_scores_ron),
                    'new_uma_scores': get_uma_score(new_scores_ron),
                    'is_mangan_up': is_mangan_up,
                })

    return scenarios


def get_overtake_conditions(scenarios: List[dict], scores: List[int],
                            target: int) -> Dict[int, List[dict]]:
    current_rank = get_rank(scores)
    current_uma = get_uma_score(scores)
    target_rank = current_rank[target]
    results = {}
    for sc in scenarios:
        new_uma = sc['new_uma_scores']
        new_overall_rank = get_rank(new_uma)
        target_new_rank = new_overall_rank[target]
        if target_new_rank < target_rank:
            if target_new_rank not in results:
                results[target_new_rank] = []
            results[target_new_rank].append(sc)
    return results


def find_min_scenarios(scenarios: List[dict]) -> List[dict]:
    if not scenarios:
        return []
    groups = {}
    for s in scenarios:
        if s['win_type'] == 'ツモ':
            key = 'ツモ'
        else:
            key = f"ロン({s['dealt_by']})"
        if key not in groups:
            groups[key] = []
        groups[key].append(s)
    mins = []
    for key, group in groups.items():
        min_han = min(s['han'] for s in group)
        min_fu = min(s['fu'] for s in group if s['han'] == min_han)
        for s in group:
            if s['han'] == min_han and s['fu'] == min_fu:
                mins.append(s)
    return mins


def print_scenario(sc: dict, scores: List[int], target: int, dealer: int,
                   overtaken_idx: int):
    players = PLAYER_NAMES
    target_name = players[target]

    win_info = f"[{sc['win_type']}]"
    if sc['win_type'] == 'ロン':
        win_info += f" {players[sc['dealt_by']]}から直撃"
    else:
        win_info += " (他家全員から)"

    hand_info = f"{sc['level']}  {sc['total']}点"

    pay_info = []
    for i in range(4):
        if i == target:
            continue
        if sc['payments'][i] > 0:
            pay_info.append(f"{players[i]}: -{sc['payments'][i]}")

    new_scores = sc['new_scores']
    new_uma = sc['new_uma_scores']

    score_info = "  ".join([f"{players[i]}: {new_scores[i]}" for i in range(4)])
    new_overall_rank = get_rank(new_uma)
    rank_info = "  ".join([f"{players[i]}: {new_overall_rank[i]+1}位" for i in range(4)])

    target_new_rank = new_overall_rank[target]
    target_new_score = new_uma[target]
    overtaken_new_score = new_uma[overtaken_idx]

    print(f"  {win_info}")
    print(f"    {hand_info}")
    print(f"    支払い: {', '.join(pay_info)}")
    print(f"    新点数: {score_info}")
    print(f"    順位  : {rank_info}")
    print(f"    -> {target_name}: {target_new_rank+1}位 ({target_new_score}点)  "
          f"逆転対象 {players[overtaken_idx]}: {overtaken_new_score}点")
    print()


def check_total(scores: List[int], kyoutaku: int) -> bool:
    """点数総和 + 場供 = 100000 をチェック"""
    total = sum(scores) + kyoutaku * 1000
    return total == INITIAL_TOTAL


def main():
    parser = argparse.ArgumentParser(
        description="MLeague 逆転条件計算機 - 南四局の点数状況から逆転条件を計算",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  python mleague_calc.py 35000 28000 25000 22000 --honba 1 --kyoutaku 2 --target 3
  python mleague_calc.py 40000 31000 25000 18000 --honba 0 --kyoutaku 0
  python mleague_calc.py 35200 28900 24100 19800 --honba 2 --kyoutaku 1 --target 3 --dealer 1
        """
    )
    parser.add_argument("scores", nargs=4, type=int,
                        help="4 players' scores (東家 南家 西家 北家)")
    parser.add_argument("--honba", type=int, default=0,
                        help="本場数 (default: 0)")
    parser.add_argument("--kyoutaku", type=int, default=0,
                        help="場供 (リーチ棒の本数, default: 0)")
    parser.add_argument("--target", type=int, default=None,
                        help="対象プレイヤー 0=東家, 1=南家, 2=西家, 3=北家 (default: 最下位)")
    parser.add_argument("--dealer", type=int, default=1,
                        help="現在の親 0=東家, 1=南家, 2=西家, 3=北家 (default: 1=南家)")
    parser.add_argument("--verbose", action="store_true",
                        help="全パターンを表示 (default: 最小条件のみ表示)")

    args = parser.parse_args()
    scores = list(args.scores)
    honba = args.honba
    kyoutaku = args.kyoutaku
    dealer = args.dealer

    # 総和チェック
    total_check = sum(scores) + kyoutaku * 1000
    if total_check != INITIAL_TOTAL:
        print(f"\n  [注意] 点数総和({sum(scores)}) + 場供({kyoutaku*1000}) = {total_check}")
        print(f"  MLeague 標準では 点数 + 場供 = {INITIAL_TOTAL} になるべきです。")
        print(f"  場供を除いた点数合計は {INITIAL_TOTAL - kyoutaku*1000} になるよう調整してください。")
        print(f"  (計算は続行します)\n")

    if args.target is None:
        target = min(range(4), key=lambda i: scores[i])
    else:
        target = args.target

    players = PLAYER_NAMES
    target_name = players[target]
    dealer_name = players[dealer]

    current_rank = get_rank(scores)
    current_uma = get_uma_score(scores)
    current_overall_rank = get_rank(current_uma)
    target_rank = current_overall_rank[target]

    # タイトル表示
    print(f"\n{'='*72}")
    print(f"    MLeague 逆転条件計算機")
    print(f"{'='*72}")
    print(f"\n  南四局 現在の点数:")
    for i in range(4):
        mark = " (親)" if i == dealer else ""
        print(f"    {players[i]}: {scores[i]:>6}点{mark}")
    print(f"   本場: {honba}  場供: {kyoutaku}本")
    total_str = f"   総和: {sum(scores)} + 場供{kyoutaku*1000} = {total_check}"
    if total_check == INITIAL_TOTAL:
        total_str += " (OK)"
    else:
        total_str += f" (標準 {INITIAL_TOTAL} からずれています)"
    print(total_str)
    print(f"   対象: {target_name} (現在 {format_rank(target_rank)})")

    print(f"\n  現在の順位（ウマ込み）:")
    ranked = sorted([(current_uma[i], i) for i in range(4)], key=lambda x: -x[0])
    for pos, (score, idx) in enumerate(ranked):
        print(f"    {pos+1}位: {players[idx]} ({scores[idx]}点 -> ウマ込 {score}点)")

    # シナリオ生成
    print(f"\n{'='*72}")
    print(f"    逆転条件を計算中...")
    print(f"{'='*72}")

    scenarios = generate_scenarios(scores, dealer, target, honba, kyoutaku)
    overtake_conditions = get_overtake_conditions(scenarios, scores, target)

    if not overtake_conditions:
        print(f"\n  [X] {target_name} が逆転できる条件は見つかりませんでした。")
        return

    # 順位別に表示
    for overtaken_rank in sorted(overtake_conditions.keys()):
        sc_list = overtake_conditions[overtaken_rank]

        overtaken_idx = None
        for i in range(4):
            if current_overall_rank[i] == overtaken_rank:
                overtaken_idx = i
                break

        if overtaken_idx is None:
            continue

        overtaken_name = players[overtaken_idx]
        overtaken_score = scores[overtaken_idx]
        overtaken_uma = current_uma[overtaken_idx]

        print(f"\n{'─'*72}")
        print(f"  [*] {format_rank(overtaken_rank)} 逆転 -> {overtaken_name} "
              f"({overtaken_score}点, ウマ込 {overtaken_uma}点)")
        print(f"{'─'*72}")

        min_scenarios = find_min_scenarios(sc_list)
        print(f"\n  [最小条件]:")
        for sc in min_scenarios:
            print_scenario(sc, scores, target, dealer, overtaken_idx)

        if args.verbose:
            seen = set()
            deduped = []
            for sc in sorted(sc_list, key=lambda s: (s['han'], s['fu'])):
                if sc['is_mangan_up']:
                    key = (sc['win_type'], sc['dealt_by'], sc['total'])
                else:
                    key = (sc['han'], sc['fu'], sc['win_type'], sc['dealt_by'])
                if key in seen:
                    continue
                seen.add(key)
                deduped.append(sc)

            print(f"\n  [全 {len(deduped)} パターン(重複排除後)]:")
            for sc in deduped:
                if sc['win_type'] == 'ツモ':
                    win_display = "ツモ"
                else:
                    win_display = f"ロン({players[sc['dealt_by']]})"

                new_uma = sc['new_uma_scores']
                new_overall_rank = get_rank(new_uma)
                target_new_rank = new_overall_rank[target] + 1
                target_final = new_uma[target]
                overtaken_final = new_uma[overtaken_idx]
                diff = target_final - overtaken_final

                print(f"    {sc['level']:>12s}  {win_display:>12s}  "
                      f"{sc['total']:>5d}点  ->  {target_name}: {target_new_rank}位  "
                      f"({target_final} vs {overtaken_final} diff={diff:+.0f})")

    # サマリー
    print(f"\n{'='*72}")
    print(f"  サマリー")
    print(f"{'='*72}")
    for overtaken_rank in sorted(overtake_conditions.keys()):
        sc_list = overtake_conditions[overtaken_rank]
        min_sc = find_min_scenarios(sc_list)
        if min_sc:
            best = min_sc[0]
            for i in range(4):
                if current_overall_rank[i] == overtaken_rank:
                    overtaken_name = players[i]
                    break
            min_total = min(s['total'] for s in min_sc)
            print(f"  {format_rank(overtaken_rank)}  {overtaken_name} を逆転: "
                  f"{best['level']} {best['win_type']} "
                  f"({min_total}点) 以上")

    print()


if __name__ == "__main__":
    main()