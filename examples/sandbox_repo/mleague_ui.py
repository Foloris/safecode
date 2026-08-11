#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MLeague 逆转条件计算器 - GUI版
两个模式:
  1) 当局模式: 仅看当前局点数，不计马点
  2) 总分模式: 对局外积分 + 本局MLeague积分(含马点，马点基于最终点位)
"""

import tkinter as tk
from tkinter import ttk, messagebox
import sys
from mleague_core import *

# ============================================================
# GUI
# ============================================================

class MLeagueCalculatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MLeague 逆转条件计算器")
        self.root.geometry("1100x820")
        self.root.minsize(950, 700)

        self.main_frame = ttk.Frame(root, padding="15")
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(self.main_frame, text="MLeague 逆转条件计算器",
                 font=("Microsoft YaHei", 16, "bold"), fg="#1565C0").pack(pady=(0, 5))
        tk.Label(self.main_frame, text="选择模式: 当局模式(仅看点数的位次) / 总分模式(含马点+对局外积分)",
                 font=("Microsoft YaHei", 9), fg="#616161").pack(pady=(0, 8))

        self.create_input_section()

        btn_frame = ttk.Frame(self.main_frame)
        btn_frame.pack(pady=6)
        tk.Button(btn_frame, text="开 始 计 算", command=self.calculate,
                  font=("Microsoft YaHei", 12, "bold"),
                  bg="#2196F3", fg="white", padx=30, pady=6,
                  activebackground="#1976D2", activeforeground="white",
                  relief=tk.RAISED, bd=2, cursor="hand2").pack()

        self.create_result_section()

        self.status_var = tk.StringVar(value="准备就绪")
        tk.Label(root, textvariable=self.status_var, relief=tk.SUNKEN,
                 anchor=tk.W, font=("Microsoft YaHei", 9)).pack(side=tk.BOTTOM, fill=tk.X)

        self.set_default_values()
        for v in self.point_vars:
            v.trace_add("write", lambda *a: self.validate_input())
        for v in self.base_vars:
            v.trace_add("write", lambda *a: self.validate_input())
        self.kyoutaku_var.trace_add("write", lambda *a: self.validate_input())
        self.mode_var.trace_add("write", lambda *a: self.on_mode_change())

    def create_input_section(self):
        f = tk.LabelFrame(self.main_frame, text="输入参数", font=("Microsoft YaHei", 10, "bold"),
                          padx=15, pady=10)
        f.pack(fill=tk.X, pady=(0, 6))

        # 模式选择
        mode_frame = ttk.Frame(f)
        mode_frame.pack(fill=tk.X, pady=(0, 8))
        tk.Label(mode_frame, text="计算模式:", font=("Microsoft YaHei", 10, "bold")).pack(side=tk.LEFT, padx=(0, 10))
        self.mode_var = tk.StringVar(value="当局模式")
        ttk.Combobox(mode_frame, textvariable=self.mode_var,
                     values=["当局模式", "总分模式(含马点)"],
                     state="readonly", width=20, font=("Microsoft YaHei", 10)).pack(side=tk.LEFT)

        # 第一行: 对局外积分
        self.base_frame = tk.LabelFrame(f, text="对局外MLeague积分(总分模式使用)", font=("Microsoft YaHei", 9),
                                         padx=8, pady=5)
        self.base_frame.pack(fill=tk.X, pady=(0, 6))

        self.base_vars = []
        colors = ["#E53935", "#43A047", "#1E88E5", "#FB8C00"]
        base_inner = ttk.Frame(self.base_frame)
        base_inner.pack(fill=tk.X)
        for i in range(4):
            frame = ttk.Frame(base_inner)
            frame.pack(side=tk.LEFT, padx=5, expand=True)
            tk.Label(frame, text=PLAYER_NAMES[i], font=("Microsoft YaHei", 10, "bold"),
                     fg=colors[i]).pack(anchor=tk.W)
            var = tk.StringVar(value="0.0")
            entry = tk.Entry(frame, textvariable=var, width=10,
                            font=("Microsoft YaHei", 12), justify=tk.CENTER,
                            relief=tk.SOLID, bd=1, state=tk.DISABLED)
            entry.pack(pady=(2, 0))
            self.base_vars.append(var)

        # 第二行: 当前对局点数
        sf2 = ttk.Frame(f)
        sf2.pack(fill=tk.X, pady=(0, 6))
        tk.Label(sf2, text="当前对局点数(南四局终局时):", font=("Microsoft YaHei", 10, "bold")).grid(
            row=0, column=0, columnspan=4, sticky=tk.W, pady=(0, 4))

        self.point_vars = []
        for i in range(4):
            frame = ttk.Frame(sf2)
            frame.grid(row=1, column=i, padx=5)
            tk.Label(frame, text=PLAYER_NAMES[i], font=("Microsoft YaHei", 10, "bold"),
                     fg=colors[i]).pack(anchor=tk.W)
            var = tk.StringVar(value="25000")
            tk.Entry(frame, textvariable=var, width=10,
                    font=("Microsoft YaHei", 12), justify=tk.CENTER,
                    relief=tk.SOLID, bd=1).pack(pady=(2, 0))
            self.point_vars.append(var)

        # 总分校验
        self.total_label = tk.Label(f, text="", font=("Microsoft YaHei", 9, "bold"), anchor=tk.W)
        self.total_label.pack(fill=tk.X, pady=(0, 4))

        # 第三行
        mf = ttk.Frame(f)
        mf.pack(fill=tk.X, pady=(0, 6))
        tk.Label(mf, text="本场:", font=("Microsoft YaHei", 10)).grid(row=0, column=0, sticky=tk.W, padx=(0, 3))
        self.honba_var = tk.StringVar(value="0")
        ttk.Spinbox(mf, from_=0, to=10, textvariable=self.honba_var,
                     width=5, font=("Microsoft YaHei", 11)).grid(row=0, column=1, sticky=tk.W, padx=(0, 12))
        tk.Label(mf, text="场供:", font=("Microsoft YaHei", 10)).grid(row=0, column=2, sticky=tk.W, padx=(0, 3))
        self.kyoutaku_var = tk.StringVar(value="0")
        ttk.Spinbox(mf, from_=0, to=10, textvariable=self.kyoutaku_var,
                     width=5, font=("Microsoft YaHei", 11)).grid(row=0, column=3, sticky=tk.W, padx=(0, 12))
        tk.Label(mf, text="庄家:", font=("Microsoft YaHei", 10)).grid(row=0, column=4, sticky=tk.W, padx=(0, 3))
        self.dealer_var = tk.StringVar(value="北家(3)")
        ttk.Combobox(mf, textvariable=self.dealer_var,
                     values=["东家(0)", "南家(1)", "西家(2)", "北家(3)"],
                     state="readonly", width=10, font=("Microsoft YaHei", 10)).grid(row=0, column=5, sticky=tk.W)

        # 第四行
        bf = ttk.Frame(f)
        bf.pack(fill=tk.X)
        tk.Label(bf, text="目标玩家:", font=("Microsoft YaHei", 10)).grid(row=0, column=0, sticky=tk.W, padx=(0, 8))
        self.target_var = tk.StringVar(value="自动(最下位)")
        ttk.Combobox(bf, textvariable=self.target_var,
                     values=["自动(最下位)", "东家(0)", "南家(1)", "西家(2)", "北家(3)"],
                     state="readonly", width=12, font=("Microsoft YaHei", 10)).grid(row=0, column=1, sticky=tk.W, padx=(0, 18))
        tk.Label(bf, text="要逆转的对手:", font=("Microsoft YaHei", 10)).grid(row=0, column=2, sticky=tk.W, padx=(0, 8))
        self.overtake_var = tk.StringVar(value="自动(当前1位)")
        ttk.Combobox(bf, textvariable=self.overtake_var,
                     values=["自动(当前1位)", "自动(当前2位)", "自动(当前3位)",
                             "东家(0)", "南家(1)", "西家(2)", "北家(3)"],
                     state="readonly", width=15, font=("Microsoft YaHei", 10)).grid(row=0, column=3, sticky=tk.W)

    def create_result_section(self):
        self.notebook = ttk.Notebook(self.main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        tab1 = ttk.Frame(self.notebook)
        self.notebook.add(tab1, text="逆转条件")
        self.result_text = tk.Text(tab1, wrap=tk.WORD, font=("Microsoft YaHei", 10),
                                   bg="#FAFAFA", fg="#212121", padx=12, pady=10, state=tk.DISABLED)
        sb = ttk.Scrollbar(tab1, orient=tk.VERTICAL, command=self.result_text.yview)
        self.result_text.configure(yscrollcommand=sb.set)
        self.result_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        tab2 = ttk.Frame(self.notebook)
        self.notebook.add(tab2, text="说明")
        self.info_text = tk.Text(tab2, wrap=tk.WORD, font=("Microsoft YaHei", 10),
                                 bg="#FAFAFA", fg="#212121", padx=12, pady=10, state=tk.DISABLED)
        sb2 = ttk.Scrollbar(tab2, orient=tk.VERTICAL, command=self.info_text.yview)
        self.info_text.configure(yscrollcommand=sb2.set)
        self.info_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb2.pack(side=tk.RIGHT, fill=tk.Y)

    def set_default_values(self):
        for v in self.base_vars:
            v.set("0.0")
        self.point_vars[0].set("30000")
        self.point_vars[1].set("25000")
        self.point_vars[2].set("24000")
        self.point_vars[3].set("21000")
        self.honba_var.set("0")
        self.kyoutaku_var.set("0")
        self.dealer_var.set("北家(3)")
        self.target_var.set("自动(最下位)")
        self.overtake_var.set("自动(当前1位)")
        self.mode_var.set("当局模式")
        self.on_mode_change()
        self.validate_input()

    def on_mode_change(self):
        mode = self.mode_var.get()
        for child in self.base_frame.winfo_children():
            if isinstance(child, ttk.Frame):
                for sub in child.winfo_children():
                    if isinstance(sub, ttk.Frame):
                        for c in sub.winfo_children():
                            if isinstance(c, tk.Entry):
                                c.configure(state=tk.NORMAL if mode == "总分模式(含马点)" else tk.DISABLED)

    def validate_input(self):
        try:
            pts = [int(v.get()) for v in self.point_vars]
            kyoutaku = int(self.kyoutaku_var.get())
            total = sum(pts) + kyoutaku * 1000
            if total == INITIAL_TOTAL:
                self.total_label.config(text="✔ 对局总分(%d) + 场供(%d) = %d  合法" % (
                    sum(pts), kyoutaku * 1000, INITIAL_TOTAL), fg="#2E7D32", bg="#E8F5E9")
            else:
                self.total_label.config(text="✘ 总分(%d) + 场供(%d) = %d  ≠  %d" % (
                    sum(pts), kyoutaku * 1000, total, INITIAL_TOTAL),
                    fg="#C62828", bg="#FFEBEE")
        except:
            self.total_label.config(text="", fg="black", bg="SystemButtonFace")

    def get_int_values(self):
        try:
            base_scores = [float(v.get()) for v in self.base_vars]
            pts = [int(v.get()) for v in self.point_vars]
            honba = int(self.honba_var.get())
            kyoutaku = int(self.kyoutaku_var.get())
            dealer = int(self.dealer_var.get().split("(")[1].rstrip(")"))
            mode = self.mode_var.get()

            # 当前对局点数排名
            pts_rank = get_rank(pts)

            if mode == "总分模式(含马点)":
                # 位次由当前对局点数决定(马点未应用)
                overall_rank = pts_rank
            else:
                overall_rank = pts_rank

            ts = self.target_var.get()
            if ts == "自动(最下位)":
                target = min(range(4), key=lambda i: pts[i])
            else:
                target = int(ts.split("(")[1].rstrip(")"))

            os_ = self.overtake_var.get()
            if os_ == "自动(当前1位)":
                overtake = next(i for i in range(4) if overall_rank[i] == 0)
            elif os_ == "自动(当前2位)":
                overtake = next(i for i in range(4) if overall_rank[i] == 1)
            elif os_ == "自动(当前3位)":
                overtake = next(i for i in range(4) if overall_rank[i] == 2)
            else:
                overtake = int(os_.split("(")[1].rstrip(")"))

            if target == overtake:
                raise ValueError("目标玩家和逆转对手不能是同一人")

            total = sum(pts) + kyoutaku * 1000
            if total != INITIAL_TOTAL:
                if not messagebox.askyesno("总分校验",
                    "对局总分(%d) + 场供(%d) = %d\n标准应为 %d。是否继续？" % (
                        sum(pts), kyoutaku * 1000, total, INITIAL_TOTAL)):
                    return None
            return base_scores, pts, pts_rank, honba, kyoutaku, dealer, target, overtake, mode
        except ValueError as e:
            messagebox.showerror("输入错误", str(e) if str(e) else "请正确输入数值")
            return None

    def _ins(self, tw, text, tag=None):
        tw.insert(tk.END, text, tag)

    def calculate(self):
        v = self.get_int_values()
        if v is None: return
        base_scores, pts, pts_rank, honba, kyoutaku, dealer, target, overtake, mode = v

        for tw in (self.result_text, self.info_text):
            tw.configure(state=tk.NORMAL)
            tw.delete(1.0, tk.END)

        self.status_var.set("计算中...")
        self.root.update()

        for tw in (self.result_text, self.info_text):
            for tag, fg, font in [
                ("H", "#1565C0", ("Microsoft YaHei", 13, "bold")),
                ("S", "#E65100", ("Microsoft YaHei", 11, "bold")),
                ("M", "#2E7D32", ("Microsoft YaHei", 10, "bold")),
                ("N", "#212121", ("Microsoft YaHei", 10)),
                ("B", "#C62828", ("Microsoft YaHei", 10, "bold")),
                ("I", "#616161", ("Microsoft YaHei", 9)),
                ("O", "#2E7D32", ("Microsoft YaHei", 10, "bold")),
                ("X", "#C62828", ("Microsoft YaHei", 10, "bold")),
            ]:
                tw.tag_configure(tag, font=font, foreground=fg)

        scenarios = generate_scenarios(pts, dealer, target, honba, kyoutaku)

        t_name = PLAYER_NAMES[target]
        o_name = PLAYER_NAMES[overtake]
        t_rank = pts_rank[target]
        o_rank = pts_rank[overtake]

        # ---- 当前状态 ----
        if mode == "总分模式(含马点)":
            # 当前: 仅显示对局点数+对局外积分, 不包含马点(马点是在终局后计算)
            # 终局后才计算: 本局MLeague积分 = (点数 - 30000)/1000 + 马点(基于终局点数的排名)
            # 所以当前仅显示"对局外积分 + (点数-30000)/1000"作为临时得分
            temp_t = base_scores[target] + (pts[target] - 30000) / 1000.0
            temp_o = base_scores[overtake] + (pts[overtake] - 30000) / 1000.0
        else:
            temp_t = pts[target]
            temp_o = pts[overtake]

        tw = self.result_text
        self._ins(tw, "模式: %s\n\n" % mode, "H")

        # 当前排名
        self._ins(tw, "当前对局点数排名:\n", "S")
        for pos in range(4):
            idx = [i for i in range(4) if pts_rank[i] == pos][0]
            mark = " ←目标" if idx == target else (" ←对手" if idx == overtake else "")
            if mode == "总分模式(含马点)":
                base_part = " (对局外%+.1f)" % base_scores[idx]
            else:
                base_part = ""
            self._ins(tw, "  %d位: %s %d点%s%s\n" % (
                pos + 1, PLAYER_NAMES[idx], pts[idx], base_part, mark), "N")
        self._ins(tw, "\n", "N")

        self._ins(tw, "目标: %s(第%d位)  →  逆转: %s(第%d位)\n" % (
            t_name, t_rank + 1, o_name, o_rank + 1), "H")

        if mode == "总分模式(含马点)":
            self._ins(tw, "对局外积分: %s %+.1f  %s %+.1f\n" % (
                t_name, base_scores[target], o_name, base_scores[overtake]), "N")
            self._ins(tw, "当前临时得分(不含马点): %s %.1f  %s %.1f  (差距 %.1f)\n" % (
                t_name, temp_t, o_name, temp_o, temp_o - temp_t), "N")
            self._ins(tw, "※ 马点将在终局后根据最终排名计算\n\n", "B")
        else:
            self._ins(tw, "当前: %s %d点  %s %d点  (差距 %d点)\n\n" % (
                t_name, pts[target], o_name, pts[overtake], pts[overtake] - pts[target]), "B")

        self._ins(tw, "本场=%d  场供=%d本\n\n" % (honba, kyoutaku), "N")

        # ---- 定义逆转条件函数 ----
        if mode == "总分模式(含马点)":
            # 逆转条件: 对局外积分 + 最终MLeague积分(含马点) > 对手
            # 最终MLeague积分 = (最终点数 - 30000)/1000 + 马点(基于最终排名)
            # s.new_rank 是基于新点数的排名, 马点以此计算
            def can_overtake(s):
                t_final = base_scores[target] + mleague_ml(s.new_scores[target], s.new_rank[target])
                o_final = base_scores[overtake] + mleague_ml(s.new_scores[overtake], s.new_rank[overtake])
                return t_final > o_final

            def format_result(s):
                t_ml = mleague_ml(s.new_scores[target], s.new_rank[target])
                o_ml = mleague_ml(s.new_scores[overtake], s.new_rank[overtake])
                t_final = base_scores[target] + t_ml
                o_final = base_scores[overtake] + o_ml
                return "  逆转后总分: %s %.1f (本局%+.1f)  %s %.1f (本局%+.1f)  差%.1f\n" % (
                    t_name, t_final, t_ml, o_name, o_final, o_ml, t_final - o_final)
        else:
            def can_overtake(s):
                return s.new_scores[target] > s.new_scores[overtake]

            def format_result(s):
                return "  逆转后: %s %d点  %s %d点  差%d点\n" % (
                    t_name, s.new_scores[target], o_name, s.new_scores[overtake],
                    s.new_scores[target] - s.new_scores[overtake])

        # ---- 分组查找 ----
        groups = {'自摸': []}
        for i in range(4):
            if i != target:
                groups['直击' + PLAYER_NAMES[i]] = []

        for s in scenarios:
            if s.win_type == '自摸' and can_overtake(s):
                groups['自摸'].append(s)
            elif s.win_type == '直击':
                key = '直击' + PLAYER_NAMES[s.dealt_by]
                if key in groups and can_overtake(s):
                    groups[key].append(s)

        for lbl, valid in groups.items():
            if not valid:
                self._ins(tw, "【%s】不可能\n\n" % lbl, "X")
                continue

            best = find_min_scenario(valid)
            self._ins(tw, "【%s】最小: %s  收入%d点\n" % (lbl, best.level, best.total), "O")

            # 逆转后得分
            self._ins(tw, format_result(best), "N")

            summary = get_han_fu_summary(valid)
            self._ins(tw, "  条件: " + summary + "\n\n", "N")

        # ===== 说明 =====
        tw2 = self.info_text
        self._ins(tw2, "模式说明:\n\n", "H")
        self._ins(tw2, "【当局模式】\n", "B")
        self._ins(tw2, "  位次由当前对局点数决定\n", "N")
        self._ins(tw2, "  逆转条件: 目标点数 > 对手点数\n", "N")
        self._ins(tw2, "  不计算马点，不考虑对局外积分\n\n", "N")
        self._ins(tw2, "【总分模式(含马点)】\n", "B")
        self._ins(tw2, "  总分 = 对局外积分 + 本局MLeague积分\n", "N")
        self._ins(tw2, "  本局MLeague积分 = (点数 - 30000)/1000 + 马点\n", "N")
        self._ins(tw2, "  马点(基于终局点数排名): 1位+15.0, 2位+5.0, 3位-5.0, 4位-15.0\n", "N")
        self._ins(tw2, "  逆转条件: 目标总分 > 对手总分\n", "N")
        self._ins(tw2, "  ※ 马点随终局排名变化，逆转过程可能改变排名\n\n", "B")

        self._ins(tw2, "点数计算规则:\n\n", "H")
        self._ins(tw2, "  合法符数: 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120\n", "N")
        self._ins(tw2, "  翻数: 1~13翻\n", "N")
        self._ins(tw2, "  基本点 = 符数×2^(翻数+2), ≥2000按满贯\n", "N")
        self._ins(tw2, "  5翻+: 满贯(5) / 跳满(6-7) / 倍满(8-10) / 三倍满(11-12) / 役满(13+)\n", "N")
        self._ins(tw2, "  自摸: 庄家支付为子家2倍, 100点切り上げ\n", "N")
        self._ins(tw2, "  本场: 直击放铳者多付本场×300, 自摸各家多付本场×100\n", "N")
        self._ins(tw2, "  场供(立直棒): 和了者获得本数×1000点\n", "N")

        self._finish_result()

    def _finish_result(self):
        for tw in (self.result_text, self.info_text):
            tw.configure(state=tk.DISABLED)
        self.status_var.set("计算完成")


# ============================================================
def main():
    if len(sys.argv) > 1 and sys.argv[1] != '--gui':
        from mleague_calc import main as cli_main
        cli_main()
        return
    root = tk.Tk()
    MLeagueCalculatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()