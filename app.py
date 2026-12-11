"""AI Voice Speaker: GUI 本体。

起動: pythonw.exe app.py [--minimized]
"""
import ctypes
import queue
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import engine as eng

MUTEX_NAME = "Local\\AiVoiceSpeaker"
STATE_LABELS = {"idle": "待機中", "generating": "生成中", "playing": "再生中"}
# タグが揃っているときだけ出す、組み合わせのプリセット
PRESET_COMBOS = [["report", "question"], ["question", "alert"], ["report", "question", "alert"]]


def build_presets(labels):
    """今のタグ一覧 {キー: 表示名} から、フィルタのプリセット [(名前, ON にするキー)] を作る。"""
    keys = list(labels)
    presets = [("全部", keys)]
    presets += [(f"{labels[k]}だけ", [k]) for k in keys]
    presets += [
        ("＋".join(labels[k] for k in combo), combo)
        for combo in PRESET_COMBOS if all(k in labels for k in combo)
    ]
    if len(keys) > 2:
        presets += [(f"{labels[k]}以外", [x for x in keys if x != k]) for k in keys]
    presets.append(("なし（全部ミュート）", []))
    return presets


CUSTOM = "カスタム"
# 「文章を作って再生」の挿入ボタン。演技タグはカーソルの位置に入る。
ACTING_TAGS = [
    "[明るく]", "[嬉しそうに]", "[優しく]", "[真剣に]", "[驚いて]", "[悲しそうに]",
    "[怒って]", "[ささやいて]", "[くすくす笑って]", "[ため息をついて]",
]
# 囲むタグは、選んだ範囲を囲む（選んでいなければ空の対を入れて、間にカーソルを置く）。
WRAP_TAGS = [("<soft>", "</soft>"), ("<slow>", "</slow>"), ("<whisper>", "</whisper>")]
# 生成モデルのプルダウンに出す候補（モデル名, 補足）。ここに無い名前も欄に直接書ける。
MODEL_PRESETS = [
    ("drama-3", "既定・演技指示対応"),
    ("s3-pro", ""),
    ("s2.1-pro", ""),
    ("s3-pro-free", "無料"),
    ("s2.1-pro-free", "無料"),
]
MODEL_LABELS = [f"{name}（{note}）" if note else name for name, note in MODEL_PRESETS]


def already_running():
    """名前つきミューテックスで二重起動を見つける。ハンドルは終了まで持ち続ける。"""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    already_running.handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


