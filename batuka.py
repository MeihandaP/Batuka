"""
batuka.py -- GUI konversi hasil ekspor APDL (.txt) menjadi .vtu.

Membutuhkan: rst_core.py (dari rst_core_v3.py), numpy, meshio, Pillow.

Pembagian warna (60-30-10):
  60% dominan   : putih dan biru sangat muda (latar, kartu)
  30% sekunder  : biru muda dan abu-abu (batas, zona unggah, teks pendukung)
  10% aksen     : biru utama (tombol, logo, status proses)
"""

import ctypes
import datetime
import math
import os
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

from rst_core_dpf import (
    UNIT_TO_MPA,
    SUSPICIOUS_STRESS_MPA,
    ConversionCancelled,
    convert,
)

# ---------- Palet ----------
C_BG_TOP = "#DCEBFB"
C_HEADER = "#FFFFFF"
C_BOX = "#F5F7FA"
C_LEFT = "#EAF0F7"
C_KEY = "#FF00FF"
C_BG_BOT = "#F5F9FE"
C_CARD = "#FFFFFF"
C_BORDER = "#DCEBFB"
C_DASH = "#B8C7DA"
C_ZONE = "#F8FBFF"
C_TEXT = "#1E293B"
C_MUTED = "#64748B"
C_ACCENT = "#2F80ED"
C_ACCENT_HOVER = "#1F6FD6"
C_SECOND = "#E8F1FD"
C_RING = "#D6E4F5"
C_HALO = "#E6F0FC"
C_SHADOW = "#D5E2F2"

ANIM_CYCLE_MS = 1800.0
DOCS_DIR = os.path.join(os.path.expanduser("~"), "Documents")
ERROR_LOG_PATH = os.path.join(DOCS_DIR, "Batuka_error.txt")
DEBUG_LOG_PATH = os.path.join(DOCS_DIR, "Batuka_debug.txt")


# ---------- Utilitas ----------
def resource_path(filename):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


def ease_in_out_cubic(x):
    if x < 0.5:
        return 4.0 * x * x * x
    return 1.0 - math.pow(-2.0 * x + 2.0, 3) / 2.0


def ease_out_cubic(x):
    return 1.0 - math.pow(1.0 - x, 3)


def lerp_hex(a, b, t):
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


def rounded_points(x1, y1, x2, y2, r):
    pts = []
    corners = [
        (x2 - r, y1 + r, -90),   # kanan atas
        (x2 - r, y2 - r, 0),     # kanan bawah
        (x1 + r, y2 - r, 90),    # kiri bawah
        (x1 + r, y1 + r, 180),   # kiri atas
    ]
    for cx, cy, a0 in corners:
        for k in range(0, 91, 15):
            ang = math.radians(a0 + k)
            pts += [cx + r * math.cos(ang), cy + r * math.sin(ang)]
    return pts


