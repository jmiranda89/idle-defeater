import ctypes
import subprocess
import threading
import time
import tkinter as tk
from tkinter import messagebox
from tkinter import ttk


ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

SW_RESTORE = 9


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("union",)
    _fields_ = [
        ("type", ctypes.c_ulong),
        ("union", INPUT_UNION),
    ]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


def send_input(*inputs: INPUT) -> None:
    input_array = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), ctypes.byref(input_array), ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise ctypes.WinError()


def move_mouse_relative(dx: int, dy: int) -> None:
    mouse_input = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(
            dx=dx,
            dy=dy,
            mouseData=0,
            dwFlags=MOUSEEVENTF_MOVE,
            time=0,
            dwExtraInfo=0,
        ),
    )
    send_input(mouse_input)


def type_unicode_text(text: str) -> None:
    events = []
    for character in text:
        scan_code = ord(character)
        events.append(
            INPUT(
                type=INPUT_KEYBOARD,
                ki=KEYBDINPUT(
                    wVk=0,
                    wScan=scan_code,
                    dwFlags=KEYEVENTF_UNICODE,
                    time=0,
                    dwExtraInfo=0,
                ),
            )
        )
        events.append(
            INPUT(
                type=INPUT_KEYBOARD,
                ki=KEYBDINPUT(
                    wVk=0,
                    wScan=scan_code,
                    dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                    time=0,
                    dwExtraInfo=0,
                ),
            )
        )
    send_input(*events)


def get_idle_duration_seconds() -> float:
    last_input_info = LASTINPUTINFO()
    last_input_info.cbSize = ctypes.sizeof(LASTINPUTINFO)

    if not user32.GetLastInputInfo(ctypes.byref(last_input_info)):
        raise ctypes.WinError()

    milliseconds_since_boot = kernel32.GetTickCount()
    idle_ms = milliseconds_since_boot - last_input_info.dwTime
    return idle_ms / 1000.0


def find_notepad_window() -> int:
    return user32.FindWindowW("Notepad", None)


def open_or_focus_notepad() -> int:
    window = find_notepad_window()
    if not window:
        subprocess.Popen(["notepad.exe"])
        deadline = time.time() + 5
        while time.time() < deadline:
            window = find_notepad_window()
            if window:
                break
            time.sleep(0.1)

    if not window:
        raise RuntimeError("Could not find or open Notepad.")

    user32.ShowWindow(window, SW_RESTORE)
    user32.SetForegroundWindow(window)
    time.sleep(0.15)
    return window


class IdleDefeaterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("Idle Defeater")
        self.geometry("460x360")
        self.resizable(False, False)

        self.running = threading.Event()
        self.worker: threading.Thread | None = None

        self.interval_seconds = tk.DoubleVar(value=20.0)
        self.move_pixels = tk.IntVar(value=1)
        self.enable_notepad = tk.BooleanVar(value=False)
        self.notepad_text = tk.StringVar(value=".")
        self.notepad_every = tk.IntVar(value=6)
        self.status_text = tk.StringVar(value="Ready.")
        self.idle_text = tk.StringVar(value="Idle time: --")

        self._build_ui()
        self.after(500, self._refresh_idle_time)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        padding = {"padx": 18, "pady": 8}

        title = ttk.Label(self, text="Idle Defeater", font=("Segoe UI", 18, "bold"))
        title.pack(anchor="w", padx=18, pady=(18, 2))

        subtitle = ttk.Label(
            self,
            text="Move the mouse slightly on a timer. Optional Notepad typing is off by default.",
            wraplength=410,
        )
        subtitle.pack(anchor="w", padx=18, pady=(0, 10))

        frame = ttk.Frame(self)
        frame.pack(fill="x", **padding)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Mouse interval").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(
            frame,
            from_=2,
            to=3600,
            increment=1,
            textvariable=self.interval_seconds,
            width=10,
        ).grid(row=0, column=1, sticky="w", padx=(14, 0))
        ttk.Label(frame, text="seconds").grid(row=0, column=2, sticky="w", padx=(8, 0))

        ttk.Label(frame, text="Movement").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Spinbox(
            frame,
            from_=1,
            to=25,
            increment=1,
            textvariable=self.move_pixels,
            width=10,
        ).grid(row=1, column=1, sticky="w", padx=(14, 0), pady=(10, 0))
        ttk.Label(frame, text="pixels").grid(row=1, column=2, sticky="w", padx=(8, 0), pady=(10, 0))

        notepad_box = ttk.Checkbutton(
            self,
            text="Also type into Notepad",
            variable=self.enable_notepad,
        )
        notepad_box.pack(anchor="w", **padding)

        notepad_frame = ttk.Frame(self)
        notepad_frame.pack(fill="x", **padding)
        notepad_frame.columnconfigure(1, weight=1)

        ttk.Label(notepad_frame, text="Text").grid(row=0, column=0, sticky="w")
        ttk.Entry(notepad_frame, textvariable=self.notepad_text, width=20).grid(
            row=0,
            column=1,
            sticky="we",
            padx=(14, 0),
        )

        ttk.Label(notepad_frame, text="Type every").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Spinbox(
            notepad_frame,
            from_=1,
            to=120,
            increment=1,
            textvariable=self.notepad_every,
            width=10,
        ).grid(row=1, column=1, sticky="w", padx=(14, 0), pady=(10, 0))
        ttk.Label(notepad_frame, text="mouse moves").grid(
            row=1,
            column=2,
            sticky="w",
            padx=(8, 0),
            pady=(10, 0),
        )

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=18, pady=(16, 8))

        self.start_button = ttk.Button(buttons, text="Start", command=self.start)
        self.start_button.pack(side="left")

        self.stop_button = ttk.Button(buttons, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=(8, 0))

        ttk.Label(self, textvariable=self.idle_text).pack(anchor="w", padx=18, pady=(10, 0))
        ttk.Label(self, textvariable=self.status_text, wraplength=410).pack(anchor="w", padx=18, pady=(4, 0))

    def start(self) -> None:
        try:
            interval = max(2.0, float(self.interval_seconds.get()))
            pixels = max(1, int(self.move_pixels.get()))
            notepad_every = max(1, int(self.notepad_every.get()))
        except (tk.TclError, ValueError):
            messagebox.showerror("Invalid settings", "Use numbers for interval, movement, and Notepad frequency.")
            return

        self.running.set()
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status_text.set("Running.")

        self.worker = threading.Thread(
            target=self._run_loop,
            args=(interval, pixels, notepad_every),
            daemon=True,
        )
        self.worker.start()

    def stop(self) -> None:
        self.running.clear()
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.status_text.set("Stopped.")

    def _run_loop(self, interval: float, pixels: int, notepad_every: int) -> None:
        move_count = 0
        direction = 1

        while self.running.is_set():
            try:
                move_mouse_relative(pixels * direction, 0)
                time.sleep(0.05)
                move_mouse_relative(-pixels * direction, 0)

                direction *= -1
                move_count += 1

                if self.enable_notepad.get() and move_count % notepad_every == 0:
                    open_or_focus_notepad()
                    type_unicode_text(self.notepad_text.get())

                self._set_status(f"Last action: move #{move_count} at {time.strftime('%I:%M:%S %p')}.")
            except Exception as exc:
                self.running.clear()
                self._set_status(f"Error: {exc}")
                self.after(0, self.stop)
                return

            for _ in range(int(interval * 10)):
                if not self.running.is_set():
                    return
                time.sleep(0.1)

    def _set_status(self, text: str) -> None:
        self.after(0, self.status_text.set, text)

    def _refresh_idle_time(self) -> None:
        try:
            self.idle_text.set(f"Idle time: {get_idle_duration_seconds():.1f} seconds")
        except Exception as exc:
            self.idle_text.set(f"Idle time: unavailable ({exc})")
        self.after(500, self._refresh_idle_time)

    def _on_close(self) -> None:
        self.running.clear()
        self.destroy()


if __name__ == "__main__":
    app = IdleDefeaterApp()
    app.mainloop()
