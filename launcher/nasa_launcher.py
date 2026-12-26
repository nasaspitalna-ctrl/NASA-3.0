import argparse
import json
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from urllib.request import urlopen
from urllib.error import URLError


ROOT = Path(__file__).resolve().parents[1]
CORE_FILE = ROOT / "core" / "nasa_core.py"
LOG_FILE = ROOT / "logs" / "core.log"

CORE_URL = "http://127.0.0.1:8766/health"
OLLAMA_URL = "http://127.0.0.1:11434/api/tags"


def check_url(url):
    try:
        with urlopen(url, timeout=2) as response:
            data = response.read().decode("utf-8")
            return True, json.loads(data)
    except Exception as exc:
        return False, str(exc)


def console_check():
    print("=== NASA 3.0 DIAGNOSTICS ===")

    core_ok, core_data = check_url(CORE_URL)
    ollama_ok, ollama_data = check_url(OLLAMA_URL)

    print("NASA Core:", "ONLINE" if core_ok else "OFFLINE")
    if core_ok:
        print(json.dumps(core_data, ensure_ascii=False, indent=2))

    print("Ollama:", "ONLINE" if ollama_ok else "OFFLINE")
    if ollama_ok:
        models = ollama_data.get("models", [])
        print("Installed models:", len(models))
        for model in models:
            print(" -", model.get("name", "unknown"))

    print("Diagnostics completed.")
    print("No application or external service actions were performed.")


class NASAApplication:
    def __init__(self, root):
        self.root = root
        self.process = None

        root.title("NASA 3.0 Launcher")
        root.geometry("650x470")
        root.minsize(550, 400)

        self.status = tk.StringVar(value="NASA Core: NOT STARTED")
        self.ollama_status = tk.StringVar(value="Ollama: UNKNOWN")

        self.build_ui()
        self.refresh_status()

        root.protocol("WM_DELETE_WINDOW", self.close)

    def build_ui(self):
        frame = ttk.Frame(self.root, padding=22)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame, text="NASA 3.0",
            font=("Segoe UI", 25, "bold")
        ).pack(anchor="w")

        ttk.Label(
            frame, text="Autonomous AI Software Developer",
            font=("Segoe UI", 10)
        ).pack(anchor="w", pady=(0, 20))

        status_box = ttk.LabelFrame(frame, text="System status", padding=14)
        status_box.pack(fill="x", pady=5)

        ttk.Label(
            status_box, textvariable=self.status,
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", pady=4)

        ttk.Label(
            status_box, textvariable=self.ollama_status
        ).pack(anchor="w", pady=4)

        buttons = ttk.LabelFrame(frame, text="Controls", padding=14)
        buttons.pack(fill="x", pady=12)

        ttk.Button(
            buttons, text="Start NASA Core",
            command=self.start_core
        ).pack(fill="x", pady=4)

        ttk.Button(
            buttons, text="Stop NASA Core",
            command=self.stop_core
        ).pack(fill="x", pady=4)

        ttk.Button(
            buttons, text="Check system",
            command=self.refresh_status
        ).pack(fill="x", pady=4)

        ttk.Button(
            buttons, text="Open workspace",
            command=lambda: self.open_folder("workspace")
        ).pack(fill="x", pady=4)

        ttk.Button(
            buttons, text="Open logs",
            command=lambda: self.open_folder("logs")
        ).pack(fill="x", pady=4)

        ttk.Label(
            frame,
            text="Safe foundation mode · External access disabled",
            foreground="gray"
        ).pack(anchor="w", pady=10)

    def refresh_status(self):
        core_ok, _ = check_url(CORE_URL)
        ollama_ok, _ = check_url(OLLAMA_URL)

        self.status.set(
            "NASA Core: ONLINE" if core_ok
            else "NASA Core: OFFLINE"
        )

        self.ollama_status.set(
            "Ollama: ONLINE" if ollama_ok
            else "Ollama: OFFLINE"
        )

    def start_core(self):
        if check_url(CORE_URL)[0]:
            self.status.set("NASA Core: ALREADY RUNNING")
            return

        if not CORE_FILE.is_file():
            self.status.set("NASA Core: FILE NOT FOUND")
            return

        try:
            log_handle = open(LOG_FILE, "a", encoding="utf-8")
            try:
                self.process = subprocess.Popen(
                    [sys.executable, str(CORE_FILE)],
                    cwd=str(ROOT),
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    shell=False
                )
            finally:
                log_handle.close()

            self.status.set("NASA Core: STARTING...")
            self.root.after(700, self.refresh_status)

        except Exception as exc:
            self.status.set("START ERROR: " + str(exc))

    def stop_core(self):
        if self.process is None or self.process.poll() is not None:
            self.status.set("NASA Core: NOT STARTED BY THIS LAUNCHER")
            self.refresh_status()
            return

        self.process.terminate()

        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)

        self.process = None
        self.status.set("NASA Core: STOPPED")
        self.refresh_status()

    def open_folder(self, name):
        import os
        path = ROOT / name
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(str(path))

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.stop_core()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    if args.check:
        console_check()
        return

    root = tk.Tk()
    NASAApplication(root)
    root.mainloop()


if __name__ == "__main__":
    main()