class App:
    def __init__(self, root, engine, ws=None):
        self.root = root
        self.engine = engine
        self.ws = ws
        s = engine.settings
        root.title(eng.APP_TITLE)
        root.geometry("1040x690")
        root.minsize(520, 400)

        top = ttk.Frame(root, padding=8)
        top.pack(fill="x")
        self.status = tk.StringVar(value="状態: 待機中　キュー: 0")
        ttk.Label(top, textvariable=self.status, font=("Yu Gothic UI", 12, "bold")).pack(side="left")
        self.enabled = tk.BooleanVar(value=s["enabled"])
        ttk.Checkbutton(
            top, text="発話 ON", variable=self.enabled,
            command=lambda: engine.update_settings(enabled=self.enabled.get()),
        ).pack(side="right")
        self.keep = tk.BooleanVar(value=s["keep_when_off"])
        ttk.Checkbutton(
            top, text="OFF の間は溜める（15分まで）", variable=self.keep,
            command=lambda: engine.update_settings(keep_when_off=self.keep.get()),
        ).pack(side="right", padx=8)

        filt = ttk.LabelFrame(root, text="カテゴリフィルタ", padding=8)
        filt.pack(fill="x", padx=8)
        self.preset = tk.StringVar()
        self.preset_combo = ttk.Combobox(filt, textvariable=self.preset, state="readonly", width=24)
        self.preset_combo.pack(side="left", anchor="n")
        self.preset_combo.bind("<<ComboboxSelected>>", self.on_preset)
        self.boxes = ttk.Frame(filt)  # タグが多いときは、5つずつ折り返して並べる
        self.boxes.pack(side="left", padx=(10, 0))
        ttk.Button(filt, text="タグを編集…", command=self.open_tag_editor).pack(side="right", anchor="n")
        self.tag_editor = None
        self.build_filter()

        voice = ttk.LabelFrame(root, text="音声（次の生成から有効）", padding=8)
        voice.pack(fill="x", padx=8, pady=(8, 0))
        ttk.Label(voice, text="モデル").pack(side="left")
        self.model = tk.StringVar(value=s["tts_model"])
        e1 = ttk.Combobox(voice, textvariable=self.model, width=16, values=MODEL_LABELS)
        e1.pack(side="left", padx=(4, 10))
        self.model_combo = e1
        e1.bind("<<ComboboxSelected>>", self.on_model_selected)
        ttk.Label(voice, text="声 (reference_id、空なら Fish の既定)").pack(side="left")
        self.voice = tk.StringVar(value=s["tts_reference_id"])
        e2 = ttk.Entry(voice, textvariable=self.voice, width=36)
        e2.pack(side="left", padx=4)
        ttk.Button(voice, text="適用", command=self.on_voice_apply).pack(side="left", padx=4)
        ttk.Button(voice, text="既定に戻す", command=self.on_voice_default).pack(side="left")
        self.voice_note = ttk.Label(voice, text="")
        self.voice_note.pack(side="left", padx=8)
        for e in (e1, e2):
            e.bind("<Return>", lambda _e: self.on_voice_apply())
        for var in (self.model, self.voice):
            var.trace_add("write", lambda *_: self.sync_voice_note())

        ctl = ttk.Frame(root, padding=8)
        ctl.pack(fill="x")
        ttk.Label(ctl, text="音量").pack(side="left")
        self.volume = tk.IntVar(value=s["volume"])
        self.vol_label = ttk.Label(ctl, text=str(s["volume"]), width=4)
        ttk.Scale(
            ctl, from_=0, to=100, variable=self.volume, command=self.on_volume, length=180
        ).pack(side="left", padx=4)
        self.vol_label.pack(side="left")
        ttk.Button(ctl, text="キュー全クリア", command=engine.clear_queue).pack(side="right")
        ttk.Button(ctl, text="停止", command=engine.stop_playback).pack(side="right", padx=4)
        ttk.Button(ctl, text="選んだ履歴を再生", command=self.on_replay).pack(side="right")
        ttk.Button(ctl, text="文章を作って再生…", command=self.open_composer).pack(side="right", padx=4)
        self.composer = None

        regen = ttk.Frame(root, padding=(8, 0, 8, 8))
        regen.pack(fill="x")
        ttk.Label(regen, text="選んだ履歴を、モデルを変えて再生").pack(side="left")
        self.regen_model = tk.StringVar(value=s["tts_model"])
        self.regen_combo = ttk.Combobox(
            regen, textvariable=self.regen_model, width=16, values=MODEL_LABELS
        )
        self.regen_combo.pack(side="left", padx=6)
        self.regen_combo.bind("<<ComboboxSelected>>", self.on_regen_model_selected)
        self.regen_combo.bind("<Return>", lambda _e: self.on_regen())
        ttk.Button(regen, text="このモデルで再生", command=self.on_regen).pack(side="left")
        self.regen_note = ttk.Label(regen, text="")
        self.regen_note.pack(side="left", padx=8)

        hist = ttk.Frame(root, padding=(8, 0, 8, 8))
        hist.pack(fill="both", expand=True)
        cols = ("time", "category", "source", "ip", "model", "status", "text")
        self.tree = ttk.Treeview(hist, columns=cols, show="headings", selectmode="browse")
        for col, label, width in (
            ("time", "時刻", 130), ("category", "カテゴリ", 100), ("source", "経路", 100),
            ("ip", "送信元IP", 110), ("model", "モデル", 130),
            ("status", "状態", 90), ("text", "テキスト", 300),
        ):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, stretch=(col == "text"))
        sb = ttk.Scrollbar(hist, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        # 選んだ行の原文を、タグも改行もそのまま全文で見せる欄
        self.detail = tk.Text(hist, height=4, wrap="char", state="disabled",
                              font=("Yu Gothic UI", 10), relief="solid", borderwidth=1)
        self.detail.pack(side="bottom", fill="x", pady=(6, 0))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_detail())
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.on_replay())
        self.menu = tk.Menu(root, tearoff=False)
        self.menu.add_command(label="再生", command=self.on_replay)
        self.menu.add_command(label="モデルを変えて再生", command=self.on_regen)
        self.menu.add_separator()
        self.menu.add_command(label="テキストをコピー", command=self.on_copy_text)
        self.menu.add_command(label="MP3に書き出す…", command=self.on_export)
        self.tree.bind("<Button-3>", self.on_right_click)

        bottom = ttk.Frame(root, padding=(8, 0, 8, 8))
        bottom.pack(fill="x", side="bottom", before=hist)
        self.ws_status = tk.StringVar(value="WS: 無効" if ws is None else "WS: 起動中…")
        ttk.Label(bottom, textvariable=self.ws_status).pack(side="left")
        if ws is not None:
            ttk.Button(bottom, text="トークンをコピー", command=self.copy_token).pack(side="right")

        self._vol_job = None
        self.refresh_history()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(200, self.poll)

    # ---- フィルタ ----
    def build_filter(self):
        """今のタグ一覧に合わせて、チェックボックスとプリセットを作り直す。"""
        s = self.engine.settings
        for w in self.boxes.winfo_children():
            w.destroy()
        self.presets = build_presets(s["category_labels"])
        self.preset_combo.config(values=[p[0] for p in self.presets] + [CUSTOM])
        self.cats = {}
        for i, (c, label) in enumerate(s["category_labels"].items()):
            v = tk.BooleanVar(value=s["categories"][c])
            self.cats[c] = v
            ttk.Checkbutton(
                self.boxes, text=label, variable=v, command=self.on_cat
            ).grid(row=i // 5, column=i % 5, sticky="w", padx=(0, 12))
        self.sync_preset()

    def open_composer(self):
        if self.composer is not None and self.composer.win.winfo_exists():
            self.composer.win.lift()
            return
        self.composer = Composer(self.root, self.engine)

    def open_tag_editor(self):
        if self.tag_editor is not None and self.tag_editor.win.winfo_exists():
            self.tag_editor.win.lift()
            return
        self.tag_editor = TagEditor(self.root, self.engine)

    def on_preset(self, _event=None):
        chosen = dict(self.presets).get(self.preset.get())
        if chosen is None:
            return
        for c, v in self.cats.items():
            v.set(c in chosen)
        self.save_cats()

    def on_cat(self):
        self.sync_preset()
        self.save_cats()

    def sync_preset(self):
        on = {c for c, v in self.cats.items() if v.get()}
        name = next((n for n, cs in self.presets if set(cs) == on), CUSTOM)
        self.preset.set(name)

    def save_cats(self):
        self.engine.update_settings(categories={c: v.get() for c, v in self.cats.items()})

    # ---- 音声（モデルと声） ----
    def on_voice_apply(self):
        model, voice = self.model.get().strip(), self.voice.get().strip()
        if not model:  # モデル名が空では Fish を呼べないので、今の設定に戻す
            self.model.set(self.engine.settings["tts_model"])
            self.voice_note.config(text="モデルは空にできません")
            return
        self.model.set(model)
        self.voice.set(voice)
        self.engine.update_settings(tts_model=model, tts_reference_id=voice)
        self.voice_note.config(text="適用しました")

    def on_model_selected(self, _event=None):
        """プルダウンから選んだら、補足を外したモデル名だけを欄に入れて、すぐ適用する。"""
        i = self.model_combo.current()
        if i >= 0:
            self.model.set(MODEL_PRESETS[i][0])
            self.model_combo.selection_clear()
            self.on_voice_apply()

    def on_voice_default(self):
        self.model.set(eng.TTS_MODEL)
        self.voice.set(eng.DEFAULT_VOICE)
        self.on_voice_apply()

    def sync_voice_note(self):
        s = self.engine.settings
        same = (self.model.get().strip(), self.voice.get().strip()) == (
            s["tts_model"], s["tts_reference_id"])
        self.voice_note.config(text="" if same else "未適用")

    def load_settings_into_widgets(self):
        """設定が外から書き換えられたとき・タグを編集したとき、画面を今の設定に合わせる。"""
        s = self.engine.settings
        self.enabled.set(s["enabled"])
        self.keep.set(s["keep_when_off"])
        self.build_filter()  # タグの一覧そのものが変わっていることもある
        self.refresh_history()
        if self.tag_editor is not None and self.tag_editor.win.winfo_exists():
            self.tag_editor.reload()
        if self.composer is not None and self.composer.win.winfo_exists():
            self.composer.reload_categories()
        self.volume.set(s["volume"])
        self.vol_label.config(text=str(s["volume"]))
        self.model.set(s["tts_model"])
        self.voice.set(s["tts_reference_id"])
        self.voice_note.config(text="")

    # ---- 音量 ----
    def on_volume(self, _value):
        v = int(float(self.volume.get()))
        self.vol_label.config(text=str(v))
        self.engine.settings["volume"] = v  # 再生中の音にもすぐ効く
        if self._vol_job:
            self.root.after_cancel(self._vol_job)
        self._vol_job = self.root.after(500, lambda: self.engine.update_settings(volume=v))

    # ---- 履歴 ----
    def on_regen_model_selected(self, _event=None):
        i = self.regen_combo.current()
        if i >= 0:  # 補足を外したモデル名だけを欄に入れる
            self.regen_model.set(MODEL_PRESETS[i][0])
            self.regen_combo.selection_clear()

    def on_regen(self):
        sel = self.tree.selection()
        model = self.regen_model.get().strip()
        if not sel:
            self.regen_note.config(text="履歴の行を選んでください")
        elif not model:
            self.regen_note.config(text="モデル名を入れてください")
        else:
            self.regen_note.config(text="")
            self.engine.replay_with_model(sel[0], model)

    def on_right_click(self, event):
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)  # 右クリックした行を選んでからメニューを出す
        has_audio = self.engine.audio_path(row) is not None
        self.menu.entryconfigure(
            "MP3に書き出す…", state="normal" if has_audio else "disabled"
        )
        self.menu.tk_popup(event.x_root, event.y_root)

    def show_detail(self):
        sel = self.tree.selection()
        with self.engine.lock:
            entry = next((h for h in self.engine.history if sel and h["id"] == sel[0]), None)
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        if entry:
            self.detail.insert("1.0", entry["text"])
        self.detail.config(state="disabled")

    def on_copy_text(self):
        """選んだ履歴の原文（演技タグも、画面で切り詰めた先も含む全文）をコピーする。"""
        sel = self.tree.selection()
        with self.engine.lock:
            entry = next((h for h in self.engine.history if sel and h["id"] == sel[0]), None)
        if entry:
            self.root.clipboard_clear()
            self.root.clipboard_append(entry["text"])
            self.regen_note.config(text="テキストをコピーしました")

    def on_export(self):
        sel = self.tree.selection()
        if not sel:
            return
        entry_id = sel[0]
        if self.engine.audio_path(entry_id) is None:
            messagebox.showinfo(
                "MP3に書き出す",
                "この履歴の音声は残っていません。\n一度再生して音声を作ってから、書き出してください。",
            )
            return
        folder = self.engine.settings.get("export_dir") or ""
        dest = filedialog.asksaveasfilename(
            parent=self.root, title="MP3に書き出す", defaultextension=".mp3",
            filetypes=[("MP3", "*.mp3")],
            initialfile=self.engine.default_export_name(entry_id),
            initialdir=folder if os.path.isdir(folder) else None,
        )
        if not dest:
            return
        self.engine.update_settings(export_dir=os.path.dirname(dest))
        self.regen_note.config(text="MP3に書き出し中…")
        threading.Thread(target=self.export_worker, args=(entry_id, dest), daemon=True).start()

    def export_worker(self, entry_id, dest):
        """変換は別スレッドで行い、結果は poll() 経由で画面に出す。"""
        try:
            self.engine.export_mp3(entry_id, dest)
            self.engine.events.put(("export", True, dest))
        except Exception as e:
            eng.log(self.engine.base, f"export mp3 failed: {type(e).__name__}: {e}")
            self.engine.events.put(("export", False, f"{type(e).__name__}: {e}"))

    def on_replay(self):
        sel = self.tree.selection()
        if sel:
            self.engine.replay(sel[0])

    @staticmethod
    def model_label(h):
        if not h.get("model"):
            return "—"  # 生成していないもの（除外・破棄）と、この列ができる前の履歴
        if h.get("regen_of"):
            return h["model"] + "（再生成）"  # 履歴から、モデルを変えて作り直したもの
        if h.get("req_model") == h["model"]:
            return h["model"] + "（指定）"  # 送り手がメッセージで指定したモデル
        return h["model"]

    def refresh_history(self):
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        with self.engine.lock:
            items = list(self.engine.history)
        for h in reversed(items):  # 新しいものを上に
            self.tree.insert(
                "", "end", iid=h["id"],
                values=(
                    h["time"], self.engine.category_label(h["category"]),
                    # source が無いのは、この列ができる前の履歴。経路は分からないので「—」
                    eng.SOURCE_LABELS.get(h.get("source"), "—"),
                    # アプリの画面で書いた文章には送信元が無い
                    h.get("ip") or ("—" if h.get("source") == "app" else eng.UNKNOWN_IP),
                    # 生成していないもの（除外・破棄）と、この列ができる前の履歴は「—」
                    self.model_label(h),
                    h["status"], # 原文をそのまま全文（<whisper> などのタグも）。1行の欄なので改行だけ空白にする
                    h["text"].replace("\r", "").replace("\n", " "),
                ),
            )
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])

    # ---- エンジンからの通知 ----
    def poll(self):
        history_changed = False
        try:
            while True:
                ev = self.engine.events.get_nowait()
                if ev[0] == "state":
                    self.status.set(f"状態: {STATE_LABELS.get(ev[1], ev[1])}　キュー: {ev[2]}")
                elif ev[0] == "history":
                    history_changed = True
                elif ev[0] == "export":
                    if ev[1]:
                        self.regen_note.config(text=f"書き出しました: {ev[2]}")
                    else:
                        self.regen_note.config(text="")
                        messagebox.showerror("MP3に書き出す", f"書き出しに失敗しました。\n{ev[2]}")
                elif ev[0] == "settings":
                    self.load_settings_into_widgets()
                elif ev[0] == "ws":
                    self.ws_status.set(ev[1])
        except queue.Empty:
            pass
        if history_changed:
            self.refresh_history()
        self.root.after(200, self.poll)

    def copy_token(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.ws.token)

    def on_close(self):
        self.engine.update_settings(volume=int(float(self.volume.get())))
        if self.ws is not None:
            self.ws.stop()
        self.engine.shutdown()
        self.root.destroy()


