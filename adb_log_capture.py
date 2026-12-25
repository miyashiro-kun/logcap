import tkinter as tk
from tkinter import filedialog, messagebox
import subprocess
import threading
import os
import re
import sys
import time
import shutil
from datetime import datetime

import md3

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ADB = "adb"


def setup_adb():
    """Copy the bundled adb out of the temporary exe folder and return its path."""
    bundle = os.path.join(getattr(sys, "_MEIPASS", ""), "platform-tools")
    if not (getattr(sys, "frozen", False) and os.path.isdir(bundle)):
        return "adb"  # running from source: use adb from PATH
    target = os.path.join(os.environ["LOCALAPPDATA"], "ADBLogCapture", "platform-tools")
    os.makedirs(target, exist_ok=True)
    for name in os.listdir(bundle):
        try:
            shutil.copy2(os.path.join(bundle, name), os.path.join(target, name))
        except OSError:
            pass  # file is in use by a running adb server
    return os.path.join(target, "adb.exe")


class ADBLogCaptureApp:
    """
    ADB Log Capture Tool

    This tool provides a simple GUI for capturing dmesg, xlog, and logcat logs
    from an Android device. It allows selecting the output directory, optionally
    naming the iteration folder, choosing which logs to capture, and starting/stopping
    the logging process. Upon stopping, it opens the directory with the collected logs.
    """

    def __init__(self, master):
        self.master = master
        self.master.title("ADB Log Capture")
        
        # Variables for logging control
        self.stop_requested = False
        self.dmesg_thread = None
        self.xlog_thread = None
        self.logcat_thread = None

        self.dmesg_proc = None
        self.xlog_proc = None
        self.logcat_proc = None

        # User-configurable variables
        self.output_dir = tk.StringVar(value=os.getcwd())
        self.iteration_name = tk.StringVar(value="")
        self.capture_dmesg = tk.BooleanVar(value=True)
        self.capture_xlog = tk.BooleanVar(value=True)
        self.capture_logcat = tk.BooleanVar(value=True)

        self.capture_diag = tk.BooleanVar(value=True)
        self.package_name = tk.StringVar(value="com.ian.touchtrail")
        self.settings_filter = tk.StringVar(value="aod|doze|pearl")
        self.diag_thread = None
        self.diag_stop = threading.Event()
        self.diag_options = None  # (package, regex) of the running session

        self.run_directory = None

        self.setup_ui()
        self.master.protocol("WM_DELETE_WINDOW", self.on_close)

    def setup_ui(self):
        """Build the Material Design 3 interface."""
        self.master.configure(bg=md3.SURFACE)
        main = tk.Frame(self.master, bg=md3.SURFACE, padx=24, pady=20)
        main.pack(fill="both", expand=True)

        def label(parent, text="", size=10, color=md3.ON_SURFACE_VARIANT, bold=False, **kw):
            return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w", justify="left",
                            font=(md3.FONT, size, "bold" if bold else "normal"), **kw)

        def card(title):
            c = md3.Card(main)
            c.pack(fill="x", pady=(0, 12))
            label(c.body, title, 11, md3.ON_SURFACE, True).pack(fill="x", pady=(0, 8))
            return c.body

        header = tk.Frame(main, bg=md3.SURFACE)
        header.pack(fill="x", pady=(0, 4))
        label(header, "ADB Log Capture", 20, md3.ON_SURFACE).pack(side="left")
        md3.Button(header, "About", self.show_about, "outlined").pack(side="right")
        label(main, "Connect one device with USB debugging enabled.").pack(fill="x", pady=(0, 16))

        body = card("Output folder")
        md3.Button(body, "Browse", self.browse_directory, "tonal").pack(side="right", padx=(12, 0))
        label(body, textvariable=self.output_dir, wraplength=320).pack(side="left", fill="x", expand=True)

        body = card("Iteration name (optional)")
        field = tk.Frame(body, bg=md3.OUTLINE, padx=1, pady=1)
        field.pack(fill="x")
        entry = tk.Entry(field, textvariable=self.iteration_name, relief="flat", bd=8,
                         font=(md3.FONT, 11), bg=md3.SURFACE, fg=md3.ON_SURFACE,
                         insertbackground=md3.PRIMARY)
        entry.pack(fill="x")
        entry.bind("<FocusIn>", lambda e: field.config(bg=md3.PRIMARY, padx=2, pady=2))
        entry.bind("<FocusOut>", lambda e: field.config(bg=md3.OUTLINE, padx=1, pady=1))

        body = card("Logs to capture")
        for name, var in (("dmesg", self.capture_dmesg), ("xlog", self.capture_xlog),
                          ("logcat", self.capture_logcat),
                          ("diagnostik", self.capture_diag)):
            md3.Chip(body, name, var).pack(side="left", padx=(0, 8))

        body = card("Diagnostik")
        for text, var in (("Package (exit-info)", self.package_name),
                          ("Filter settings secure (regex)", self.settings_filter)):
            label(body, text).pack(fill="x")
            tk.Entry(body, textvariable=var, relief="flat", bd=6, font=(md3.FONT, 10),
                     bg=md3.SURFACE, fg=md3.ON_SURFACE,
                     insertbackground=md3.PRIMARY).pack(fill="x", pady=(0, 6))

        buttons = tk.Frame(main, bg=md3.SURFACE)
        buttons.pack(fill="x", pady=(4, 12))
        self.start_button = md3.Button(buttons, "Start logging", self.start_logging)
        self.start_button.pack(side="left")
        self.stop_button = md3.Button(buttons, "Stop logging", self.stop_logging, "tonal")
        self.stop_button.pack(side="left", padx=8)
        self.stop_button.config(state=tk.DISABLED)

        self.status_label = label(main, "Status: Not started.", 9, wraplength=470)
        self.status_label.pack(fill="x")

    def on_close(self):
        """Stop running captures before closing."""
        self.stop_requested = True
        self.diag_stop.set()
        for proc in [self.dmesg_proc, self.xlog_proc, self.logcat_proc]:
            if proc and proc.poll() is None:
                proc.terminate()
        self.master.destroy()

    def show_about(self):
        """Display the about information."""
        messagebox.showinfo("About", "Author: Abhinav Saurabh (Display Team)")

    def browse_directory(self):
        """Open a file dialog to browse for the output directory."""
        directory = filedialog.askdirectory(initialdir=self.output_dir.get())
        if directory:
            self.output_dir.set(directory)

    def start_logging(self):
        """Start capturing selected logs."""
        self.stop_requested = False

        # Check if at least one log is selected
        if not (self.capture_dmesg.get() or self.capture_xlog.get() or self.capture_logcat.get()
                or self.capture_diag.get()):
            messagebox.showwarning("No Logs Selected", "Please select at least one log type to capture.")
            return

        # Validate output directory
        if not os.path.isdir(self.output_dir.get()):
            messagebox.showerror("Error", "The selected output directory does not exist.")
            return

        self.diag_options = None
        if self.capture_diag.get():
            package = self.package_name.get().strip()
            if not re.fullmatch(r"[A-Za-z0-9_.]+", package):
                messagebox.showerror("Error", "Isi nama package, misalnya com.ian.touchtrail.")
                return
            try:
                pattern = re.compile(self.settings_filter.get().strip(), re.IGNORECASE)
            except re.error as e:
                messagebox.showerror("Error", f"Regex filter tidak valid: {e}")
                return
            self.diag_options = (package, pattern)

        self.update_status("Preparing device...")

        # Start the server without pipes, otherwise communicate() can hang on Windows
        subprocess.run([ADB, "start-server"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        code, out, err = self.run_adb_command("get-state")
        if code != 0 or out.strip() != "device":
            messagebox.showerror("Device not ready",
                                 err.strip() or "Connect one device and allow USB debugging.")
            self.update_status("Device not ready.")
            return

        # Determine run directory name
        custom_name = self.iteration_name.get().strip()
        if custom_name:
            folder_name = f"logs_{custom_name}"
        else:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            folder_name = f"logs_{timestamp}"

        self.run_directory = os.path.join(self.output_dir.get(), folder_name)
        os.makedirs(self.run_directory, exist_ok=True)

        # Prepare device (may require a rooted device)
        self.run_adb_command("root")
        self.run_adb_command("wait-for-device")
        self.run_adb_command("remount")
        self.run_adb_command("shell mount -t debugfs none /sys/kernel/debug")
        if self.diag_options:
            # "logcat -c" below also clears the crash buffer, so save it first
            self.save_command("crash_before.txt", ["logcat", "-b", "crash", "-d"])
        self.run_adb_command("logcat -c")
        self.run_adb_command("logcat -G 256M")

        # Disable start, enable stop
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)

        # Start capturing logs in separate threads
        self.update_status("Starting logging...")

        if self.capture_dmesg.get():
            dmesg_path = os.path.join(self.run_directory, "dmesg.txt")
            self.dmesg_thread = threading.Thread(target=self.capture_output, args=([ADB, "shell", "dmesg", "-w"], dmesg_path, "dmesg_proc"))
            self.dmesg_thread.start()

        if self.capture_xlog.get():
            xlog_path = os.path.join(self.run_directory, "xlog_out.txt")
            self.xlog_thread = threading.Thread(target=self.capture_output, args=([ADB, "shell", "while true; do cat /d/dri/0/debug/dump; echo \"newdump\"; done;"], xlog_path, "xlog_proc"))
            self.xlog_thread.start()

        if self.capture_logcat.get():
            logcat_path = os.path.join(self.run_directory, "logcat.txt")
            self.logcat_thread = threading.Thread(target=self.capture_output, args=([ADB, "logcat"], logcat_path, "logcat_proc"))
            self.logcat_thread.start()

        if self.diag_options:
            self.save_settings("start")
            self.diag_stop.clear()
            self.diag_thread = threading.Thread(target=self.poll_wakefulness)
            self.diag_thread.start()

        self.update_status(f"Logging started. Logs are being saved to: {self.run_directory}")

    def stop_logging(self):
        """Stop logging processes and open the run directory."""
        self.update_status("Stopping logging...")
        self.stop_requested = True

        # Terminate processes
        for proc in [self.dmesg_proc, self.xlog_proc, self.logcat_proc]:
            if proc and proc.poll() is None:
                proc.terminate()

        # Wait for threads to finish
        if self.dmesg_thread: self.dmesg_thread.join(timeout=2)
        if self.xlog_thread: self.xlog_thread.join(timeout=2)
        if self.logcat_thread: self.logcat_thread.join(timeout=2)

        if self.diag_options:
            self.update_status("Menyimpan diagnostik...")
            self.diag_stop.set()
            self.diag_thread.join()
            package = self.diag_options[0]
            self.save_settings("stop")
            self.save_command("exit_info.txt", ["shell", "dumpsys", "activity", "exit-info", package])
            self.save_command("crash.txt", ["logcat", "-b", "crash", "-d"])

        # Restore button states
        self.start_button.config(state=tk.NORMAL)
        self.stop_button.config(state=tk.DISABLED)
        self.update_status("Logging stopped.")

        # Open the folder where logs were stored
        if self.run_directory and os.path.isdir(self.run_directory):
            os.startfile(self.run_directory)  # Windows-specific

    def adb_text(self, args):
        """Run adb and return its output (or the error message) as text."""
        try:
            p = subprocess.run([ADB] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               encoding="utf-8", errors="replace", timeout=30,
                               stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return "adb command timed out\n"
        return p.stdout

    def save_command(self, name, args):
        with open(os.path.join(self.run_directory, name), "w", encoding="utf-8") as f:
            f.write(self.adb_text(args))

    def save_settings(self, moment):
        """Append the filtered "settings list secure" output."""
        pattern = self.diag_options[1]
        lines = self.adb_text(["shell", "settings", "list", "secure"]).splitlines()
        found = [line for line in lines if pattern.search(line) or line.startswith(("adb:", "error:"))]
        mode = "w" if moment == "start" else "a"
        with open(os.path.join(self.run_directory, "settings_secure.txt"), mode, encoding="utf-8") as f:
            f.write(f"== {moment} {datetime.now():%m-%d %H:%M:%S}\n")
            f.write("\n".join(found or ["(tidak ada yang cocok)"]) + "\n")

    def save_aod_check(self, wakefulness):
        """Append what is on screen and which AOD processes run to aod_cek.txt."""
        processes = [line for line in self.adb_text(["shell", "ps", "-A"]).splitlines()
                     if re.search("aod|pearl|doze", line, re.IGNORECASE)]
        parts = (("window windows", self.adb_text(["shell", "dumpsys", "window", "windows"])),
                 ("SurfaceFlinger --list", self.adb_text(["shell", "dumpsys", "SurfaceFlinger", "--list"])),
                 ("proses aod|pearl|doze", "\n".join(processes) or "(tidak ada)"))
        with open(os.path.join(self.run_directory, "aod_cek.txt"), "a", encoding="utf-8") as f:
            f.write(f"===== {datetime.now():%m-%d %H:%M:%S} {wakefulness}\n")
            for title, text in parts:
                f.write(f"--- {title}\n{text.rstrip()}\n")

    def poll_wakefulness(self):
        """Record mWakefulness every 2 seconds until stopped."""
        path = os.path.join(self.run_directory, "wakefulness.txt")
        last_value, last_check = None, 0.0
        with open(path, "w", encoding="utf-8") as f:
            while True:
                out = self.adb_text(["shell", "dumpsys", "power"])
                found = [line.strip() for line in out.splitlines() if "mWakefulness=" in line]
                value = " ".join(found) or out.strip()[:200]
                f.write(f"{datetime.now():%m-%d %H:%M:%S} {value}\n")
                f.flush()
                # Snapshot on every change, and every 10 s while the screen is not Awake
                if value != last_value or ("Awake" not in value and time.monotonic() - last_check >= 10):
                    self.save_aod_check(value)
                    last_value, last_check = value, time.monotonic()
                if self.diag_stop.wait(2):
                    break

    def capture_output(self, cmd, filename, proc_attr):
        """Write a command's raw output straight into a file until terminated."""
        with open(filename, "wb") as f:
            p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            setattr(self, proc_attr, p)
            if self.stop_requested:
                p.terminate()
            p.wait()

    def run_adb_command(self, command):
        """Run a single adb command without showing a console window."""
        try:
            p = subprocess.run([ADB] + command.split(), capture_output=True,
                               text=True, errors="replace", timeout=30,
                               stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return 1, "", "adb command timed out"
        return p.returncode, p.stdout, p.stderr

    def update_status(self, msg):
        """Update the status label text."""
        self.status_label.config(text=f"Status: {msg}")
        self.master.update_idletasks()

def main():
    global ADB
    ADB = setup_adb()
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    ADBLogCaptureApp(root)
    root.minsize(round(520 * root.winfo_fpixels("1i") / 96), 0)
    root.mainloop()


if __name__ == "__main__":
    main()
