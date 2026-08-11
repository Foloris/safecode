"""
Classic Tetris game built with Python's tkinter.
Supports keyboard controls, score/level tracking, next piece preview, and ghost piece.
"""

import tkinter as tk
import random

# -----------------------------------------------
#  Constants
# -----------------------------------------------
COLS = 10
ROWS = 20
CELL_SIZE = 30
PREVIEW_CELL = 22

# Original shape definitions (piece name -> matrix)
SHAPE_DEFS = {
    'I': [[1, 1, 1, 1]],
    'O': [[1, 1],
          [1, 1]],
    'T': [[0, 1, 0],
          [1, 1, 1]],
    'S': [[0, 1, 1],
          [1, 1, 0]],
    'Z': [[1, 1, 0],
          [0, 1, 1]],
    'J': [[1, 0, 0],
          [1, 1, 1]],
    'L': [[0, 0, 1],
          [1, 1, 1]],
}

COLORS = {
    'I': '#00f0f0',
    'O': '#f0f000',
    'T': '#a000f0',
    'S': '#00f000',
    'Z': '#f00000',
    'J': '#0000f0',
    'L': '#f0a000',
}

SCORE_TABLE = {1: 100, 2: 300, 3: 500, 4: 800}
LINES_PER_LEVEL = 10


def get_delay(level):
    delays = [800, 720, 630, 550, 470, 380, 300, 220, 140, 100, 80, 60, 50, 40, 30]
    if level < len(delays):
        return delays[level]
    return 30


def rotate_shape(shape):
    """Rotate a shape matrix 90° clockwise."""
    return [list(row) for row in zip(*shape[::-1])]


def shape_dims(shape):
    return len(shape[0]), len(shape)


# -----------------------------------------------
#  Tetris Game Logic
# -----------------------------------------------
class Tetris:
    def __init__(self):
        self.reset()

    def reset(self):
        self.board = [[None] * COLS for _ in range(ROWS)]
        self.score = 0
        self.level = 0
        self.lines_cleared = 0
        self.game_over = False
        self.bag = []
        self.next_piece_name = None
        self.next_shape = None
        # Current piece state
        self.piece_name = None
        self.shape = None      # actual matrix (may be rotated)
        self.x = 0
        self.y = 0
        self._fill_bag()
        self._spawn_piece()

    def _fill_bag(self):
        if not self.bag:
            self.bag = list(SHAPE_DEFS.keys())
            random.shuffle(self.bag)

    def _next_from_bag(self):
        self._fill_bag()
        return self.bag.pop()

    def _spawn_piece(self):
        if self.next_piece_name is None:
            self.next_piece_name = self._next_from_bag()
            self.next_shape = SHAPE_DEFS[self.next_piece_name]

        self.piece_name = self.next_piece_name
        self.shape = self.next_shape
        self.next_piece_name = self._next_from_bag()
        self.next_shape = SHAPE_DEFS[self.next_piece_name]

        w, h = shape_dims(self.shape)
        self.x = COLS // 2 - w // 2
        self.y = 0

        if self._collides(self.shape, self.x, self.y):
            self.game_over = True

    def _collides(self, shape, x, y):
        for row_idx, row in enumerate(shape):
            for col_idx, cell in enumerate(row):
                if cell:
                    bx = x + col_idx
                    by = y + row_idx
                    if bx < 0 or bx >= COLS or by >= ROWS:
                        return True
                    if by >= 0 and self.board[by][bx] is not None:
                        return True
        return False

    def _lock_piece(self):
        for row_idx, row in enumerate(self.shape):
            for col_idx, cell in enumerate(row):
                if cell:
                    bx = self.x + col_idx
                    by = self.y + row_idx
                    if 0 <= by < ROWS and 0 <= bx < COLS:
                        self.board[by][bx] = self.piece_name
        self._clear_lines()
        self._spawn_piece()

    def _clear_lines(self):
        full_rows = [r for r in range(ROWS) if all(self.board[r][c] is not None for c in range(COLS))]
        if not full_rows:
            return
        for r in full_rows:
            del self.board[r]
            self.board.insert(0, [None] * COLS)
        count = len(full_rows)
        self.lines_cleared += count
        self.level = self.lines_cleared // LINES_PER_LEVEL
        self.score += SCORE_TABLE.get(count, 0) * (self.level + 1)

    def move_left(self):
        if self.game_over:
            return
        if not self._collides(self.shape, self.x - 1, self.y):
            self.x -= 1

    def move_right(self):
        if self.game_over:
            return
        if not self._collides(self.shape, self.x + 1, self.y):
            self.x += 1

    def move_down(self):
        if self.game_over:
            return False
        if not self._collides(self.shape, self.x, self.y + 1):
            self.y += 1
            return True
        self._lock_piece()
        return False

    def hard_drop(self):
        if self.game_over:
            return
        while not self._collides(self.shape, self.x, self.y + 1):
            self.y += 1
        self._lock_piece()

    def rotate(self):
        if self.game_over:
            return
        rotated = rotate_shape(self.shape)
        # Try wall kicks: 0, ±1, ±2
        for dx in [0, -1, 1, -2, 2]:
            if not self._collides(rotated, self.x + dx, self.y):
                self.shape = rotated
                self.x += dx
                return

    def get_ghost_y(self):
        y = self.y
        while not self._collides(self.shape, self.x, y + 1):
            y += 1
        return y


