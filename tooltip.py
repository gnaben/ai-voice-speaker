"""マウスを載せたときに出る説明（ツールチップ）。tkinter には標準で無いので、小さく自前で持つ。

使い方: Tooltip(部品, "説明") か Tooltip(部品, 説明を返す関数)。
関数を渡すと、出すたびに呼ぶ（言語の切り替えや、マウスの位置で文言を変えるため）。
空の文字列を返したときは何も出さない。

出るのはマウスが止まって DELAY_MS たってから。マウスが部品を離れたとき、クリックしたとき、
キーを押したとき、ホイールを回したとき、HIDE_MS たったときに消える。
"""
import sys
import tkinter as tk

DELAY_MS = 500
HIDE_MS = 15000
WRAP_PX = 380
BACKGROUND = "#ffffe1"
FOREGROUND = "#000000"
# ホイールは OS で名前が違う（X11 は Button-4 / Button-5）
HIDE_EVENTS = ["<Leave>", "<ButtonPress>", "<KeyPress>", "<MouseWheel>"]
if sys.platform not in ("win32", "darwin"):
    HIDE_EVENTS += ["<Button-4>", "<Button-5>"]


class Tooltip:
    def __init__(self, widget, text, delay=DELAY_MS):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.tip = None  # 出ている間だけ、その小窓
        self.shown = ""
        self._job = None
        self._hide_job = None
        # add="+" で、部品にもともと付いている操作（クリックやダブルクリック）を消さない
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Motion>", self.on_motion, add="+")
        for sequence in HIDE_EVENTS:
            widget.bind(sequence, self.hide, add="+")
        widget.bind("<Destroy>", self.hide, add="+")

    def current_text(self):
        text = self.text() if callable(self.text) else self.text
        return text or ""

    def schedule(self, _event=None):
        """いまから delay ミリ秒、マウスが動かなければ出す。"""
        self._cancel()
        self._job = self.widget.after(self.delay, self.show)

    def on_motion(self, _event=None):
        if self.tip is None:
            self.schedule()  # 動いている間は出さない
        elif self.current_text() != self.shown:
            self.hide()  # 同じ部品の中で、説明の違う場所に移った（履歴の見出しなど）
            self.schedule()

    def show(self):
        self._job = None
        if self.tip is not None or not self.widget.winfo_exists():
            return
        text = self.current_text()
        if not text:
            return
        self.shown = text
        self.tip = tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)  # 枠もタイトルも無い窓
        try:  # macOS: フォーカスを奪わない、説明用の窓にする
            tip.tk.call("::tk::unsupported::MacWindowStyle", "style", tip._w, "help", "noActivates")
        except tk.TclError:
            pass
        try:
            tip.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(
            tip, text=text, justify="left", wraplength=WRAP_PX, background=BACKGROUND,
            foreground=FOREGROUND, relief="solid", borderwidth=1, padx=6, pady=4,
        ).pack()
        tip.update_idletasks()
        tip.wm_geometry("+%d+%d" % self._position(tip.winfo_reqwidth(), tip.winfo_reqheight()))
        self._hide_job = self.widget.after(HIDE_MS, self.hide)

    def _position(self, width, height):
        """マウスの右下。画面からはみ出すなら、左や上に寄せる（マウスの真下には置かない）。"""
        w = self.widget
        px, py = w.winfo_pointerxy()
        left, top = w.winfo_vrootx(), w.winfo_vrooty()
        right, bottom = left + w.winfo_vrootwidth(), top + w.winfo_vrootheight()
        x, y = px + 14, py + 20
        if x + width > right:
            x = max(left, right - width - 4)
        if y + height > bottom:
            y = max(top, py - height - 10)
        return x, y

    def hide(self, _event=None):
        self._cancel()
        if self.tip is not None:
            try:
                self.tip.destroy()
            except tk.TclError:  # 親の部品ごと、もう消えている
                pass
            self.tip = None

    def _cancel(self):
        for name in ("_job", "_hide_job"):
            job = getattr(self, name)
            if job is not None:
                try:
                    self.widget.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, name, None)
