"""Typing Speed Trainer - single file, no other files needed.

Just run it:   python typing_trainer.py
The window opens straight away. (If tkinter is missing it falls back to a
text version in the terminal.)

- Timer starts on your first keystroke, stops when the sentence is finished.
- Green = correct, red = wrong, live WPM / accuracy.
- Every attempt is saved with its date in  ~/TypingTrainer/history.json
- Best score + progress chart are shown in the window.
- Optional: put your own sentences (one per line) in
  ~/TypingTrainer/sentences.txt  or  next to this script.
"""

import json
import os
import random
import time
from datetime import datetime
from pathlib import Path

# ======================================================================
#  Core logic
# ======================================================================

DATA_DIR = Path.home() / "TypingTrainer"
HISTORY_FILE = DATA_DIR / "history.json"

DEFAULT_SENTENCES = [
    "for i in range(10): print(i)",
    "def add(a, b): return a + b",
    "numbers = [x * 2 for x in range(5) if x % 2 == 0]",
    "if (n % 2 == 0) { return true; } else { return false; }",
    "while (left <= right) { mid = (left + right) // 2; }",
    "for (int i = 0; i < n; i++) { sum += arr[i]; }",
    'my_dict = {"name": "Asha", "score": 95, "passed": True}',
    "class Stack: def __init__(self): self.items = []",
    "try: value = int(text) except ValueError: value = 0",
    "SELECT name, marks FROM students WHERE marks > 80 ORDER BY marks DESC;",
    "const double = (x) => x * 2; console.log([1, 2, 3].map(double));",
    "def fib(n): return n if n < 2 else fib(n - 1) + fib(n - 2)",
    "import os, sys, json; data = json.loads(open(sys.argv[1]).read())",
    'public static void main(String[] args) { System.out.println("Hello"); }',
    "lambda a, b: a if a > b else b",
    'with open("data.txt", "r") as f: lines = f.readlines()',
    "if (ptr != NULL && ptr->next != NULL) { ptr = ptr->next; }",
    "words = sorted(set(text.split()), key=lambda w: (-len(w), w))",
    "x = [[0] * cols for _ in range(rows)]",
    'git commit -m "fix: handle empty input" && git push origin main',
]


def _read_lines(path):
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def load_sentences():
    """Sentences from a file if the user made one, else the built-in list."""
    candidates = [DATA_DIR / "sentences.txt"]
    try:
        candidates.append(Path(__file__).resolve().parent / "sentences.txt")
    except Exception:
        pass
    for path in candidates:
        sentences = _read_lines(path)
        if sentences:
            return sentences
    return list(DEFAULT_SENTENCES)


def pick_sentence(sentences, last=None):
    if len(sentences) > 1 and last in sentences:
        sentences = [s for s in sentences if s != last]
    return random.choice(sentences)


class Timer:
    def __init__(self):
        self._start = None
        self._end = None

    def start(self):
        self._start = time.perf_counter()
        self._end = None

    def stop(self):
        if self._start is None:
            raise RuntimeError("Timer was never started")
        self._end = time.perf_counter()
        return self.elapsed

    @property
    def running(self):
        return self._start is not None and self._end is None

    @property
    def elapsed(self):
        if self._start is None:
            return 0.0
        end = self._end if self._end is not None else time.perf_counter()
        return end - self._start


def calculate_accuracy(target, typed):
    """% of characters correct by position; extra/missing chars count as errors."""
    if not target and not typed:
        return 100.0
    correct = sum(1 for a, b in zip(target, typed) if a == b)
    return round(100.0 * correct / max(len(target), len(typed)), 1)


def calculate_wpm(typed, seconds):
    """Gross WPM, 5 characters = 1 word."""
    if seconds <= 0:
        return 0.0
    return round((len(typed) / 5) / (seconds / 60), 1)


def calculate_net_wpm(target, typed, seconds):
    return round(calculate_wpm(typed, seconds) * calculate_accuracy(target, typed) / 100, 1)


