"""
2048 小游戏 — 简洁美观的桌面版
使用 tkinter 实现，支持键盘方向键和触屏滑动。
"""
import tkinter as tk
import random
import colorsys

# ---------- 颜色配置 ----------
BG_COLOR = "#faf8ef"
EMPTY_COLOR = "#cdc1b4"
FONT_COLOR = "#776e65"
TILE_COLORS = {
    0:      {"bg": "#cdc1b4", "fg": "#776e65"},
    2:      {"bg": "#eee4da", "fg": "#776e65"},
    4:      {"bg": "#ede0c8", "fg": "#776e65"},
    8:      {"bg": "#f2b179", "fg": "#f9f6f2"},
    16:     {"bg": "#f59563", "fg": "#f9f6f2"},
    32:     {"bg": "#f67c5f", "fg": "#f9f6f2"},
    64:     {"bg": "#f65e3b", "fg": "#f9f6f2"},
    128:    {"bg": "#edcf72", "fg": "#f9f6f2"},
    256:    {"bg": "#edcc61", "fg": "#f9f6f2"},
    512:    {"bg": "#edc850", "fg": "#f9f6f2"},
    1024:   {"bg": "#edc53f", "fg": "#f9f6f2"},
    2048:   {"bg": "#edc22e", "fg": "#f9f6f2"},
    4096:   {"bg": "#3c3a32", "fg": "#f9f6f2"},
    8192:   {"bg": "#3c3a32", "fg": "#f9f6f2"},
}

# 字号映射表：根据数字位数自动选择合适字号
FONT_SIZES = {
    1: 48,    # 1 位数字 (2,4,8)
    2: 44,    # 2 位数字 (16,32,64)
    3: 36,    # 3 位数字 (128,256,512)
    4: 28,    # 4 位数字 (1024,2048,4096,8192)
    5: 22,    # 5 位数字 (16384,32768)
    6: 18,    # 6 位数字
    7: 14,    # 7 位数字
}


