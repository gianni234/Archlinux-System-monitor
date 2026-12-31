#!/usr/bin/env python3
"""
ArchMonitor - Minimalist System Monitor for Arch Linux
Similar to btop but with a clean, modern dark GUI interface.
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import psutil
import threading
import time
import socket
import subprocess
import shutil
import json
from datetime import datetime


class ArchMonitor:
    def __init__(self, root):
        self.root = root
        self.root.title("ArchMonitor - System Overview")
        self.root.geometry("1280x860")
        self.root.minsize(980, 680)

        # ---- Tema Dark -------------------------------------
        self.colors = {
            "bg":        "#12121c",   # window background
            "panel":     "#1a1a2e",   # card / section background
            "panel_alt": "#20233a",   # slightly lighter card (headers, rows)
            "fg":        "#e8e8f0",   # primary text
            "fg_dim":    "#8b8fa3",   # secondary / muted text
            "accent":    "#4ecca3",   # primary accent (green)
            "accent2":   "#7c9dfa",   # secondary accent (blue)
            "danger":    "#ff6b6b",   # warnings / kill / TX
            "border":    "#2a2d47",
            "select":    "#2f3350",
        }

        # Data storage
        self.cpu_history = []
        self.ram_history = []
        self.gpu_history = []
        self.gpu_widgets = []  # one entry per GPU rilevata: {name, usage, temp, mem, bar}

        # Aggiornamento in millisecondi (adjustable from the UI)
        self.update_interval = 1000
        self.min_interval = 250
        self.max_interval = 5000
        self.interval_step = 250

        # Track processes so we can map a Treeview row back to a PID
        self.process_rows = {}  # iid -> pid

        self.show_cpu_graph = True
        self.show_ram_graph = True
        self.active_graph = "cpu"

        # Ijnizializza Componenti
        self.apply_styles()
        self.create_menu()
        self.create_widgets()
        self.start_monitoring()

    # ------------------------------------------------------------------
    # Stile Tema
    # ------------------------------------------------------------------
    def apply_styles(self):
        """Configure ttk + Tk-wide styling for a cohesive modern dark theme."""
        c = self.colors
        self.root.configure(bg=c["bg"])

        style = ttk.Style()
        style.theme_use("clam")

        style.configure("TFrame", background=c["bg"])
        style.configure("Panel.TFrame", background=c["panel"])

        style.configure("TLabelframe", background=c["panel"], bordercolor=c["border"],
                         relief="flat", borderwidth=1)
        style.configure("TLabelframe.Label", background=c["panel"], foreground=c["accent"],
                         font=("Segoe UI", 10, "bold"))

        style.configure("TLabel", background=c["bg"], foreground=c["fg"])
        style.configure("Panel.TLabel", background=c["panel"], foreground=c["fg"])
        style.configure("Dim.TLabel", background=c["panel"], foreground=c["fg_dim"], font=("Segoe UI", 9))
        style.configure("Accent.TLabel", background=c["panel"], foreground=c["accent"],
                         font=("Segoe UI", 12, "bold"))

        style.configure("TButton", background=c["panel_alt"], foreground=c["fg"],
                         bordercolor=c["border"], focusthickness=0, padding=6,
                         font=("Segoe UI", 9))
        style.map("TButton",
                  background=[("active", c["select"]), ("pressed", c["border"])],
                  foreground=[("disabled", c["fg_dim"])])

        style.configure("Danger.TButton", background="#3a1f24", foreground=c["danger"],
                         bordercolor=c["danger"], padding=6, font=("Segoe UI", 9, "bold"))
        style.map("Danger.TButton",
                  background=[("active", c["danger"]), ("pressed", "#8f2e2e")],
                  foreground=[("active", "#1a1a2e")])

        style.configure("Small.TButton", padding=(6, 2), font=("Segoe UI", 9, "bold"))

        style.configure("Accent.Horizontal.TProgressbar",
                         troughcolor=c["panel_alt"], background=c["accent"],
                         bordercolor=c["panel_alt"], lightcolor=c["accent"], darkcolor=c["accent"])
        style.configure("Danger.Horizontal.TProgressbar",
                         troughcolor=c["panel_alt"], background=c["danger"],
                         bordercolor=c["panel_alt"], lightcolor=c["danger"], darkcolor=c["danger"])

        # Treeview (process list)
        style.configure("Treeview",
                         background=c["panel"], fieldbackground=c["panel"],
                         foreground=c["fg"], rowheight=26, borderwidth=0,
                         font=("Segoe UI", 9))
        style.configure("Treeview.Heading",
                         background=c["panel_alt"], foreground=c["accent"],
                         font=("Segoe UI", 9, "bold"), relief="flat")
        style.map("Treeview",
                  background=[("selected", c["select"])],
                  foreground=[("selected", c["accent"])])
        style.map("Treeview.Heading", background=[("active", c["border"])])

        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        # Tk-wide defaults for plain tk widgets (Canvas, Menu, ScrolledText...)
        self.root.option_add("*Background", c["bg"])
        self.root.option_add("*Foreground", c["fg"])
        self.root.option_add("*Font", "{Segoe UI} 9")

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------
    def create_menu(self):
        """Create application menu"""
        c = self.colors
        menu_kwargs = dict(
            bg=c["panel_alt"], fg=c["fg"],
            activebackground=c["select"], activeforeground=c["accent"],
            bd=0,
        )

        menubar = tk.Menu(self.root, **menu_kwargs)

        file_menu = tk.Menu(menubar, tearoff=0, **menu_kwargs)
        file_menu.add_command(label="Refresh All", command=self.refresh_all)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", command=self.root.quit)

        view_menu = tk.Menu(menubar, tearoff=0, **menu_kwargs)
        view_menu.add_command(label="Toggle CPU Graph", command=self.toggle_cpu_graph)
        view_menu.add_command(label="Toggle RAM Graph", command=self.toggle_ram_graph)

        proc_menu = tk.Menu(menubar, tearoff=0, **menu_kwargs)
        proc_menu.add_command(label="Kill Selected Process", command=self.kill_selected_process)

        help_menu = tk.Menu(menubar, tearoff=0, **menu_kwargs)
        help_menu.add_command(label="About", command=self.show_about)

        menubar.add_cascade(label="File", menu=file_menu)
        menubar.add_cascade(label="View", menu=view_menu)
        menubar.add_cascade(label="Processes", menu=proc_menu)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menubar)

    # ------------------------------------------------------------------
    # Widgets
    # ------------------------------------------------------------------
    def create_widgets(self):
        """Create all GUI widgets"""
        c = self.colors
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        self.build_header(main_frame)

        body = ttk.Frame(main_frame)
        body.pack(fill=tk.BOTH, expand=True, pady=(12, 0))
        body.columnconfigure(0, weight=45, uniform="panels")
        body.columnconfigure(1, weight=55, uniform="panels")
        body.rowconfigure(0, weight=1)

        left_col = ttk.Frame(body)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        right_col = ttk.Frame(body)
        right_col.grid(row=0, column=1, sticky="nsew")

        self.build_cpu_section(left_col)
        self.build_gpu_section(left_col)
        self.build_ram_section(left_col)
        self.build_network_section(left_col)
        self.build_process_section(right_col)

        self.build_info_panel(right_col)

    def build_header(self, parent):
        c = self.colors
        header = tk.Frame(parent, bg=c["panel"], highlightbackground=c["border"],
                           highlightthickness=1)
        header.pack(fill=tk.X)

        inner = tk.Frame(header, bg=c["panel"])
        inner.pack(fill=tk.X, padx=16, pady=12)

        self.hostname_label = tk.Label(
            inner, text=f"\u25CF ArchMonitor  \u2014  {socket.gethostname()}",
            font=("Segoe UI", 15, "bold"), fg=c["accent"], bg=c["panel"]
        )
        self.hostname_label.pack(side=tk.LEFT)

        # Controlli: intervallo di aggiornamento + aggiornamento + timestamp
        controls = tk.Frame(inner, bg=c["panel"])
        controls.pack(side=tk.RIGHT)

        self.timestamp_label = tk.Label(
            controls, text=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            font=("Segoe UI", 9), fg=c["fg_dim"], bg=c["panel"]
        )
        self.timestamp_label.pack(side=tk.RIGHT, padx=(14, 0))

        ttk.Button(controls, text="\u21BB Refresh", style="Small.TButton",
                   command=self.refresh_all).pack(side=tk.RIGHT, padx=(14, 0))

        interval_box = tk.Frame(controls, bg=c["panel_alt"], highlightbackground=c["border"],
                                 highlightthickness=1)
        interval_box.pack(side=tk.RIGHT)

        tk.Label(interval_box, text="Update:", font=("Segoe UI", 9), fg=c["fg_dim"],
                 bg=c["panel_alt"]).pack(side=tk.LEFT, padx=(8, 4))

        ttk.Button(interval_box, text="\u2212", style="Small.TButton", width=2,
                   command=self.decrease_interval).pack(side=tk.LEFT, padx=2, pady=3)

        self.interval_label = tk.Label(
            interval_box, text=self.format_interval(), font=("Segoe UI", 9, "bold"),
            fg=c["accent"], bg=c["panel_alt"], width=6, anchor="center"
        )
        self.interval_label.pack(side=tk.LEFT, padx=2)

        ttk.Button(interval_box, text="+", style="Small.TButton", width=2,
                   command=self.increase_interval).pack(side=tk.LEFT, padx=(2, 8), pady=3)

    def make_section(self, parent, title):
        """Create a card-style labeled section and return its content frame."""
        c = self.colors
        outer = tk.Frame(parent, bg=c["panel"], highlightbackground=c["border"],
                          highlightthickness=1)
        outer.pack(fill=tk.X, pady=(0, 7))

        title_bar = tk.Frame(outer, bg=c["panel_alt"])
        title_bar.pack(fill=tk.X)
        tk.Label(title_bar, text=title, font=("Segoe UI", 10, "bold"),
                 fg=c["accent"], bg=c["panel_alt"]).pack(anchor="w", padx=12, pady=6)

        content = tk.Frame(outer, bg=c["panel"])
        content.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)
        return outer, content

    def build_cpu_section(self, parent):
        c = self.colors
        outer, content = self.make_section(parent, "CPU Usage")

        top_row = tk.Frame(content, bg=c["panel"])
        top_row.pack(fill=tk.X)

        self.cpu_overall_label = tk.Label(
            top_row, text="CPU: 0.0%", font=("Segoe UI", 18, "bold"),
            fg=c["accent"], bg=c["panel"]
        )
        self.cpu_overall_label.pack(side=tk.LEFT)

        self.cpu_temp_label = tk.Label(
            top_row, text="\U0001F321 N/D", font=("Segoe UI", 12, "bold"),
            fg=c["accent2"], bg=c["panel"]
        )
        self.cpu_temp_label.pack(side=tk.LEFT, padx=(16, 0))

        cores_frame = tk.Frame(content, bg=c["panel"])
        cores_frame.pack(fill=tk.X, pady=(10, 0))

        self.core_labels = []
        self.core_bars = []

        for i in range(psutil.cpu_count(logical=False) or 1):
            bar_frame = tk.Frame(cores_frame, bg=c["panel"])
            bar_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

            progress = ttk.Progressbar(bar_frame, length=16, maximum=100,
                                        style="Accent.Horizontal.TProgressbar")
            progress.pack(fill=tk.X, pady=(0, 4))

            label = tk.Label(bar_frame, text=f"C{i}", font=("Segoe UI", 8),
                              fg=c["fg_dim"], bg=c["panel"])
            label.pack()

            self.core_bars.append(progress)
            self.core_labels.append(label)

        # Grafico
        graph_header = tk.Frame(content, bg=c["panel"])
        graph_header.pack(fill=tk.X, pady=(12, 4))
        tk.Label(graph_header, text="History", font=("Segoe UI", 8, "bold"),
                 fg=c["fg_dim"], bg=c["panel"]).pack(side=tk.LEFT)

        self.cpu_canvas = tk.Canvas(content, height=64, bg=c["bg"], highlightthickness=0)
        self.cpu_canvas.pack(fill=tk.X)

    def build_gpu_section(self, parent):
        """Crea la sezione GPU. I widget per ogni GPU rilevata vengono creati
        dinamicamente al primo aggiornamento, dato che il numero di GPU
        (e se sono disponibili) non è noto finché non si interroga nvidia-smi/rocm-smi."""
        c = self.colors
        outer, content = self.make_section(parent, "GPU Usage")
        self.gpu_section = outer

        self.gpu_rows_frame = tk.Frame(content, bg=c["panel"])
        self.gpu_rows_frame.pack(fill=tk.X)

        self.gpu_placeholder_label = tk.Label(
            content, text="Rilevamento GPU in corso...", font=("Segoe UI", 9),
            fg=c["fg_dim"], bg=c["panel"]
        )
        self.gpu_placeholder_label.pack(anchor="w")

    def build_ram_section(self, parent):
        c = self.colors
        outer, content = self.make_section(parent, "Memory Usage")
        self.ram_section = outer

        row = tk.Frame(content, bg=c["panel"])
        row.pack(fill=tk.X)

        self.ram_used_label = tk.Label(row, text="RAM: 0 GB / 0 GB (0%)",
                                        font=("Segoe UI", 13, "bold"),
                                        fg=c["accent"], bg=c["panel"])
        self.ram_used_label.pack(side=tk.LEFT)

        self.ram_progress = ttk.Progressbar(row, length=260, maximum=100,
                                             style="Accent.Horizontal.TProgressbar")
        self.ram_progress.pack(side=tk.RIGHT)

        self.ram_mb_label = tk.Label(
            content, text="Used: 0 MB   Available: 0 MB   Total: 0 MB",
            font=("Segoe UI", 9), fg=c["fg_dim"], bg=c["panel"]
        )
        self.ram_mb_label.pack(anchor="w", pady=(8, 0))

        self.swap_label = tk.Label(content, text="Swap: 0 GB / 0 GB (0%)  \u2014  0 MB / 0 MB",
                                    font=("Segoe UI", 9), fg=c["fg_dim"], bg=c["panel"])
        self.swap_label.pack(anchor="w", pady=(4, 0))

    def build_network_section(self, parent):
        c = self.colors
        outer, content = self.make_section(parent, "Network Activity")

        row = tk.Frame(content, bg=c["panel"])
        row.pack(fill=tk.X)

        self.net_rx_label = tk.Label(row, text="\u2193 RX: 0 MB", font=("Segoe UI", 12, "bold"),
                                      fg=c["accent"], bg=c["panel"])
        self.net_rx_label.pack(side=tk.LEFT, padx=(0, 24))

        self.net_tx_label = tk.Label(row, text="\u2191 TX: 0 MB", font=("Segoe UI", 12, "bold"),
                                      fg=c["danger"], bg=c["panel"])
        self.net_tx_label.pack(side=tk.LEFT)

    def build_process_section(self, parent):
        c = self.colors
        outer, content = self.make_section(parent, "Processes")
        content.pack_configure(fill=tk.BOTH, expand=True)
        outer.pack_configure(fill=tk.BOTH, expand=True)

        toolbar = tk.Frame(content, bg=c["panel"])
        toolbar.pack(fill=tk.X, pady=(0, 8))

        tk.Label(toolbar, text="Top 40 by CPU usage",
                 font=("Segoe UI", 8), fg=c["fg_dim"], bg=c["panel"]).pack(side=tk.LEFT)

        self.kill_button = ttk.Button(toolbar, text="\u2715 Kill Selected Process",
                                       style="Danger.TButton", command=self.kill_selected_process,
                                       state="disabled")
        self.kill_button.pack(side=tk.RIGHT)

        table_frame = tk.Frame(content, bg=c["panel"])
        table_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("pid", "name", "cpu", "mem", "mem_mb", "status")
        self.process_tree = ttk.Treeview(
            table_frame, columns=columns, show="headings", selectmode="browse", height=8
        )
        headings = {"pid": "PID", "name": "Process Name", "cpu": "CPU %",
                    "mem": "RAM %", "mem_mb": "MB", "status": "Status"}
        widths = {"pid": 65, "name": 115, "cpu": 64, "mem": 65, "mem_mb": 80, "status": 85}
        for col in columns:
            anchor = "w" if col == "name" else "center"
            self.process_tree.heading(col, text=headings[col], anchor=anchor)
            self.process_tree.column(col, width=widths[col], minwidth=widths[col],
                                     stretch=col == "name", anchor=anchor)

        tree = self.process_tree
        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(table_frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        self.process_tree.tag_configure("odd", background=c["panel"])
        self.process_tree.tag_configure("even", background=c["panel_alt"])

        self.process_tree.bind("<<TreeviewSelect>>", self.on_process_select)
        self.process_tree.bind("<Delete>", lambda e: self.kill_selected_process())
        self.process_tree.bind("<Double-1>", lambda e: self.kill_selected_process())

    def build_info_panel(self, parent):
        c = self.colors
        outer, content = self.make_section(parent, "System Info")
        outer.pack_configure(fill=tk.BOTH, expand=True)
        content.pack_configure(fill=tk.BOTH, expand=True)

        self.info_text = scrolledtext.ScrolledText(
            content, height=7, width=35, bg=c["bg"], fg=c["fg_dim"],
            insertbackground=c["fg"], font=("Consolas", 9), relief="flat",
            borderwidth=0
        )
        self.info_text.pack(fill=tk.BOTH, expand=True)

        graph_buttons = tk.Frame(parent, bg=c["bg"])
        graph_buttons.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(graph_buttons, text="Toggle CPU Graph",
                   command=self.toggle_cpu_graph).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(graph_buttons, text="Toggle RAM Graph",
                   command=self.toggle_ram_graph).pack(side=tk.LEFT)

    # ------------------------------------------------------------------
    # Intervalli di aggiornamento
    # ------------------------------------------------------------------
    def format_interval(self):
        return f"{self.update_interval / 1000:.2f}s".rstrip("0").rstrip(".") + "s" \
            if self.update_interval % 1000 else f"{self.update_interval // 1000}s"

    def increase_interval(self):
        self.update_interval = min(self.max_interval, self.update_interval + self.interval_step)
        self.interval_label.config(text=self.format_interval())

    def decrease_interval(self):
        self.update_interval = max(self.min_interval, self.update_interval - self.interval_step)
        self.interval_label.config(text=self.format_interval())

    # ------------------------------------------------------------------
    # Pannello informazioni del sistema
    # ------------------------------------------------------------------
    def update_system_info(self):
        """Update system information in the info panel"""
        cpu_count_logical = psutil.cpu_count(logical=True) or 1
        cpu_count_physical = psutil.cpu_count(logical=False) or 1

        mem_info = psutil.virtual_memory()
        swap_info = psutil.swap_memory()
        disk_usage = psutil.disk_usage('/')

        info = f"""System Information