class Composer:
    """好きな文章を書いて、その場で生成・再生する小窓。閉じるまで開いたままにできる。"""

    def __init__(self, parent, engine):
        self.engine = engine
        self.win = tk.Toplevel(parent)
        self.win.title("文章を作って再生")
        self.win.geometry("680x420")
        self.win.minsize(520, 320)
        frame = ttk.Frame(self.win, padding=8)
        frame.pack(fill="both", expand=True)

        # 下の段から先に置く（窓を縮めても、ボタンが隠れないように）
        row = ttk.Frame(frame)
        row.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Label(row, text="カテゴリ").pack(side="left")
        self.category = tk.StringVar()
        self.category_combo = ttk.Combobox(row, textvariable=self.category, state="readonly", width=14)
        self.category_combo.pack(side="left", padx=(4, 10))
        ttk.Label(row, text="モデル").pack(side="left")
        self.model = tk.StringVar(value=engine.settings["tts_model"])
        self.model_combo = ttk.Combobox(row, textvariable=self.model, width=16, values=MODEL_LABELS)
        self.model_combo.pack(side="left", padx=(4, 10))
        self.model_combo.bind("<<ComboboxSelected>>", self.on_model_selected)
        ttk.Button(row, text="生成して再生", command=self.speak).pack(side="left")
        ttk.Button(row, text="停止", command=engine.stop_playback).pack(side="left", padx=4)
        ttk.Button(row, text="クリア", command=self.clear).pack(side="left")
        self.note = ttk.Label(frame, text="Ctrl+Enter でも再生できます", foreground="#555555")
        self.note.pack(side="bottom", fill="x", pady=(6, 0))

        wraps = ttk.Frame(frame)
        wraps.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Label(wraps, text="囲む:").pack(side="left")
        for opening, closing in WRAP_TAGS:
            ttk.Button(
                wraps, text=f"{opening}…{closing}", command=lambda o=opening, c=closing: self.wrap(o, c)
            ).pack(side="left", padx=(4, 0))
        tags = ttk.Frame(frame)
        tags.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Label(tags, text="演技タグ:").grid(row=0, column=0, sticky="w")
        for i, tag in enumerate(ACTING_TAGS):
            ttk.Button(tags, text=tag, command=lambda t=tag: self.insert(t)).grid(
                row=i // 5, column=1 + i % 5, sticky="w", padx=(4, 0), pady=1
            )

        box = ttk.Frame(frame)
        box.pack(side="top", fill="both", expand=True)
        sb = ttk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        self.text = tk.Text(box, height=8, wrap="char", undo=True, font=("Yu Gothic UI", 11),
                            yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.config(command=self.text.yview)
        self.text.bind("<Control-Return>", lambda e: (self.speak(), "break")[1])
        self.reload_categories()
        self.text.focus_set()

    def reload_categories(self):
        """タグの一覧が変わったら、カテゴリの候補を作り直す（選んでいたものは保つ）。"""
        labels = self.engine.settings["category_labels"]
        self.keys = list(labels)
        current = self.category_key()
        self.category_combo.config(values=[labels[k] for k in self.keys])
        if current not in labels:
            current = eng.FALLBACK_CATEGORY
        self.category.set(labels[current])
        self._category_key = current

    def category_key(self):
        i = self.category_combo.current()
        if i >= 0 and i < len(getattr(self, "keys", [])):
            self._category_key = self.keys[i]
        return getattr(self, "_category_key", eng.FALLBACK_CATEGORY)

    def on_model_selected(self, _event=None):
        i = self.model_combo.current()
        if i >= 0:  # 補足を外したモデル名だけを欄に入れる
            self.model.set(MODEL_PRESETS[i][0])
            self.model_combo.selection_clear()

    def insert(self, tag):
        self.text.insert("insert", tag)
        self.text.focus_set()

    def wrap(self, opening, closing):
        try:
            first, last = self.text.index("sel.first"), self.text.index("sel.last")
        except tk.TclError:  # 何も選んでいない: 空の対を入れて、間にカーソルを置く
            self.text.insert("insert", opening + closing)
            self.text.mark_set("insert", f"insert-{len(closing)}c")
        else:
            self.text.insert(last, closing)
            self.text.insert(first, opening)
        self.text.focus_set()

    def clear(self):
        self.text.delete("1.0", "end")
        self.note.config(text="")
        self.text.focus_set()

    def speak(self):
        text = self.text.get("1.0", "end-1c")
        model = self.model.get().strip()
        if model == self.engine.settings["tts_model"]:
            model = None  # 設定と同じなら、指定なしとして扱う
        try:
            self.engine.compose(text, self.category_key(), model)
        except ValueError as e:
            self.note.config(text=str(e), foreground="#b00020")
            return
        self.note.config(text="送りました。進み具合は本体の画面の履歴に出ます", foreground="#555555")


class TagEditor:
    """タグ（カテゴリ）の追加・削除・表示名の変更・並べ替えをする小窓。変更はすぐ保存される。"""

    def __init__(self, parent, engine):
        self.engine = engine
        self.win = tk.Toplevel(parent)
        self.win.title("タグを編集")
        self.win.geometry("460x400")
        self.win.transient(parent)
        frame = ttk.Frame(self.win, padding=8)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=("key", "label"), show="headings",
                                 selectmode="browse", height=9)
        self.tree.heading("key", text="キー（category に書く値）")
        self.tree.heading("label", text="表示名")
        self.tree.column("key", width=180)
        self.tree.column("label", width=220)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())

        form = ttk.Frame(frame)
        form.pack(fill="x", pady=(8, 0))
        ttk.Label(form, text="キー").grid(row=0, column=0, sticky="w")
        self.key = tk.StringVar()
        ttk.Entry(form, textvariable=self.key, width=18).grid(row=0, column=1, padx=4)
        ttk.Label(form, text="表示名").grid(row=0, column=2, sticky="w")
        self.label = tk.StringVar()
        ttk.Entry(form, textvariable=self.label, width=22).grid(row=0, column=3, padx=4)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))
        for text, cmd in (
            ("追加", lambda: self.add(self.key.get(), self.label.get())),
            ("表示名を変更", lambda: self.rename(self.selected(), self.label.get())),
            ("削除", lambda: self.delete(self.selected())),
            ("↑", lambda: self.move(self.selected(), -1)),
            ("↓", lambda: self.move(self.selected(), 1)),
        ):
            ttk.Button(buttons, text=text, command=cmd).pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text="閉じる", command=self.win.destroy).pack(side="right")
        self.note = ttk.Label(frame, text="", foreground="#b00020", wraplength=430)
        self.note.pack(fill="x", pady=(6, 0))
        ttk.Label(
            frame, wraplength=430, foreground="#555555",
            text=f"キーは英小文字・数字・- _ 。消したタグや知らないキー宛てのメッセージは"
                 f"「{engine.category_label(eng.FALLBACK_CATEGORY)}」（{eng.FALLBACK_CATEGORY}）"
                 f"として扱います。{eng.FALLBACK_CATEGORY} は消せません。",
        ).pack(fill="x", pady=(4, 0))
        self.reload()

    def labels(self):
        return dict(self.engine.settings["category_labels"])

    def selected(self):
        sel = self.tree.selection()
        return sel[0] if sel else None

    def reload(self):
        sel = self.selected()
        self.tree.delete(*self.tree.get_children())
        for key, label in self.labels().items():
            self.tree.insert("", "end", iid=key, values=(key, label))
        if sel and self.tree.exists(sel):
            self.tree.selection_set(sel)

    def on_select(self):
        key = self.selected()
        if key:
            self.key.set(key)
            self.label.set(self.labels().get(key, ""))

    def apply(self, labels, select=None):
        try:
            self.engine.set_category_labels(labels)
        except ValueError as e:
            self.note.config(text=str(e))
            return False
        self.note.config(text="")
        self.reload()
        if select and self.tree.exists(select):
            self.tree.selection_set(select)
        return True

    def add(self, key, label):
        key, labels = key.strip(), self.labels()
        if key in labels:
            self.note.config(text=f"キー {key} は既にあります。表示名を変えるなら「表示名を変更」を使ってください")
            return False
        labels[key] = label
        return self.apply(labels, key)

    def rename(self, key, label):
        labels = self.labels()
        if key not in labels:
            self.note.config(text="一覧からタグを選んでください")
            return False
        if not label.strip():
            self.note.config(text="表示名を入れてください")
            return False
        labels[key] = label
        return self.apply(labels, key)

    def delete(self, key):
        labels = self.labels()
        if key not in labels:
            self.note.config(text="一覧からタグを選んでください")
            return False
        if key == eng.FALLBACK_CATEGORY:
            self.note.config(text=f"{key} は受け皿なので消せません（表示名は変えられます）")
            return False
        del labels[key]
        return self.apply(labels)

    def move(self, key, delta):
        keys = list(self.labels())
        if key not in keys:
            self.note.config(text="一覧からタグを選んでください")
            return False
        i = keys.index(key)
        j = max(0, min(len(keys) - 1, i + delta))
        keys.insert(j, keys.pop(i))
        labels = self.labels()
        return self.apply({k: labels[k] for k in keys}, key)


def main():
    if already_running():
        eng.log(eng.BASE, "already running, exiting")
        return 0
    engine = eng.Engine()
    ws = None
    if engine.settings["ws_enabled"]:
        from ws_server import WsServer
        ws = WsServer(engine)
    root = tk.Tk()
    App(root, engine, ws)
    if "--minimized" in sys.argv:
        root.iconify()
    engine.start()
    if ws is not None:
        ws.start()
    eng.log(eng.BASE, f"app started ({eng.APP_TITLE})")
    root.mainloop()
    eng.log(eng.BASE, "app exited")
    return 0


if __name__ == "__main__":
    sys.exit(main())