class Game2048:
    """2048 游戏核心逻辑 + UI"""
    SIZE = 4
    CELL_SIZE = 100
    CELL_PAD = 8
    BOARD_W = SIZE * CELL_SIZE + (SIZE + 1) * CELL_PAD

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("2048")
        self.root.resizable(False, False)
        self.root.configure(bg=BG_COLOR)

        # 数据
        self.board = [[0] * self.SIZE for _ in range(self.SIZE)]
        self.score = 0
        self._over = False
        self._won = False
        self.keep_playing = False

        self._setup_ui()
        self._spawn()
        self._spawn()
        self._update_ui()

        # 键盘事件
        self.root.bind("<Key>", self._on_key)
        self.root.bind("<Up>", lambda e: self._move(0))
        self.root.bind("<Down>", lambda e: self._move(1))
        self.root.bind("<Left>", lambda e: self._move(2))
        self.root.bind("<Right>", lambda e: self._move(3))

        # 触屏滑动
        self._start_x = self._start_y = 0
        self.root.bind("<Button-1>", self._on_touch_start)
        self.root.bind("<ButtonRelease-1>", self._on_touch_end)

        self.root.mainloop()

    # ------------------------------------------------------------------
    # UI 布局
    # ------------------------------------------------------------------
    def _setup_ui(self):
        # 标题行
        top = tk.Frame(self.root, bg=BG_COLOR)
        top.pack(pady=(20, 10), padx=20, fill="x")

        tk.Label(top, text="2048", font=("Helvetica", 40, "bold"),
                 fg="#776e65", bg=BG_COLOR).pack(side="left")

        score_frame = tk.Frame(top, bg="#bbada0", bd=0, relief="flat",
                               padx=12, pady=6, highlightthickness=0)
        score_frame.pack(side="right")
        self.score_label = tk.Label(score_frame, text="分数\n0",
                                    font=("Helvetica", 12, "bold"),
                                    fg="white", bg="#bbada0", justify="center")
        self.score_label.pack()

        # 状态提示
        self.msg_label = tk.Label(self.root, text="", font=("Helvetica", 14, "bold"),
                                  fg="#f67c5f", bg=BG_COLOR)
        self.msg_label.pack(pady=(0, 8))

        # 棋盘
        board_frame = tk.Frame(self.root, bg="#bbada0",
                               width=self.BOARD_W, height=self.BOARD_W)
        board_frame.pack(padx=20, pady=(0, 20))
        board_frame.pack_propagate(False)

        self.cells = [[None] * self.SIZE for _ in range(self.SIZE)]
        for r in range(self.SIZE):
            for c in range(self.SIZE):
                x = self.CELL_PAD + c * (self.CELL_SIZE + self.CELL_PAD)
                y = self.CELL_PAD + r * (self.CELL_SIZE + self.CELL_PAD)
                # 直接用 Label 并设置固定大小，使数字填满整个格子
                label = tk.Label(
                    board_frame,
                    text="",
                    font=("Helvetica", 48, "bold"),
                    bg=EMPTY_COLOR,
                    fg=FONT_COLOR,
                    width=self.CELL_SIZE // 10,  # 用字符宽度近似
                    height=self.CELL_SIZE // 28,
                    anchor="center"
                )
                label.place(x=x, y=y, width=self.CELL_SIZE, height=self.CELL_SIZE)
                self.cells[r][c] = label

        # 底部按钮
        btn_frame = tk.Frame(self.root, bg=BG_COLOR)
        btn_frame.pack(pady=(0, 20))
        tk.Button(btn_frame, text="新游戏", font=("Helvetica", 14, "bold"),
                  bg="#8f7a66", fg="white", bd=0, padx=20, pady=6,
                  activebackground="#9f8b76", cursor="hand2",
                  command=self._reset).pack()

    # ------------------------------------------------------------------
    # 更新显示
    # ------------------------------------------------------------------
    def _tile_color(self, value):
        if value in TILE_COLORS:
            return TILE_COLORS[value]["bg"], TILE_COLORS[value]["fg"]
        # 超过 8192 的颜色渐变
        level = value.bit_length()
        hue = (level * 0.05) % 1.0
        r, g, b = colorsys.hsv_to_rgb(hue, 0.6, 0.85)
        bg = f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"
        return bg, "#f9f6f2"

    def _font_size(self, value):
        """根据数字位数返回合适字号"""
        if value == 0:
            return 48
        digits = len(str(value))
        return FONT_SIZES.get(digits, 12)

    def _update_ui(self):
        """刷新棋盘显示"""
        for r in range(self.SIZE):
            for c in range(self.SIZE):
                val = self.board[r][c]
                bg, fg = self._tile_color(val)
                label = self.cells[r][c]
                fs = self._font_size(val)
                label.config(
                    text=str(val) if val else "",
                    bg=bg,
                    fg=fg,
                    font=("Helvetica", fs, "bold")
                )
        self.score_label.config(text=f"分数\n{self.score}")

    def _show_message(self, text, color="#f67c5f"):
        self.msg_label.config(text=text, fg=color)

    def _clear_message(self):
        self.msg_label.config(text="")

    # ------------------------------------------------------------------
    # 核心逻辑
    # ------------------------------------------------------------------
    def _spawn(self):
        """在空白位置随机生成 2 (90%) 或 4 (10%)"""
        empty = [(r, c) for r in range(self.SIZE) for c in range(self.SIZE)
                 if self.board[r][c] == 0]
        if not empty:
            return
        r, c = random.choice(empty)
        self.board[r][c] = 2 if random.random() < 0.9 else 4

    @staticmethod
    def _slide(row):
        """将一行非零数向左滑动并合并"""
        nums = [x for x in row if x]
        merged = []
        skip = False
        for i in range(len(nums)):
            if skip:
                skip = False
                continue
            if i + 1 < len(nums) and nums[i] == nums[i + 1]:
                merged.append(nums[i] * 2)
                skip = True
            else:
                merged.append(nums[i])
        merged += [0] * (len(row) - len(merged))
        return merged

    def _move(self, direction):
        """0上 1下 2左 3右"""
        if self._over:
            return

        old = [row[:] for row in self.board]
        if direction == 0:      # 上
            for c in range(self.SIZE):
                col = [self.board[r][c] for r in range(self.SIZE)]
                col = self._slide(col)
                for r in range(self.SIZE):
                    self.board[r][c] = col[r]
        elif direction == 1:    # 下
            for c in range(self.SIZE):
                col = [self.board[r][c] for r in range(self.SIZE)][::-1]
                col = self._slide(col)[::-1]
                for r in range(self.SIZE):
                    self.board[r][c] = col[r]
        elif direction == 2:    # 左
            for r in range(self.SIZE):
                self.board[r] = self._slide(self.board[r])
        elif direction == 3:    # 右
            for r in range(self.SIZE):
                self.board[r] = self._slide(self.board[r][::-1])[::-1]

        if self.board == old:
            return

        # 计算分数增量
        for r in range(self.SIZE):
            for c in range(self.SIZE):
                if self.board[r][c] != old[r][c] and self.board[r][c] != 0:
                    if old[r][c] != 0 and old[r][c] != self.board[r][c]:
                        self.score += self.board[r][c]

        self._spawn()
        self._update_ui()

        # 检查胜利
        if not self._won and any(2048 in row for row in self.board):
            self._won = True
            if not self.keep_playing:
                self._show_message("🎉 你赢了！继续按方向键可继续玩", "#776e65")

        # 检查是否可继续
        if self._is_game_over():
            self._over = True
            self._show_message("💀 游戏结束！点击「新游戏」重新开始", "#e74c3c")

    def _is_game_over(self):
        """判断是否无空位且无法合并"""
        if any(0 in row for row in self.board):
            return False
        for r in range(self.SIZE):
            for c in range(self.SIZE):
                val = self.board[r][c]
                if c + 1 < self.SIZE and self.board[r][c + 1] == val:
                    return False
                if r + 1 < self.SIZE and self.board[r + 1][c] == val:
                    return False
        return True

    def _reset(self):
        self.board = [[0] * self.SIZE for _ in range(self.SIZE)]
        self.score = 0
        self._over = False
        self._won = False
        self.keep_playing = False
        self._clear_message()
        self._spawn()
        self._spawn()
        self._update_ui()

    # ------------------------------------------------------------------
    # 事件处理
    # ------------------------------------------------------------------
    def _on_key(self, event):
        key = event.keysym
        mapping = {"Up": 0, "Down": 1, "Left": 2, "Right": 3}
        if key in mapping:
            self._move(mapping[key])

    def _on_touch_start(self, event):
        self._start_x = event.x_root
        self._start_y = event.y_root

    def _on_touch_end(self, event):
        dx = event.x_root - self._start_x
        dy = event.y_root - self._start_y
        threshold = 30
        if abs(dx) < threshold and abs(dy) < threshold:
            return
        if abs(dx) > abs(dy):
            self._move(2 if dx < 0 else 3)   # 左 / 右
        else:
            self._move(0 if dy < 0 else 1)   # 上 / 下


if __name__ == "__main__":
    Game2048()