-------------------
Host: {socket.gethostname()}
Uptime: {self.get_uptime()}

CPU
  Logical cores:  {cpu_count_logical}
  Physical cores: {cpu_count_physical}
  User time:      {psutil.cpu_times().user:.0f} s
  System time:    {psutil.cpu_times().system:.0f} s

Memory
  Total:     {mem_info.total / (1024**3):.1f} GB
  Used:      {mem_info.used / (1024**3):.1f} GB ({mem_info.percent}%)
  Available: {mem_info.available / (1024**3):.1f} GB

Swap
  Total: {swap_info.total / (1024**3):.1f} GB
  Used:  {swap_info.used / (1024**3):.1f} GB ({swap_info.percent}%)
  Free:  {swap_info.free / (1024**3):.1f} GB

Disk (/)
  Total: {disk_usage.total / (1024**3):.1f} GB
  Used:  {disk_usage.used / (1024**3):.1f} GB ({disk_usage.percent}%)
  Free:  {disk_usage.free / (1024**3):.1f} GB

psutil version: {psutil.__version__ if hasattr(psutil, '__version__') else 'N/A'}
"""
        self.info_text.delete(1.0, tk.END)
        self.info_text.insert(tk.END, info)

    def get_cpu_temperature(self):
        """Restituisce la temperatura CPU (package/media) in Celsius, o None se non disponibile."""
        try:
            temps = psutil.sensors_temperatures()
        except Exception:
            return None
        if not temps:
            return None

        # Chiavi comuni su Arch: k10temp/zenpower (AMD), coretemp (Intel), cpu_thermal (ARM/SBC)
        for key in ("k10temp", "coretemp", "zenpower", "cpu_thermal"):
            entries = temps.get(key)
            if entries:
                for entry in entries:
                    if entry.label in ("Tctl", "Tdie", "Package id 0") or not entry.label:
                        return entry.current
                return entries[0].current

        # Fallback: prima sonda disponibile
        for entries in temps.values():
            if entries:
                return entries[0].current
        return None

    def get_gpu_info(self):
        """Rileva le GPU disponibili (NVIDIA via nvidia-smi, AMD via rocm-smi) e
        restituisce una lista di dict con nome, utilizzo %, VRAM usata/totale (MB) e temperatura."""
        gpus = []

        # --- NVIDIA ---
        if shutil.which("nvidia-smi"):
            try:
                result = subprocess.run(
                    ["nvidia-smi",
                     "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=2
                )
                if result.returncode == 0:
                    for line in result.stdout.strip().splitlines():
                        parts = [p.strip() for p in line.split(",")]
                        if len(parts) == 5:
                            name, util, mem_used, mem_total, temp = parts
                            gpus.append({
                                "vendor": "NVIDIA",
                                "name": name,
                                "usage": float(util),
                                "mem_used_mb": float(mem_used),
                                "mem_total_mb": float(mem_total),
                                "temp": float(temp),
                            })
            except Exception:
                pass

        # --- AMD (rocm-smi) ---
        if not gpus and shutil.which("rocm-smi"):
            try:
                result = subprocess.run(
                    ["rocm-smi", "--showuse", "--showtemp", "--showmeminfo", "vram", "--json"],
                    capture_output=True, text=True, timeout=2
                )
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    for key, val in data.items():
                        if not str(key).lower().startswith("card"):
                            continue
                        usage = float(val.get("GPU use (%)", 0) or 0)
                        temp = float(val.get("Temperature (Sensor edge) (C)", 0) or 0)
                        mem_used_b = float(val.get("VRAM Total Used Memory (B)", 0) or 0)
                        mem_total_b = float(val.get("VRAM Total Memory (B)", 0) or 0)
                        gpus.append({
                            "vendor": "AMD",
                            "name": key,
                            "usage": usage,
                            "mem_used_mb": mem_used_b / (1024 ** 2),
                            "mem_total_mb": mem_total_b / (1024 ** 2),
                            "temp": temp,
                        })
            except Exception:
                pass

        return gpus

    def get_uptime(self):
        """Get system uptime in human readable format"""
        try:
            boot_time = psutil.boot_time()
            uptime_seconds = int(time.time() - boot_time)

            days = uptime_seconds // 86400
            hours = (uptime_seconds % 86400) // 3600
            minutes = (uptime_seconds % 3600) // 60

            if days > 0:
                return f"{days}d {hours}h {minutes}m"
            elif hours > 0:
                return f"{hours}h {minutes}m"
            else:
                return f"{minutes}m"
        except Exception:
            return "Unknown"

    # ------------------------------------------------------------------
    # Aggiornamenti metriche
    # ------------------------------------------------------------------
    def update_cpu(self):
        """Update CPU usage metrics"""
        cpu_percent = psutil.cpu_percent(interval=0.1)
        per_core = psutil.cpu_percent(interval=0.0, percpu=True)
        cpu_temp = self.get_cpu_temperature()

        self.root.after(0, lambda: self.cpu_overall_label.config(text=f"CPU: {cpu_percent:.1f}%"))
        self.root.after(0, lambda: self._set_cpu_temp_label(cpu_temp))

        for i in range(min(len(self.core_bars), len(per_core))):
            usage = per_core[i]
            self.root.after(0, lambda i=i, usage=usage: self._set_core_bar(i, usage))

        if self.show_cpu_graph and self.active_graph == "cpu":
            self.root.after(0, lambda: self.draw_cpu_graph(cpu_percent))

        self.cpu_history.append(cpu_percent)
        if len(self.cpu_history) > 50:
            self.cpu_history.pop(0)

    def _set_core_bar(self, i, usage):
        self.core_labels[i].config(text=f"C{i} {usage:.0f}%")
        self.core_bars[i]['value'] = usage

    def _set_cpu_temp_label(self, cpu_temp):
        c = self.colors
        if cpu_temp is None:
            self.cpu_temp_label.config(text="\U0001F321 N/D", fg=c["fg_dim"])
        else:
            color = c["danger"] if cpu_temp >= 80 else c["accent2"]
            self.cpu_temp_label.config(text=f"\U0001F321 {cpu_temp:.0f}\u00b0C", fg=color)

    # ------------------------------------------------------------------
    # Aggiornamento GPU
    # ------------------------------------------------------------------
    def update_gpu(self):
        """Aggiorna le metriche GPU (utilizzo, temperatura, VRAM)."""
        gpus = self.get_gpu_info()
        self.root.after(0, lambda: self._apply_gpu_info(gpus))

        if gpus:
            avg_usage = sum(g["usage"] for g in gpus) / len(gpus)
            self.gpu_history.append(avg_usage)
            if len(self.gpu_history) > 50:
                self.gpu_history.pop(0)

    def _apply_gpu_info(self, gpus):
        c = self.colors

        if not gpus:
            if not self.gpu_widgets:
                self.gpu_placeholder_label.config(
                    text="Nessuna GPU rilevata (nvidia-smi / rocm-smi non trovati)"
                )
            return

        if self.gpu_placeholder_label.winfo_ismapped():
            self.gpu_placeholder_label.pack_forget()

        # Crea i widget mancanti (una riga per ogni GPU rilevata)
        while len(self.gpu_widgets) < len(gpus):
            idx = len(self.gpu_widgets)
            row = tk.Frame(self.gpu_rows_frame, bg=c["panel"])
            row.pack(fill=tk.X, pady=(0 if idx == 0 else 10, 0))

            name_label = tk.Label(row, text="", font=("Segoe UI", 11, "bold"),
                                   fg=c["accent"], bg=c["panel"], anchor="w")
            name_label.pack(fill=tk.X)

            stats_row = tk.Frame(row, bg=c["panel"])
            stats_row.pack(fill=tk.X, pady=(4, 4))

            usage_label = tk.Label(stats_row, text="", font=("Segoe UI", 9),
                                    fg=c["fg"], bg=c["panel"])
            usage_label.pack(side=tk.LEFT)

            temp_label = tk.Label(stats_row, text="", font=("Segoe UI", 9, "bold"),
                                   fg=c["accent2"], bg=c["panel"])
            temp_label.pack(side=tk.LEFT, padx=(14, 0))

            mem_label = tk.Label(stats_row, text="", font=("Segoe UI", 9),
                                  fg=c["fg_dim"], bg=c["panel"])
            mem_label.pack(side=tk.LEFT, padx=(14, 0))

            usage_bar = ttk.Progressbar(row, length=260, maximum=100,
                                         style="Accent.Horizontal.TProgressbar")
            usage_bar.pack(fill=tk.X)

            self.gpu_widgets.append({
                "name": name_label, "usage": usage_label,
                "temp": temp_label, "mem": mem_label, "bar": usage_bar,
            })

        for widget_set, gpu in zip(self.gpu_widgets, gpus):
            widget_set["name"].config(text=f"{gpu['vendor']} \u2014 {gpu['name']}")
            widget_set["usage"].config(text=f"Utilizzo: {gpu['usage']:.0f}%")
            widget_set["temp"].config(text=f"\U0001F321 {gpu['temp']:.0f}\u00b0C")
            widget_set["mem"].config(
                text=f"VRAM: {gpu['mem_used_mb']:,.0f} MB / {gpu['mem_total_mb']:,.0f} MB"
            )
            widget_set["bar"]["value"] = gpu["usage"]
            style_name = "Danger.Horizontal.TProgressbar" if gpu["temp"] >= 80 else "Accent.Horizontal.TProgressbar"
            widget_set["bar"].configure(style=style_name)

    def update_ram(self):
        """Update memory usage metrics"""
        mem = psutil.virtual_memory()
        total_gb = mem.total / (1024 ** 3)
        used_gb = mem.used / (1024 ** 3)
        total_mb = mem.total / (1024 ** 2)
        used_mb = mem.used / (1024 ** 2)
        avail_mb = mem.available / (1024 ** 2)

        def apply():
            self.ram_used_label.config(
                text=f"RAM: {used_gb:.1f} GB / {total_gb:.1f} GB ({mem.percent}%)"
            )
            self.ram_mb_label.config(
                text=f"Used: {used_mb:,.0f} MB   Available: {avail_mb:,.0f} MB   Total: {total_mb:,.0f} MB"
            )
            self.ram_progress['value'] = mem.percent
            style_name = "Danger.Horizontal.TProgressbar" if mem.percent >= 85 else "Accent.Horizontal.TProgressbar"
            self.ram_progress.configure(style=style_name)

        self.root.after(0, apply)

        self.ram_history.append(mem.percent)
        if len(self.ram_history) > 50:
            self.ram_history.pop(0)

        if self.show_ram_graph and self.active_graph == "ram":
            self.root.after(0, lambda: self.draw_ram_graph(mem.percent))

        try:
            swap = psutil.swap_memory()
            swap_used_mb = swap.used / (1024 ** 2)
            swap_total_mb = swap.total / (1024 ** 2)
            self.root.after(0, lambda: self.swap_label.config(
                text=f"Swap: {swap.used / (1024**3):.1f} GB / {swap.total / (1024**3):.1f} GB "
                     f"({swap.percent}%)  \u2014  {swap_used_mb:,.0f} MB / {swap_total_mb:,.0f} MB"
            ))
        except Exception:
            pass

    def update_network(self):
        """Update network activity metrics"""
        try:
            net_io = psutil.net_io_counters()
            rx_mb = net_io.bytes_recv / (1024 ** 2)
            tx_mb = net_io.bytes_sent / (1024 ** 2)

            self.root.after(0, lambda: self.net_rx_label.config(text=f"\u2193 RX: {rx_mb:.1f} MB"))
            self.root.after(0, lambda: self.net_tx_label.config(text=f"\u2191 TX: {tx_mb:.1f} MB"))
        except Exception:
            pass

    def update_processes(self):
        """Update process list (Treeview), keeping current selection if possible."""
        try:
            proc_list = sorted(
                [p for p in psutil.process_iter(
                    ['pid', 'name', 'cpu_percent', 'memory_percent', 'memory_info', 'status'])],
                key=lambda x: x.info.get('cpu_percent', 0) or 0,
                reverse=True
            )[:40]

            rows = []
            for proc in proc_list:
                info = proc.info
                pid = info.get('pid', '-')
                name = info.get('name', '-') or '-'
                cpu = info.get('cpu_percent', 0) or 0
                mem = info.get('memory_percent', 0) or 0
                mem_info = info.get('memory_info')
                mem_mb = (mem_info.rss / (1024 ** 2)) if mem_info else 0
                status = str(info.get('status', 'N/A'))
                rows.append((pid, name, f"{cpu:.1f}", f"{mem:.1f}", f"{mem_mb:,.1f}", status))

            self.root.after(0, lambda: self._populate_process_tree(rows))
        except Exception:
            pass

    def _populate_process_tree(self, rows):
        tree = self.process_tree
        position = tree.yview()[0]
        current = {str(row[0]): row[0] for row in rows}
        for iid in self.process_rows.keys() - current.keys():
            tree.delete(iid)

        for index, row in enumerate(rows):
            iid = str(row[0])
            tag = "even" if index % 2 == 0 else "odd"
            if tree.exists(iid):
                tree.item(iid, values=row, tags=(tag,))
                tree.move(iid, "", index)
            else:
                tree.insert("", index, iid=iid, values=row, tags=(tag,))

        self.process_rows = current
        tree.yview_moveto(position)
        self.on_process_select()

    def on_process_select(self, event=None):
        has_selection = bool(self.process_tree.selection())
        self.kill_button.config(state="normal" if has_selection else "disabled")

    def kill_selected_process(self):
        """Terminate (and if needed force-kill) the process selected in the Treeview."""
        sel = self.process_tree.selection()
        if not sel:
            return

        iid = sel[0]
        pid = self.process_rows.get(iid)
        values = self.process_tree.item(iid, "values")
        name = values[1] if values else str(pid)

        if pid is None:
            return

        if not messagebox.askyesno(
            "Kill Process",
            f"Terminate process '{name}' (PID {pid})?\nThis action cannot be undone."
        ):
            return

        try:
            proc = psutil.Process(pid)
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except psutil.TimeoutExpired:
                proc.kill()
            self.process_tree.delete(iid)
            self.process_rows.pop(iid, None)
            self.kill_button.config(state="disabled")
        except psutil.NoSuchProcess:
            messagebox.showinfo("Process Ended", f"Process {pid} is no longer running.")
        except psutil.AccessDenied:
            messagebox.showerror("Access Denied",
                                  f"Insufficient permissions to kill PID {pid}.\n"
                                  "Try running ArchMonitor with elevated privileges.")
        except Exception as e:
            messagebox.showerror("Error", f"Could not kill process {pid}:\n{e}")

    # ------------------------------------------------------------------
    # Grafico
    # ------------------------------------------------------------------
    def _draw_history_graph(self, history, current_value, line_color):
        c = self.colors
        canvas = self.cpu_canvas
        try:
            canvas.delete("all")
            w = max(canvas.winfo_width(), 300)
            h = 60

            canvas.create_rectangle(0, 0, w, h, fill=c["bg"], outline="")

            for y in range(0, h + 1, 15):
                canvas.create_line(0, y, w, y, fill=c["border"], width=1)

            if not history:
                return

            bar_width = (w - 4) / len(history)
            for i, value in enumerate(history):
                x = i * bar_width + 2
                y = h - 5 - (value / 100) * (h - 10)
                canvas.create_rectangle(x, y, x + bar_width - 1, h - 5, fill=line_color, outline="")

            current_y = h - 5 - (current_value / 100) * (h - 10)
            canvas.create_line(w - 3, h - 5, w - 3, current_y, fill=c["danger"], width=2)
        except Exception:
            pass

    def draw_cpu_graph(self, current_value):
        self.active_graph = "cpu"
        self._draw_history_graph(self.cpu_history, current_value, self.colors["accent"])

    def draw_ram_graph(self, current_value):
        self.active_graph = "ram"
        self._draw_history_graph(self.ram_history, current_value, self.colors["accent2"])

    def toggle_cpu_graph(self):
        """Toggle CPU graph visibility"""
        self.active_graph = "cpu"
        self.show_cpu_graph = True
        self.show_ram_graph = False
        self.draw_cpu_graph(self.cpu_history[-1] if self.cpu_history else 0)

    def toggle_ram_graph(self):
        """Toggle RAM graph visibility"""
        self.active_graph = "ram"
        self.show_ram_graph = True
        self.show_cpu_graph = False
        self.draw_ram_graph(self.ram_history[-1] if self.ram_history else 0)

    # ------------------------------------------------------------------
    # Altre Opzioni
    # ------------------------------------------------------------------
    def refresh_all(self):
        """Refresh all metrics immediately"""
        self.timestamp_label.config(text=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        threading.Thread(target=self._refresh_worker, daemon=True).start()

    def _refresh_worker(self):
        self.update_cpu()
        self.update_gpu()
        self.update_ram()
        self.update_network()
        self.update_processes()
        self.root.after(0, self.update_system_info)

    def show_about(self):
        """Show about dialog"""
        messagebox.showinfo(
            "About ArchMonitor",
            "ArchMonitor v2.0\n\n"
            "A minimalist system monitor for Arch Linux\n"
            "Written in Python with Tkinter\n\n"
            "Inspired by btop but with a clean, modern design."
        )

    # ------------------------------------------------------------------
    # Ciclo di monitoraggio
    # ------------------------------------------------------------------
    def start_monitoring(self):
        """Start the monitoring loop"""
        self.update_cpu()
        self.update_gpu()
        self.update_ram()
        self.update_network()
        self.update_processes()
        self.update_system_info()

        self.running = True
        self.update_thread = threading.Thread(target=self.monitor_loop, daemon=True)
        self.update_thread.start()

    def monitor_loop(self):
        """Main monitoring loop"""
        while self.running:
            try:
                self.update_cpu()
                self.update_gpu()
                self.update_ram()
                self.update_network()
                self.update_processes()
                self.root.after(0, lambda: self.timestamp_label.config(
                    text=datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            except Exception:
                pass  # Handle errors gracefully

            time.sleep(self.update_interval / 1000)

    def stop(self):
        """Stop monitoring"""
        self.running = False


def main():
    """Main entry point"""
    root = tk.Tk()

    monitor = ArchMonitor(root)

    def on_close():
        monitor.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
