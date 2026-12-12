"""ツールチップ（tooltip.py）と、画面の各部品に付けた説明のテスト。

窓を実際に作るので、画面の無い環境では飛ばす。音は出ず、通信もしない。
"""
import os
import re
import sys
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import app as appmod  # noqa: E402
import engine as eng  # noqa: E402
import i18n  # noqa: E402
import tooltip  # noqa: E402
from tooltip import Tooltip  # noqa: E402


class TipStringsTest(unittest.TestCase):
    """画面が無くても確かめられること。"""

    def test_every_tip_used_in_the_window_has_a_string_and_none_is_left_over(self):
        with open(os.path.join(ROOT, "app.py"), encoding="utf-8") as f:
            source = f.read()
        used = set(re.findall(r'"(tip\.[a-z_.]+)"', source))
        used |= {"tip.col." + c for c in ("time", "category", "source", "ip", "model", "status", "text")}
        used.discard("tip.col.")
        defined = {k for k in i18n.STRINGS if k.startswith("tip.")}
        self.assertEqual(used - defined, set())
        self.assertEqual(defined - used, set())
        self.assertGreaterEqual(len(defined), 40)

    def test_delay_is_about_half_a_second(self):
        self.assertEqual(tooltip.DELAY_MS, 500)


class GuiCase(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f"no display: {e}")
        self.addCleanup(self.destroy_root)

    def destroy_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def pump(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.root.update()
            time.sleep(0.01)


class TooltipTest(GuiCase):
    def make(self, text="説明", delay=60):
        button = ttk.Button(self.root, text="ボタン")
        button.pack()
        self.root.update()
        return button, Tooltip(button, text, delay=delay)

    def label_text(self, tip):
        return tip.tip.winfo_children()[0].cget("text")

    def test_appears_after_the_delay_and_not_before(self):
        _button, tip = self.make(delay=300)
        tip.schedule()
        self.pump(0.12)
        self.assertIsNone(tip.tip)  # まだ出ない
        self.pump(0.4)
        self.assertIsNotNone(tip.tip)
        self.assertEqual(self.label_text(tip), "説明")

    def test_disappears_on_leave_click_key_and_wheel(self):
        button, tip = self.make()
        self.assertIn("<Leave>", tooltip.HIDE_EVENTS)
        self.assertIn("<ButtonPress>", tooltip.HIDE_EVENTS)
        self.assertIn("<KeyPress>", tooltip.HIDE_EVENTS)
        self.assertIn("<MouseWheel>", tooltip.HIDE_EVENTS)
        for sequence in tooltip.HIDE_EVENTS + ["<Enter>", "<Motion>", "<Destroy>"]:
            self.assertTrue(button.bind(sequence), sequence)  # 部品に結び付いている
        tip.schedule()
        self.pump(0.2)
        self.assertIsNotNone(tip.tip)
        tip.hide()
        self.assertIsNone(tip.tip)

    def test_leaving_before_the_delay_cancels_it(self):
        _button, tip = self.make(delay=150)
        tip.schedule()
        self.pump(0.05)
        tip.hide()
        self.pump(0.3)
        self.assertIsNone(tip.tip)

    def test_moving_restarts_the_wait_and_keeps_a_shown_tip(self):
        _button, tip = self.make(delay=200)
        tip.schedule()
        for _ in range(4):  # 動いている間は出ない
            self.pump(0.1)
            tip.on_motion()
        self.assertIsNone(tip.tip)
        self.pump(0.35)
        shown = tip.tip
        self.assertIsNotNone(shown)
        tip.on_motion()  # 出ているものは、同じ説明なら動いても消えない
        self.assertIs(tip.tip, shown)

    def test_text_function_is_called_each_time_and_can_change_under_the_pointer(self):
        texts = ["一つ目"]
        _button, tip = self.make(text=lambda: texts[0])
        tip.show()
        self.assertEqual(self.label_text(tip), "一つ目")
        texts[0] = "二つ目"  # 履歴の見出しを隣の列へ動いたとき
        tip.on_motion()
        self.assertIsNone(tip.tip)
        self.pump(0.2)
        self.assertEqual(self.label_text(tip), "二つ目")
        tip.hide()
        texts[0] = ""  # 説明の無い場所では何も出さない
        tip.show()
        self.assertIsNone(tip.tip)

    def test_goes_away_by_itself_after_a_while(self):
        old = tooltip.HIDE_MS
        tooltip.HIDE_MS = 150
        self.addCleanup(setattr, tooltip, "HIDE_MS", old)
        _button, tip = self.make()
        tip.show()
        self.assertIsNotNone(tip.tip)
        self.pump(0.35)
        self.assertIsNone(tip.tip)

    def test_destroying_the_widget_while_waiting_or_showing_is_safe(self):
        button, tip = self.make(delay=100)
        tip.schedule()
        button.destroy()
        self.pump(0.25)
        self.assertIsNone(tip.tip)
        button, tip = self.make()
        tip.show()
        button.destroy()
        self.pump(0.05)
        tip.hide()
        tip.show()  # 部品がもう無い

    def test_existing_bindings_on_the_widget_still_work(self):
        clicks = []
        button = ttk.Button(self.root, text="x")
        button.pack()
        button.bind("<ButtonPress>", lambda e: clicks.append(1))
        Tooltip(button, "説明")
        self.root.update()
        button.event_generate("<ButtonPress>", button=1)
        self.root.update()
        self.assertEqual(clicks, [1])

    def test_stays_on_the_screen(self):
        _button, tip = self.make()
        w = tip.widget
        right = w.winfo_vrootx() + w.winfo_vrootwidth()
        bottom = w.winfo_vrooty() + w.winfo_vrootheight()
        x, y = tip._position(300, 80)
        self.assertLessEqual(x + 300, right)
        self.assertLessEqual(y + 80, bottom)
        px, py = w.winfo_pointerxy()
        self.assertFalse(x <= px < x + 300 and y <= py < y + 80)  # マウスの下には置かない


class AppTipsTest(GuiCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = eng.Engine(base=self.tmp.name, tts=None, player=None)
        self.addCleanup(i18n.set_language, i18n.language())
        self.app = appmod.App(self.root, self.engine, None, None)
        self.addCleanup(lambda: self.root.after_cancel(self.app._poll_job))
        self.root.update()

    def texts(self, owner):
        return [tip.current_text() for tip in owner.tips]

    def test_main_window_controls_have_tips_in_both_languages(self):
        seen = {}
        for lang in i18n.LANGUAGES:
            self.engine.update_settings(language=lang)
            self.app.rebuild()
            self.root.update()
            texts = self.texts(self.app)
            self.assertGreaterEqual(len(texts), 25)
            # 空になりうるのは履歴だけ（マウスの位置で決まる）
            self.assertLessEqual(sum(1 for text in texts if not text), 1, lang)
            seen[lang] = texts
            for key in ("tip.speech_on", "tip.volume", "tip.voice_id", "tip.model", "tip.edit_tags",
                        "tip.clear_queue", "tip.stop", "tip.replay_selected", "tip.regen_button",
                        "tip.shared.enable", "tip.shared.choose", "tip.shared.interval",
                        "tip.shared.cleanup", "tip.cat"):
                expected = i18n.t(key, key="report") if key == "tip.cat" else i18n.t(key)
                self.assertIn(expected, texts, key)
        self.assertNotEqual(seen["ja"], seen["en"])

    def test_every_tag_checkbox_names_its_key(self):
        texts = self.texts(self.app)
        for key in self.engine.category_keys():
            self.assertIn(i18n.t("tip.cat", key=key), texts)

    def test_history_tip_depends_on_what_is_under_the_pointer(self):
        self.engine.compose("履歴の行")
        self.app.refresh_history()
        self.root.update()
        tree = self.app.tree
        x = 0
        for col in tree["columns"]:
            width = tree.column(col, "width")
            self.assertEqual(self.app.tree_tip_at(x + width // 2, 8), i18n.t("tip.col." + col), col)
            x += width
        row = tree.get_children()[0]
        bx, by, bw, bh = tree.bbox(row)
        self.assertEqual(self.app.tree_tip_at(bx + 20, by + bh // 2), i18n.t("tip.row"))
        self.assertEqual(self.app.tree_tip_at(20, tree.winfo_height() - 4), "")  # 行の無い余白

    def test_small_windows_have_tips_too(self):
        self.app.open_composer()
        self.app.open_tag_editor()
        self.root.update()
        composer, editor = self.texts(self.app.composer), self.texts(self.app.tag_editor)
        self.assertGreaterEqual(len(composer), 8)
        self.assertEqual(len(editor), 7)
        self.assertTrue(all(composer + editor))
        self.assertIn(i18n.t("tip.composer.speak"), composer)
        self.assertIn(i18n.t("tip.tags.delete"), editor)

    def test_a_tip_really_pops_up_over_a_control(self):
        tip = next(t for t in self.app.tips if t.current_text() == i18n.t("tip.clear_queue"))
        tip.delay = 50
        tip.schedule()
        self.pump(0.25)
        self.assertIsNotNone(tip.tip)
        self.assertEqual(tip.tip.winfo_children()[0].cget("text"), i18n.t("tip.clear_queue"))
        self.app.rebuild()  # 言語の切り替えで作り直しても、出たままの説明が残らない
        self.root.update()
        self.assertIsNone(tip.tip)


if __name__ == "__main__":
    unittest.main()