def make_result(target, typed, seconds):
    return {
        "date": datetime.now().isoformat(timespec="seconds"),
        "wpm": calculate_wpm(typed, seconds),
        "net_wpm": calculate_net_wpm(target, typed, seconds),
        "accuracy": calculate_accuracy(target, typed),
        "seconds": round(seconds, 2),
        "chars": len(typed),
    }


def load_history(path=None):
    path = path or HISTORY_FILE
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_attempt(result, path=None):
    path = Path(path or HISTORY_FILE)
    history = load_history(path)
    history.append(result)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return history


def clear_history(path=None):
    path = Path(path or HISTORY_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[]", encoding="utf-8")


def best_attempt(history):
    return max(history, key=lambda r: r.get("net_wpm", 0), default=None)


def average(history, key, last_n=None):
    items = history[-last_n:] if last_n else history
    if not items:
        return 0.0
    return round(sum(r.get(key, 0) for r in items) / len(items), 1)


# ======================================================================
#  tkinter GUI
# ======================================================================

BG, FG, GOOD, BAD, DIM, ACCENT = "#1e1f26", "#e6e6e6", "#5fd068", "#ff6b6b", "#8a8d99", "#4da3ff"


def run_gui():
    import tkinter as tk
    from tkinter import messagebox, ttk

    class TypingApp(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title("Typing Speed Trainer")
            self.configure(bg=BG)
            self.geometry("820x640")
            self.minsize(700, 560)

            self.sentences = load_sentences()
            self.timer = Timer()
            self.target = ""
            self.finished = False
            self._tick_id = None

            self._build_ui()
            self.new_sentence()
            self.refresh_stats()
            self._bring_to_front()

        def _bring_to_front(self):
            # make sure the window appears on top of VS Code / the terminal
            self.update_idletasks()
            self.lift()
            self.attributes("-topmost", True)
            self.after(400, lambda: self.attributes("-topmost", False))
            self.focus_force()
            self.entry.focus_force()

        # ---------- UI ----------
        def _build_ui(self):
            style = ttk.Style(self)
            try:
                style.theme_use("clam")
            except tk.TclError:
                pass
            style.configure("TButton", padding=6)

            top = tk.Frame(self, bg=BG)
            top.pack(fill="x", padx=20, pady=(16, 6))
            tk.Label(top, text="Typing Speed Trainer", bg=BG, fg=ACCENT,
                     font=("Helvetica", 18, "bold")).pack(side="left")
            self.best_label = tk.Label(top, text="", bg=BG, fg=DIM, font=("Helvetica", 11))
            self.best_label.pack(side="right")

            self.target_box = tk.Text(self, height=3, wrap="word", bg="#262833", fg=DIM,
                                      font=("Courier", 16), relief="flat", padx=12, pady=12,
                                      cursor="arrow", takefocus=0)
            self.target_box.pack(fill="x", padx=20, pady=8)
            self.target_box.tag_configure("good", foreground=GOOD)
            self.target_box.tag_configure("bad", foreground=BAD, underline=True)
            self.target_box.tag_configure("rest", foreground=DIM)
            self.target_box.tag_configure("cursor", background="#3a3d4d")
            self.target_box.bind("<Key>", lambda e: "break")
            self.target_box.bind("<Button-1>", self._focus_entry)

            self.entry = tk.Entry(self, font=("Courier", 16), bg="#2e3040", fg=FG,
                                  insertbackground=FG, relief="flat")
            self.entry.pack(fill="x", padx=20, pady=4, ipady=8)
            self.entry.bind("<KeyRelease>", self.on_key)
            self.entry.bind("<Return>", lambda e: self.finish())

            live = tk.Frame(self, bg=BG)
            live.pack(fill="x", padx=20, pady=6)
            self.time_var = tk.StringVar(value="0.0 s")
            self.wpm_var = tk.StringVar(value="0 WPM")
            self.acc_var = tk.StringVar(value="100% acc")
            for var in (self.time_var, self.wpm_var, self.acc_var):
                tk.Label(live, textvariable=var, bg=BG, fg=FG,
                         font=("Helvetica", 14, "bold"), width=12).pack(side="left")

            btns = tk.Frame(self, bg=BG)
            btns.pack(fill="x", padx=20, pady=4)
            ttk.Button(btns, text="New sentence (Esc)", command=self.new_sentence).pack(side="left")
            ttk.Button(btns, text="Clear history", command=self.clear_history).pack(side="right")
            self.bind("<Escape>", lambda e: self.new_sentence())

            self.result_var = tk.StringVar(value="Start typing to begin the timer.")
            tk.Label(self, textvariable=self.result_var, bg=BG, fg=FG,
                     font=("Helvetica", 12), wraplength=760, justify="left").pack(
                fill="x", padx=20, pady=(8, 2))

            tk.Label(self, text="Progress (net WPM, last 30 attempts)", bg=BG, fg=DIM,
                     font=("Helvetica", 10)).pack(anchor="w", padx=20, pady=(8, 0))
            self.chart = tk.Canvas(self, bg="#262833", highlightthickness=0, height=200)
            self.chart.pack(fill="both", expand=True, padx=20, pady=(2, 16))
            self.chart.bind("<Configure>", lambda e: self.draw_chart())

        def _focus_entry(self, event=None):
            self.entry.focus_set()
            return "break"

        # ---------- test flow ----------
        def new_sentence(self):
            if self._tick_id:
                self.after_cancel(self._tick_id)
                self._tick_id = None
            self.target = pick_sentence(self.sentences, self.target)
            self.timer = Timer()
            self.finished = False
            self.entry.config(state="normal")
            self.entry.delete(0, "end")
            self.entry.focus_set()
            self.time_var.set("0.0 s")
            self.wpm_var.set("0 WPM")
            self.acc_var.set("100% acc")
            self.result_var.set("Start typing to begin the timer.")
            self.render_target("")

        def render_target(self, typed):
            box = self.target_box
            for tag in ("good", "bad", "rest", "cursor"):
                box.tag_remove(tag, "1.0", "end")
            box.delete("1.0", "end")
            box.insert("1.0", self.target)
            for i, ch in enumerate(self.target):
                if i < len(typed):
                    box.tag_add("good" if typed[i] == ch else "bad", f"1.{i}", f"1.{i + 1}")
                else:
                    box.tag_add("rest", f"1.{i}", f"1.{i + 1}")
            if len(typed) < len(self.target):
                box.tag_add("cursor", f"1.{len(typed)}", f"1.{len(typed) + 1}")

        def on_key(self, event):
            if self.finished:
                return
            typed = self.entry.get()
            if not typed:
                return
            if not self.timer.running:
                self.timer.start()
                self._tick()
            self.render_target(typed)
            self.update_live(typed)
            if len(typed) >= len(self.target):
                self.finish()

        def update_live(self, typed):
            secs = self.timer.elapsed
            self.time_var.set(f"{secs:.1f} s")
            self.wpm_var.set(f"{calculate_wpm(typed, secs):.0f} WPM")
            self.acc_var.set(f"{calculate_accuracy(self.target[:len(typed)], typed):.0f}% acc")

        def _tick(self):
            if self.timer.running and not self.finished:
                self.update_live(self.entry.get())
                self._tick_id = self.after(100, self._tick)

        def finish(self):
            typed = self.entry.get()
            if self.finished or not self.timer.running or not typed:
                return
            self.finished = True
            seconds = self.timer.stop()
            self.entry.config(state="disabled")
            result = make_result(self.target, typed, seconds)
            previous_best = best_attempt(load_history())
            try:
                save_attempt(result)
                saved_note = ""
            except OSError as exc:
                saved_note = f"\n(Could not save history: {exc})"
            msg = (f"{result['wpm']} WPM   |   {result['accuracy']}% accuracy   |   "
                   f"net {result['net_wpm']} WPM   |   {result['seconds']} s")
            if previous_best is None or result["net_wpm"] > previous_best["net_wpm"]:
                msg += "\nNew personal best!"
            msg += saved_note + "\nPress Esc for the next sentence."
            self.result_var.set(msg)
            self.time_var.set(f"{result['seconds']} s")
            self.wpm_var.set(f"{result['wpm']:.0f} WPM")
            self.acc_var.set(f"{result['accuracy']:.0f}% acc")
            self.refresh_stats()

        # ---------- history / chart ----------
        def refresh_stats(self):
            history = load_history()
            best = best_attempt(history)
            if best:
                self.best_label.config(
                    text=f"Best: {best['net_wpm']} net WPM   Avg(5): {average(history, 'net_wpm', 5)}")
            else:
                self.best_label.config(text="No attempts yet")
            self.draw_chart()

        def draw_chart(self):
            c = self.chart
            c.delete("all")
            history = load_history()[-30:]
            w, h = c.winfo_width(), c.winfo_height()
            if w < 50 or h < 50:
                return
            if len(history) < 2:
                c.create_text(w / 2, h / 2, fill=DIM, font=("Helvetica", 12),
                              text="Complete 2+ attempts to see your progress")
                return
            left, right, top, bottom = 44, 16, 14, 26
            values = [r["net_wpm"] for r in history]
            vmax = max(max(values), 10) * 1.1
            pw, ph = w - left - right, h - top - bottom
            for frac in (0, 0.5, 1):
                y = top + ph * (1 - frac)
                c.create_line(left, y, w - right, y, fill="#3a3d4d")
                c.create_text(left - 6, y, text=f"{vmax * frac:.0f}", fill=DIM,
                              anchor="e", font=("Helvetica", 9))
            n = len(values)
            pts = [(left + pw * i / (n - 1), top + ph * (1 - v / vmax))
                   for i, v in enumerate(values)]
            c.create_line(*[p for pt in pts for p in pt], fill=ACCENT, width=2)
            for x, y in pts:
                c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=ACCENT, outline="")
            bi = values.index(max(values))
            bx, by = pts[bi]
            c.create_oval(bx - 5, by - 5, bx + 5, by + 5, outline=GOOD, width=2)
            c.create_text(bx, max(by - 14, top + 4), text=f"best {values[bi]}", fill=GOOD,
                          font=("Helvetica", 9, "bold"))
            c.create_text(left, h - 10, text="older", fill=DIM, anchor="w", font=("Helvetica", 9))
            c.create_text(w - right, h - 10, text="latest", fill=DIM, anchor="e",
                          font=("Helvetica", 9))

        def clear_history(self):
            if messagebox.askyesno("Clear history", "Delete all saved attempts?"):
                clear_history()
                self.refresh_stats()

    TypingApp().mainloop()


# ======================================================================
#  Text fallback (only used if tkinter is not available)
# ======================================================================

def run_cli():
    print("tkinter not found - using the text version.\n"
          "(Windows: re-run the Python installer and tick 'tcl/tk and IDLE'.)")
    sentences, last = load_sentences(), None
    while True:
        print("\n=== Typing Speed Trainer ===")
        print("1) Take a test   2) Stats   3) Quit")
        choice = input("> ").strip()
        if choice == "1":
            last = pick_sentence(sentences, last)
            print(f"\n    {last}\n")
            input("Press Enter to start... ")
            timer = Timer()
            timer.start()
            typed = input("    ")
            timer.stop()
            if typed.strip():
                r = make_result(last, typed, timer.elapsed)
                save_attempt(r)
                print(f"\n{r['wpm']} WPM | {r['accuracy']}% accuracy | net {r['net_wpm']} WPM")
        elif choice == "2":
            h = load_history()
            if not h:
                print("No attempts yet.")
                continue
            b = best_attempt(h)
            print(f"Attempts: {len(h)}  Best: {b['net_wpm']} net WPM  Avg(5): {average(h, 'net_wpm', 5)}")
            for r in h[-10:]:
                print(f"  {r['date']}  {r['wpm']:>6} wpm  {r['accuracy']:>5}%  net {r['net_wpm']:>6}")
        elif choice == "3":
            break


def main():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        run_cli()
        return
    run_gui()


if __name__ == "__main__":
    main()