def load_font(size):
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def render_badge(angle_deg, px):
    """Logo :V dalam lingkaran putih, diputar sebesar angle_deg (searah jarum jam)."""
    s = px * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = int(s * 0.02)
    d.ellipse([pad, pad, s - pad, s - pad], fill=(255, 255, 255, 255),
              outline=(203, 213, 225, 255), width=max(2, s // 60))
    font = load_font(int(s * 0.36))
    bbox = d.textbbox((0, 0), ":V", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text(((s - tw) / 2 - bbox[0], (s - th) / 2 - bbox[1]), ":V",
           font=font, fill=(30, 41, 59, 255))
    img = img.rotate(-angle_deg, resample=Image.BICUBIC)
    return img.resize((px, px), Image.LANCZOS)


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                ("SourceConstantAlpha", ctypes.c_byte), ("AlphaFormat", ctypes.c_byte)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32)]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 1)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class LayeredSplash:
    """Jendela Windows berlapis dengan alpha per piksel (tepi halus tanpa warna kunci)."""

    def __init__(self, hwnd, x, y, size):
        u32 = ctypes.windll.user32
        g32 = ctypes.windll.gdi32
        vp = ctypes.c_void_p
        u32.GetParent.restype = vp
        u32.GetParent.argtypes = [vp]
        u32.GetDC.restype = vp
        u32.GetDC.argtypes = [vp]
        u32.ReleaseDC.argtypes = [vp, vp]
        u32.GetWindowLongW.restype = ctypes.c_long
        u32.GetWindowLongW.argtypes = [vp, ctypes.c_int]
        u32.SetWindowLongW.argtypes = [vp, ctypes.c_int, ctypes.c_long]
        u32.UpdateLayeredWindow.argtypes = [vp, vp, vp, vp, vp, vp, ctypes.c_uint, vp, ctypes.c_uint]
        g32.CreateCompatibleDC.restype = vp
        g32.CreateCompatibleDC.argtypes = [vp]
        g32.CreateDIBSection.restype = vp
        g32.CreateDIBSection.argtypes = [vp, vp, ctypes.c_uint, vp, vp, ctypes.c_uint]
        g32.SelectObject.restype = vp
        g32.SelectObject.argtypes = [vp, vp]
        g32.DeleteObject.argtypes = [vp]
        g32.DeleteDC.argtypes = [vp]
        self.u32, self.g32 = u32, g32
        self.hwnd = u32.GetParent(hwnd) or hwnd
        self.x, self.y, self.size = int(x), int(y), int(size)
        GWL_EXSTYLE, WS_EX_LAYERED = -20, 0x00080000
        style = u32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        u32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED)

    def update(self, frame):
        arr = np.asarray(frame, dtype=np.uint8)
        a = arr[:, :, 3:4].astype(np.uint16)
        rgb = arr[:, :, :3].astype(np.uint16)
        pre = (rgb * a // 255).astype(np.uint8)
        bgra = np.concatenate([pre[:, :, 2:3], pre[:, :, 1:2], pre[:, :, 0:1],
                               arr[:, :, 3:4]], axis=2).copy()
        h, w = bgra.shape[:2]

        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0

        hdc_screen = self.u32.GetDC(None)
        hdc_mem = self.g32.CreateCompatibleDC(hdc_screen)
        bits = ctypes.c_void_p()
        hbm = self.g32.CreateDIBSection(hdc_screen, ctypes.addressof(bmi), 0,
                                        ctypes.addressof(bits), None, 0)
        ctypes.memmove(bits.value, bgra.ctypes.data, bgra.nbytes)
        old = self.g32.SelectObject(hdc_mem, hbm)

        pt_dst = _POINT(self.x, self.y)
        sz = _SIZE(w, h)
        pt_src = _POINT(0, 0)
        blend = _BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, AC_SRC_ALPHA
        self.u32.UpdateLayeredWindow(self.hwnd, hdc_screen, ctypes.addressof(pt_dst),
                                     ctypes.addressof(sz), hdc_mem, ctypes.addressof(pt_src),
                                     0, ctypes.addressof(blend), 2)  # ULW_ALPHA

        self.g32.SelectObject(hdc_mem, old)
        self.g32.DeleteObject(hbm)
        self.g32.DeleteDC(hdc_mem)
        self.u32.ReleaseDC(None, hdc_screen)


SPLASH_SIZE = 240


def render_splash(p, size=SPLASH_SIZE):
    """Satu frame loading startup: ring netral dan logo :V. Hasil RGBA dengan tepi halus."""
    S = 3
    big = size * S
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = cy = big / 2.0
    R = 62.0 * S * size / 300.0
    B = 36.0 * S * size / 300.0
    rnd = math.pi / 180.0

    if p < 0.2:
        k = ease_in_out_cubic(p / 0.2)
        ang, rad, rot = 180.0, R * k, -90.0 * k
    elif p < 0.8:
        k = ease_in_out_cubic((p - 0.2) / 0.6)
        ang, rad, rot = 180.0 - 180.0 * k, R, -90.0 - 180.0 * k
    else:
        k = ease_out_cubic((p - 0.8) / 0.2)
        ang, rad, rot = 0.0, R * (1.0 - k), -270.0 - 90.0 * k

    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(176, 184, 196, 255), width=2 * S)

    if p >= 0.2:
        n = 240
        rr = 2.0 * S
        for i in range(n + 1):
            a = (180.0 - (180.0 - ang) * i / n) * rnd
            x = cx + R * math.cos(a)
            y = cy - R * math.sin(a)
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(71, 85, 105, 255))

    px = cx + rad * math.cos(ang * rnd)
    py = cy - rad * math.sin(ang * rnd)

    d.ellipse([px - B - 6 * S, py - B - 6 * S, px + B + 6 * S, py + B + 6 * S],
              fill=(226, 232, 240, 255))
    d.ellipse([px - B, py - B, px + B, py + B], fill=(255, 255, 255, 255),
              outline=(203, 213, 225, 255), width=2 * S)

    tsize = int(2 * B)
    tile = Image.new("RGBA", (tsize, tsize), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    font = load_font(int(B * 1.05))
    bbox = td.textbbox((0, 0), ":V", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    td.text(((tsize - tw) / 2 - bbox[0], (tsize - th) / 2 - bbox[1]), ":V",
            font=font, fill=(30, 41, 59, 255))
    tile = tile.rotate(-rot, resample=Image.BICUBIC)
    img.alpha_composite(tile, (int(px - tsize / 2), int(py - tsize / 2)))

    return img.resize((size, size), Image.LANCZOS)


def debug_log(msg):
    try:
        with open(DEBUG_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + msg + "\n")
    except OSError:
        pass


DPF_HINT = ("ANSYS or DPF Server was not found on this computer.\n"
            "Please install ANSYS, then try again.")


def friendly_message(exc):
    """Ubah error teknis terkait DPF/ANSYS menjadi pesan yang mudah dipahami."""
    text = f"{type(exc).__name__}: {exc}".lower()
    keys = ("dpf", "awp_root", "ansys.dpf", "grpc", "connect", "server", "no module named 'ansys")
    if any(k in text for k in keys):
        return DPF_HINT + f"\n\nTechnical detail: {exc}"
    return str(exc)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.withdraw()
        self.title("Batuka")
        self.geometry("980x680")
        self.minsize(860, 600)
        self.configure(bg=C_BG_BOT)

        try:
            self.iconbitmap(resource_path("batuka.ico"))
        except Exception:
            pass

        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.unit_var = tk.StringVar(value="Pa")
        self.step_var = tk.StringVar(value="Last set")
        self.n_sets = 0

        self.status_text = "Preparing..."
        self.anim_t = 0.0
        self._anim_start = time.time()
        self._anim_running = False
        self._cancel_requested = False
        self._badge_photo = None
        self._use_fallback = False
        self._badge_cache = {}

        self._setup_style()
        self._build_background()
        self._build_widgets()
        self._form_widgets = [w for w in self.winfo_children() if w is not self.canvas]
        self._viewer_open = False
        self._view_widgets_built = False
        self.viewer = None
        self._last_output = ""
        self._pend_rot = [0.0, 0.0]
        self._rot_scheduled = False
        self._build_overlay()
        self._ensure_view_widgets()

        self.bind("<Configure>", self._on_resize)
        self._start_preload()

    # ---------- Gaya ----------
    def _setup_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TCombobox", fieldbackground=C_CARD, background=C_CARD,
                        foreground=C_TEXT, arrowcolor=C_ACCENT, bordercolor=C_DASH)

    # ---------- Latar dan kartu ----------
    def _build_background(self):
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, bg=C_BG_BOT)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)

    def _redraw_background(self):
        c = self.canvas
        c.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10:
            return

        hh = int(h * 0.10)
        sx = int(w * 0.355)
        c.create_rectangle(0, 0, w, h, fill=C_CARD, outline=C_CARD)
        c.create_rectangle(0, 0, w, hh, fill=C_HEADER, outline=C_HEADER)
        c.create_rectangle(0, hh, sx, h, fill=C_LEFT, outline=C_LEFT)
        c.create_line(0, hh, w, hh, fill="#CBD5E1", width=1)

        m = 16
        r = 14
        bx1, by1, bx2, by2 = sx + m, hh + m, w - m, h - m
        c.create_polygon(rounded_points(bx1, by1, bx2, by2, r), smooth=True,
                         fill=C_BOX, outline="#E2E8F0", width=1)

        dx1, dy1 = int(w * 0.04), int(h * 0.31)
        dx2, dy2 = int(w * 0.315), int(h * 0.56)
        c.create_rectangle(dx1, dy1, dx2, dy2, fill="#FFFFFF", outline=C_DASH,
                           dash=(6, 4), width=2)

    def _on_resize(self, event):
        if event.widget is self:
            self._redraw_background()

    # ---------- Widget ----------
    def _build_widgets(self):
        L = 0.178  # pusat panel kiri (1/3 lebar)
        try:
            logo = Image.open(resource_path("logo_unp_cae.png")).convert("RGBA")
            lh = 54
            lw = round(logo.width * lh / logo.height)
            logo = logo.resize((lw, lh), Image.LANCZOS)
            self._logo_photo = ImageTk.PhotoImage(logo)
            brand = tk.Label(self, image=self._logo_photo, bg=C_HEADER, bd=0)
        except Exception:
            brand = tk.Label(self, text="Batuka", bg=C_LEFT, fg=C_ACCENT,
                             font=("Tahoma", 12))
        brand.place(relx=0.02, rely=0.05, anchor="w")

        tk.Label(self, text="Result Converter", bg=C_LEFT, fg=C_TEXT,
                 font=("Tahoma", 18, "bold")).place(relx=0.05, rely=0.14, anchor="w")
        tk.Label(self, text="Convert simulation results to .vtu format", bg=C_LEFT,
                 fg=C_MUTED, font=("Tahoma", 9), wraplength=270,
                 justify="left").place(relx=0.05, rely=0.19, anchor="w")

        self.btn_pick = tk.Button(
            self, text="Choose .rst file", command=self._pick_input,
            bg=C_ACCENT, fg="#FFFFFF", activebackground=C_ACCENT_HOVER,
            activeforeground="#FFFFFF", relief="flat", bd=0,
            font=("Tahoma", 10), padx=16, pady=7, cursor="hand2")
        self.btn_pick.place(relx=L, rely=0.38, anchor="center")

        self.lbl_file = tk.Label(self, textvariable=self.input_path, bg="#FFFFFF",
                                 fg=C_MUTED, font=("Tahoma", 9), wraplength=250)
        self.lbl_file.place(relx=L, rely=0.46, anchor="center")

        tk.Label(self, text="Only .rst files from static structural simulations",
                 bg="#FFFFFF", fg=C_MUTED, font=("Tahoma", 8), wraplength=240,
                 justify="center").place(relx=L, rely=0.52, anchor="center")

        row_set = tk.Frame(self, bg=C_LEFT)
        row_set.place(relx=L, rely=0.64, anchor="center")
        tk.Label(row_set, text="Result set:", bg=C_LEFT, fg=C_TEXT,
                 font=("Tahoma", 9), width=10, anchor="w").pack(side="left")
        self.step_combo = ttk.Combobox(row_set, textvariable=self.step_var,
                                       state="readonly", width=14, values=["Last set"])
        self.step_combo.pack(side="left")

        row_units = tk.Frame(self, bg=C_LEFT)
        row_units.place(relx=L, rely=0.70, anchor="center")
        tk.Label(row_units, text="Units:", bg=C_LEFT, fg=C_TEXT,
                 font=("Tahoma", 9), width=10, anchor="w").pack(side="left")
        ttk.Combobox(row_units, textvariable=self.unit_var, state="readonly",
                     values=list(UNIT_TO_MPA.keys()), width=14).pack(side="left")

        row_out = tk.Frame(self, bg=C_LEFT)
        row_out.place(relx=L, rely=0.77, anchor="center")
        tk.Entry(row_out, textvariable=self.output_path, width=20, relief="solid",
                 bd=1, bg="#FFFFFF", fg=C_TEXT, font=("Tahoma", 9)).pack(side="left")
        tk.Button(row_out, text="Save as...", command=self._pick_output,
                  bg=C_SECOND, fg=C_ACCENT, activebackground=C_DASH, relief="flat",
                  bd=0, font=("Tahoma", 9), padx=8, pady=3,
                  cursor="hand2").pack(side="left", padx=(6, 0))

        self.btn_run = tk.Button(
            self, text="Convert", command=self._run,
            bg=C_ACCENT, fg="#FFFFFF", activebackground=C_ACCENT_HOVER,
            activeforeground="#FFFFFF", relief="flat", bd=0,
            font=("Tahoma", 11), padx=30, pady=8, cursor="hand2")
        self.btn_run.place(relx=L, rely=0.88, anchor="center")

    # ---------- Overlay loading (logo :V berputar di ring) ----------
    def _build_overlay(self):
        self.overlay = tk.Canvas(self, bg=C_BOX, highlightthickness=0, bd=0)
        self.btn_cancel = tk.Button(
            self.overlay, text="Cancel", command=self._cancel,
            bg=C_SECOND, fg=C_ACCENT, activebackground=C_DASH, relief="flat",
            bd=0, font=("Tahoma", 9), padx=16, pady=5, cursor="hand2")
        self.btn_cancel.place(relx=0.5, rely=0.84, anchor="center")

    def _draw_overlay(self, ov=None):
        ov = ov or self.overlay
        ov.delete("all")
        w, h = ov.winfo_width(), ov.winfo_height()
        if w < 10 or h < 10:
            return
        size = 320
        cx, cy = w / 2.0, h / 2.0 - 30.0
        frame = render_splash(self.anim_t, size)
        bg_rgb = tuple(int(C_BOX[i:i + 2], 16) for i in (1, 3, 5))
        bg = Image.new("RGB", (size, size), bg_rgb)
        bg.paste(frame, mask=frame.split()[3])
        self._loader_photo = ImageTk.PhotoImage(bg)
        ov.create_image(cx, cy, image=self._loader_photo)
        ov.create_text(cx, cy + 150, text=self.status_text, fill=C_TEXT,
                       font=("Tahoma", 11), width=max(200, int(w) - 40), justify="center")

    def _show_loading(self, text):
        self.status_text = text
        self._anim_start = time.time()
        self.overlay.place(relx=0.371, rely=0.123, relwidth=0.612, relheight=0.853)
        tk.Misc.lift(self.overlay)  # Canvas menimpa lift() dengan tag_raise
        self._anim_running = True
        self._anim_loop()

    def _anim_loop(self):
        if not self._anim_running:
            return
        elapsed = (time.time() - self._anim_start) * 1000.0
        self.anim_t = (elapsed % ANIM_CYCLE_MS) / ANIM_CYCLE_MS
        try:
            if self._use_fallback:
                self._draw_overlay_fallback()
            else:
                self._draw_overlay()
        except Exception:
            self._use_fallback = True
            self._write_error_log("Gambar loading utama gagal, memakai mode sederhana.\n"
                                  + traceback.format_exc())
        self.after(30, self._anim_loop)

    def _get_badge(self, rot, px):
        """Ambil gambar logo yang sudah diputar; dibuat sekali per 3 derajat lalu disimpan."""
        key = int(round(rot / 3.0)) * 3
        if key not in self._badge_cache:
            self._badge_cache[key] = ImageTk.PhotoImage(render_badge(key, px))
        return self._badge_cache[key]

    def _draw_overlay_fallback(self):
        """Versi sederhana tanpa Pillow: ring dan lingkaran dengan tulisan :V."""
        ov = self.overlay
        ov.delete("all")
        w, h = ov.winfo_width(), ov.winfo_height()
        if w < 10 or h < 10:
            return
        p = self.anim_t
        cx, cy = w / 2.0, h / 2.0 - 40.0
        R, B = 62.0, 36.0
        rnd = math.pi / 180.0
        if p < 0.2:
            k = ease_in_out_cubic(p / 0.2)
            ang, rad = 180.0, R * k
        elif p < 0.8:
            k = ease_in_out_cubic((p - 0.2) / 0.6)
            ang, rad = 180.0 - 180.0 * k, R
        else:
            k = ease_out_cubic((p - 0.8) / 0.2)
            ang, rad = 0.0, R * (1.0 - k)
        ov.create_oval(cx - R, cy - R, cx + R, cy + R, outline=C_RING, width=2)
        px = cx + rad * math.cos(ang * rnd)
        py = cy - rad * math.sin(ang * rnd)
        ov.create_oval(px - B, py - B, px + B, py + B, fill="#FFFFFF", outline=C_DASH, width=2)
        ov.create_text(px, py, text=":V", fill=C_TEXT, font=("Tahoma", 20, "bold"))
        ov.create_text(cx, cy + R + 40, text=self.status_text, fill=C_TEXT,
                       font=("Tahoma", 11), width=max(200, int(w) - 40), justify="center")

    def _hide_loading(self):
        self._anim_running = False
        self.overlay.place_forget()

    def _set_status(self, msg):
        self.status_text = msg

    # ---------- Aksi ----------
    def _pick_input(self):
        path = filedialog.askopenfilename(
            title="Choose .rst file",
            filetypes=[("ANSYS Result", "*.rst"), ("All files", "*.*")])
        if not path:
            return
        self.input_path.set(os.path.basename(path))
        self._full_input = path
        self.output_path.set(os.path.splitext(path)[0] + ".vtu")
        self._load_sets(path)

    def _load_sets(self, path):
        def worker():
            try:
                from ansys.dpf import core as dpf
                n = dpf.Model(path).metadata.time_freq_support.n_sets
                values = ["Last set"] + [f"Set {i}" for i in range(1, n + 1)]
                self.after(0, lambda: self._set_steps(values, n))
            except Exception as exc:
                self._write_error_log("Failed to read result sets:\n" + traceback.format_exc())
                msg = friendly_message(exc)
                self.after(0, lambda: self._set_steps(["Last set"], 0))
                self.after(0, lambda: messagebox.showwarning("Batuka", msg))
        threading.Thread(target=worker, daemon=True).start()

    def _set_steps(self, values, n):
        self.n_sets = n
        self.step_combo.configure(values=values)
        self.step_var.set(values[0])

    def _pick_output(self):
        path = filedialog.asksaveasfilename(
            title="Save .vtu file as", defaultextension=".vtu",
            filetypes=[("VTK Unstructured Grid", "*.vtu")])
        if path:
            self.output_path.set(path)

    def _run(self):
        src = getattr(self, "_full_input", "")
        out = self.output_path.get().strip()
        if not src or not os.path.isfile(src):
            messagebox.showwarning("Batuka", "Please choose an .rst file first.")
            return
        if not out:
            messagebox.showwarning("Batuka", "Please specify the output .vtu file.")
            return

        self._cancel_requested = False
        self._last_output = out
        self.btn_run.configure(state="disabled")
        self._show_loading("Preparing...")
        unit = self.unit_var.get()
        step_val = self.step_var.get()
        self._last_settings = (step_val, unit)
        step = None if step_val.startswith("Last set") else int(step_val.replace("Set", "").strip())

        def log_from_thread(msg):
            text = msg.strip()
            if text:
                self.after(0, lambda t=text: self._set_status(t))

        def worker():
            try:
                stats = convert(src, out, step, unit, log=log_from_thread,
                                stop_flag=lambda: self._cancel_requested)
                self.after(0, lambda: self._on_done(stats))
            except ConversionCancelled:
                self.after(0, self._on_cancelled)
            except Exception as exc:
                self._write_error_log(traceback.format_exc())
                msg = friendly_message(exc)
                self.after(0, lambda: self._on_error(msg))

        threading.Thread(target=worker, daemon=True).start()

    def _cancel(self):
        self._cancel_requested = True
        self._set_status("Cancelling...")

    def _finish(self):
        self._hide_loading()
        self.btn_run.configure(state="normal")

    def _on_done(self, stats):
        self._finish()
        self._open_viewer(self._last_output, stats)

    # ---------- Loading saat aplikasi dibuka ----------
    def _start_preload(self):
        debug_log("splash: start")
        sw_, sh_ = SPLASH_SIZE, SPLASH_SIZE
        self.splash = tk.Toplevel(self)
        self.splash.overrideredirect(True)
        x = (self.winfo_screenwidth() - sw_) // 2
        y = (self.winfo_screenheight() - sh_) // 2
        self.splash.geometry(f"{sw_}x{sh_}+{x}+{y}")
        self.splash.configure(bg=C_KEY)
        # sembunyikan dulu agar tidak ada kilasan putih sebelum frame pertama siap
        self.splash.withdraw()
        self.splash.update_idletasks()

        self._layered = None
        try:
            self._layered = LayeredSplash(self.splash.winfo_id(), x, y, SPLASH_SIZE)
            self._layered.update(render_splash(0.0, SPLASH_SIZE))
            debug_log("splash: layered window ready")
        except Exception:
            self._layered = None
            self._write_error_log("Layered splash unavailable, using fallback:\n"
                                  + traceback.format_exc())
            try:
                self.splash.attributes("-transparentcolor", C_KEY)
            except tk.TclError:
                pass
            self.splash_label = tk.Label(self.splash, bg=C_KEY, bd=0)
            self.splash_label.pack(fill="both", expand=True)

        self.splash.deiconify()
        try:
            self.splash.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.splash.lift()

        self._splash_start = time.time()
        self._splash_running = True
        self._splash_tick()

        def preload():
            try:
                import numpy  # noqa: F401
                import meshio  # noqa: F401
                import rst_core_dpf  # noqa: F401
                from ansys.dpf import core  # noqa: F401
            except Exception:
                self._write_error_log("Startup import failed:\n" + traceback.format_exc())
            try:
                import viewer3d  # noqa: F401
            except Exception:
                self._write_error_log("Viewer import failed:\n" + traceback.format_exc())
            self.after(0, self._finish_preload)

        threading.Thread(target=preload, daemon=True).start()

    def _splash_tick(self):
        if not self._splash_running:
            return
        elapsed = (time.time() - self._splash_start) * 1000.0
        p = (elapsed % ANIM_CYCLE_MS) / ANIM_CYCLE_MS
        try:
            frame = render_splash(p, SPLASH_SIZE)
            if self._layered is not None:
                self._layered.update(frame)
            else:
                keyed = Image.new("RGB", frame.size, (255, 0, 255))
                keyed.paste(frame, mask=frame.split()[3])
                self._splash_photo = ImageTk.PhotoImage(keyed)
                self.splash_label.configure(image=self._splash_photo)
            if not getattr(self, "_splash_logged", False):
                self._splash_logged = True
                debug_log("splash: first frame shown")
        except Exception:
            self._write_error_log("Splash draw failed:\n" + traceback.format_exc())
        self.after(33, self._splash_tick)

    def _finish_preload(self):
        debug_log("splash: preload finished")
        self._splash_running = False
        try:
            self.splash.destroy()
        except tk.TclError:
            pass
        self.deiconify()
        self.state("zoomed")
        self.lift()
        self.focus_force()

    # ---------- Tampilan 3D hasil (kiri, dominan) ----------
    def _ensure_view_widgets(self):
        if self._view_widgets_built:
            return
        self.placeholder = tk.Label(self, text="The 3D view will appear here after conversion.",
                                    bg=C_BOX, fg=C_MUTED, font=("Tahoma", 10))
        self.placeholder.place(relx=0.677, rely=0.52, anchor="center")
        self.view_label = tk.Label(self, bg=C_BOX, bd=0)
        self.view_label.bind("<ButtonPress-1>", self._drag_start)
        self.view_label.bind("<B1-Motion>", self._drag_move)
        self.view_info = tk.Label(self, text="", bg=C_BOX, fg=C_TEXT, justify="left",
                                  anchor="w", font=("Tahoma", 9))
        self.btn_reset_view = tk.Button(
            self, text="Reset view", command=self._reset_view,
            bg=C_ACCENT, fg="#FFFFFF", activebackground=C_ACCENT_HOVER,
            activeforeground="#FFFFFF", relief="flat", bd=0,
            font=("Tahoma", 9, "bold"), padx=12, pady=5, width=12, cursor="hand2")
        self.btn_mesh_view = tk.Button(
            self, text="Show mesh", command=self._toggle_mesh,
            bg=C_ACCENT, fg="#FFFFFF", activebackground=C_ACCENT_HOVER,
            activeforeground="#FFFFFF", relief="flat", bd=0,
            font=("Tahoma", 9, "bold"), padx=12, pady=5, width=12, cursor="hand2")
        self.btn_details = tk.Button(
            self, text="Detail information >>", command=self._toggle_details,
            bg=C_BOX, fg=C_ACCENT, activebackground=C_BOX, activeforeground=C_ACCENT_HOVER,
            relief="flat", bd=0, highlightthickness=0, overrelief="flat",
            font=("Tahoma", 9, "bold"), padx=0, pady=0, cursor="hand2")
        self.details_label = tk.Label(
            self, text="", bg=C_BOX, fg=C_TEXT, justify="left", anchor="nw",
            font=("Tahoma", 9), bd=0, relief="flat", padx=0, pady=2)
        self.bind_all("<MouseWheel>", self._on_wheel_all)
        self._view_widgets_built = True

    def _open_viewer(self, path, stats):
        try:
            from viewer3d import MeshViewer
        except Exception:
            self._write_error_log("3D view unavailable:\n" + traceback.format_exc())
            messagebox.showwarning("Batuka", "3D view is not available.\n"
                                   "The .vtu result is still saved.")
            return

        self._ensure_view_widgets()
        self.update_idletasks()
        vw = int(self.winfo_width() * 0.58)
        vh = int(self.winfo_height() * 0.72)
        try:
            if self.viewer is None:
                self.viewer = MeshViewer(vw, vh)
            else:
                self.viewer.set_size(vw, vh)
            self.viewer.load(path)
        except Exception:
            self._write_error_log("Failed to load 3D view:\n" + traceback.format_exc())
            messagebox.showwarning("Batuka", "Failed to load the 3D view.\n"
                                   "The .vtu result is still saved.")
            return

        self._last_stats = stats
        self._last_path = path
        self._last_when = datetime.datetime.now()
        self._details_text = self._build_details()
        self._details_open = False
        self.details_label.place_forget()
        self.btn_details.configure(text="Detail information >>")

        self.placeholder.place_forget()
        self.btn_details.place(relx=0.385, rely=0.135, anchor="nw")
        self.btn_mesh_view.configure(
            text="Hide mesh" if self.viewer.show_mesh else "Show mesh")
        self.btn_mesh_view.place(relx=0.97, rely=0.135, anchor="ne")
        self.btn_reset_view.place(relx=0.97, rely=0.19, anchor="ne")
        self.view_label.place(relx=0.385, rely=0.20, relwidth=0.58, relheight=0.74)
        self._refresh_view()

    def _build_details(self):
        s = self._last_stats
        step, unit = getattr(self, "_last_settings", ("Last set", "Pa"))
        when = self._last_when.strftime("%d-%m-%Y   %H:%M:%S")
        lines = [
            f"Input (.rst):   {os.path.basename(self._full_input)}",
            f"Output (.vtu):   {os.path.basename(self._last_path)}",
            f"Result set:   {step}      Units:   {unit}",
            f"Nodes:   {s['n_nodes']}",
            f"Volume elements:   {s['n_elements']}",
            f"Skipped (non-volume):   {s['n_skipped_2d']}",
            f"Nodes without stress (set to 0):   {s['n_missing_stress']}",
            f"Max stress:   {s['stress_max_mpa']:.2f} MPa",
            f"Converted on:   {when}",
        ]
        if s["stress_max_mpa"] > SUSPICIOUS_STRESS_MPA:
            lines.append("Warning: maximum stress is not physical. Check the units.")
        return "\n".join(lines)

    def _toggle_details(self):
        self._details_open = not getattr(self, "_details_open", False)
        self.btn_details.configure(
            text="Detail information <<" if self._details_open else "Detail information >>")
        self._refresh_view()

    def _refresh_view(self):
        if self.viewer is None:
            return
        lines = self._details_text.splitlines() if getattr(self, "_details_open", False) else None
        self._view_photo = ImageTk.PhotoImage(self.viewer.render_photo(lines))
        self.view_label.configure(image=self._view_photo)

    def _toggle_mesh(self):
        if self.viewer is None:
            return
        self.viewer.set_mesh(not self.viewer.show_mesh)
        self.btn_mesh_view.configure(
            text="Hide mesh" if self.viewer.show_mesh else "Show mesh")
        self._refresh_view()

    def _reset_view(self):
        if self.viewer is not None:
            self.viewer.reset()
            self._refresh_view()

    def _drag_start(self, event):
        self._drag_last = (event.x, event.y)
        if not getattr(self, "_drag_logged", False):
            self._drag_logged = True
            debug_log("viewer: drag start received")

    def _drag_move(self, event):
        lx, ly = getattr(self, "_drag_last", (event.x, event.y))
        self._pend_rot[0] += event.x - lx
        self._pend_rot[1] += event.y - ly
        self._drag_last = (event.x, event.y)
        if not self._rot_scheduled:
            self._rot_scheduled = True
            self.after(30, self._flush_rot)

    def _flush_rot(self):
        dx, dy = self._pend_rot
        self._pend_rot = [0.0, 0.0]
        self._rot_scheduled = False
        if self.viewer is not None and (dx or dy):
            self.viewer.rotate(-dx * 0.4, dy * 0.4)
            self._refresh_view()
            if not getattr(self, "_rot_logged", False):
                self._rot_logged = True
                debug_log("viewer: rotation applied")

    def _on_wheel_all(self, event):
        try:
            under = self.winfo_containing(event.x_root, event.y_root)
        except (tk.TclError, KeyError):
            return
        if under is self.view_label:
            self._wheel(event)

    def _wheel(self, event):
        if self.viewer is not None:
            self.viewer.zoom(1.1 if event.delta > 0 else 0.9)
            self._refresh_view()

    def _on_cancelled(self):
        self._finish()
        messagebox.showinfo("Batuka", "Conversion cancelled.")

    def _on_error(self, msg):
        self._finish()
        messagebox.showerror(
            "Batuka - Failed",
            f"Conversion failed:\n\n{msg}\n\nTechnical details saved to:\n{ERROR_LOG_PATH}")

    @staticmethod
    def _write_error_log(text):
        try:
            with open(ERROR_LOG_PATH, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            pass


if __name__ == "__main__":
    app = App()
    app.mainloop()