# -----------------------------------------------
#  tkinter GUI
# -----------------------------------------------
class TetrisApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Tetris")
        self.root.resizable(False, False)

        self.game = Tetris()

        # --- Main frame ---
        main_frame = tk.Frame(root, bg='#2b2b2b')
        main_frame.pack(padx=10, pady=10)

        # --- Game board canvas ---
        self.canvas = tk.Canvas(
            main_frame,
            width=COLS * CELL_SIZE,
            height=ROWS * CELL_SIZE,
            bg='#111111',
            highlightthickness=2,
            highlightbackground='#444444',
        )
        self.canvas.grid(row=0, column=0, rowspan=2, padx=(0, 10))

        # --- Right panel ---
        right_panel = tk.Frame(main_frame, bg='#2b2b2b')
        right_panel.grid(row=0, column=1, sticky='n')

        self.score_label = tk.Label(
            right_panel, text="SCORE\n0",
            font=('Arial', 14, 'bold'), bg='#2b2b2b', fg='#ffffff', justify='center',
        )
        self.score_label.pack(pady=(0, 15))

        self.level_label = tk.Label(
            right_panel, text="LEVEL\n0",
            font=('Arial', 14, 'bold'), bg='#2b2b2b', fg='#ffffff', justify='center',
        )
        self.level_label.pack(pady=(0, 15))

        self.lines_label = tk.Label(
            right_panel, text="LINES\n0",
            font=('Arial', 14, 'bold'), bg='#2b2b2b', fg='#ffffff', justify='center',
        )
        self.lines_label.pack(pady=(0, 15))

        preview_label = tk.Label(
            right_panel, text="NEXT",
            font=('Arial', 14, 'bold'), bg='#2b2b2b', fg='#ffffff',
        )
        preview_label.pack(pady=(0, 5))

        self.preview_canvas = tk.Canvas(
            right_panel,
            width=4 * PREVIEW_CELL,
            height=4 * PREVIEW_CELL,
            bg='#111111',
            highlightthickness=2,
            highlightbackground='#444444',
        )
        self.preview_canvas.pack(pady=(0, 15))

        self.new_game_btn = tk.Button(
            right_panel, text="NEW GAME",
            font=('Arial', 12, 'bold'), bg='#555555', fg='#ffffff',
            activebackground='#777777', command=self.reset_game,
            relief='raised', bd=3,
        )
        self.new_game_btn.pack(pady=(10, 0))

        # --- Controls info ---
        controls_frame = tk.Frame(main_frame, bg='#2b2b2b')
        controls_frame.grid(row=1, column=1, sticky='n')

        ctrl_label = tk.Label(
            controls_frame,
            text="Controls:\n← → : Move\n↑ : Rotate\n↓ : Soft drop\nSpace : Hard drop\nP : Pause",
            font=('Arial', 10), bg='#2b2b2b', fg='#aaaaaa', justify='left',
        )
        ctrl_label.pack(pady=(10, 0))

        # --- State ---
        self.paused = False
        self.after_id = None

        # --- Bind keys ---
        self.root.bind('<Left>', lambda e: self.on_left())
        self.root.bind('<Right>', lambda e: self.on_right())
        self.root.bind('<Down>', lambda e: self.on_down())
        self.root.bind('<Up>', lambda e: self.on_rotate())
        self.root.bind('<space>', lambda e: self.on_hard_drop())
        self.root.bind('p', lambda e: self.toggle_pause())
        self.root.bind('P', lambda e: self.toggle_pause())

        self.root.focus_set()

        self.update_display()
        self.tick()

    def reset_game(self):
        if self.after_id:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.game.reset()
        self.paused = False
        self.update_display()
        self.tick()

    def toggle_pause(self):
        if self.game.game_over:
            return
        self.paused = not self.paused
        self.update_display()

    def on_left(self):
        if not self.paused and not self.game.game_over:
            self.game.move_left()
            self.update_display()

    def on_right(self):
        if not self.paused and not self.game.game_over:
            self.game.move_right()
            self.update_display()

    def on_down(self):
        if not self.paused and not self.game.game_over:
            if self.game.move_down():
                self.update_display()

    def on_rotate(self):
        if not self.paused and not self.game.game_over:
            self.game.rotate()
            self.update_display()

    def on_hard_drop(self):
        if not self.paused and not self.game.game_over:
            self.game.hard_drop()
            self.update_display()

    def tick(self):
        if not self.paused and not self.game.game_over:
            self.game.move_down()
            self.update_display()
        if not self.game.game_over:
            delay = get_delay(self.game.level)
            self.after_id = self.root.after(delay, self.tick)

    def update_display(self):
        self.score_label.config(text=f"SCORE\n{self.game.score}")
        self.level_label.config(text=f"LEVEL\n{self.game.level}")
        self.lines_label.config(text=f"LINES\n{self.game.lines_cleared}")

        self.canvas.delete('all')
        self._draw_board()
        self._draw_ghost()
        self._draw_current_piece()
        self._draw_grid()
        self._draw_preview()

        if self.game.game_over:
            self.canvas.create_rectangle(
                0, 0, COLS * CELL_SIZE, ROWS * CELL_SIZE,
                fill='#000000', stipple='gray50', outline='',
            )
            self.canvas.create_text(
                COLS * CELL_SIZE // 2, ROWS * CELL_SIZE // 2,
                text="GAME OVER", font=('Arial', 28, 'bold'), fill='#ff4444',
            )

        if self.paused:
            self.canvas.create_rectangle(
                0, 0, COLS * CELL_SIZE, ROWS * CELL_SIZE,
                fill='#000000', stipple='gray25', outline='',
            )
            self.canvas.create_text(
                COLS * CELL_SIZE // 2, ROWS * CELL_SIZE // 2,
                text="PAUSED", font=('Arial', 28, 'bold'), fill='#ffffff',
            )

    def _draw_grid(self):
        for x in range(0, COLS * CELL_SIZE + 1, CELL_SIZE):
            self.canvas.create_line(x, 0, x, ROWS * CELL_SIZE, fill='#222222', width=1)
        for y in range(0, ROWS * CELL_SIZE + 1, CELL_SIZE):
            self.canvas.create_line(0, y, COLS * CELL_SIZE, y, fill='#222222', width=1)

    def _draw_board(self):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.game.board[r][c]
                if piece is not None:
                    self._draw_cell(self.canvas, c, r, COLORS[piece], CELL_SIZE)

    def _draw_ghost(self):
        ghost_y = self.game.get_ghost_y()
        if ghost_y == self.game.y:
            return
        shape = self.game.shape
        for row_idx, row in enumerate(shape):
            for col_idx, cell in enumerate(row):
                if cell:
                    x = self.game.x + col_idx
                    y = ghost_y + row_idx
                    if 0 <= y < ROWS:
                        color = COLORS[self.game.piece_name]
                        self._draw_cell(self.canvas, x, y, color, CELL_SIZE, ghost=True)

    def _draw_current_piece(self):
        shape = self.game.shape
        color = COLORS[self.game.piece_name]
        for row_idx, row in enumerate(shape):
            for col_idx, cell in enumerate(row):
                if cell:
                    x = self.game.x + col_idx
                    y = self.game.y + row_idx
                    if 0 <= y < ROWS:
                        self._draw_cell(self.canvas, x, y, color, CELL_SIZE)

    def _draw_preview(self):
        self.preview_canvas.delete('all')
        shape = self.game.next_shape
        if shape is None:
            return
        color = COLORS[self.game.next_piece_name]
        w = len(shape[0])
        h = len(shape)
        ox = (4 - w) * PREVIEW_CELL // 2
        oy = (4 - h) * PREVIEW_CELL // 2
        for row_idx, row in enumerate(shape):
            for col_idx, cell in enumerate(row):
                if cell:
                    x1 = ox + col_idx * PREVIEW_CELL
                    y1 = oy + row_idx * PREVIEW_CELL
                    x2 = x1 + PREVIEW_CELL
                    y2 = y1 + PREVIEW_CELL
                    self.preview_canvas.create_rectangle(
                        x1, y1, x2, y2, fill=color, outline='#333333', width=1,
                    )
                    self.preview_canvas.create_rectangle(
                        x1 + 2, y1 + 2, x2 - 2, y2 - 2, fill=color, outline='',
                    )

    @staticmethod
    def _draw_cell(canvas, col, row, color, cell_size, ghost=False):
        x1 = col * cell_size
        y1 = row * cell_size
        x2 = x1 + cell_size
        y2 = y1 + cell_size

        if ghost:
            canvas.create_rectangle(
                x1 + 1, y1 + 1, x2 - 1, y2 - 1,
                outline=color, fill='', width=2,
            )
            return

        # Main fill
        canvas.create_rectangle(x1, y1, x2, y2, fill=color, outline='#111111', width=1)
        # Inner highlight (bevel effect)
        canvas.create_rectangle(x1 + 2, y1 + 2, x2 - 2, y2 - 2, fill=color, outline='')
        # Light edges
        canvas.create_line(x1 + 2, y1 + 2, x2 - 2, y1 + 2, fill='#ffffff', width=1)
        canvas.create_line(x1 + 2, y1 + 2, x1 + 2, y2 - 2, fill='#ffffff', width=1)
        # Dark edges
        canvas.create_line(x1 + 2, y2 - 2, x2 - 2, y2 - 2, fill='#000000', width=1)
        canvas.create_line(x2 - 2, y1 + 2, x2 - 2, y2 - 2, fill='#000000', width=1)


# -----------------------------------------------
#  Main
# -----------------------------------------------
if __name__ == '__main__':
    root = tk.Tk()
    app = TetrisApp(root)
    root.mainloop()