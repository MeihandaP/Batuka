"""
viewer3d.py -- tampilan 3D hasil .vtu (von Mises stress) untuk Batuka.

Memakai PyVista dengan render off-screen. Setiap perubahan sudut pandang
diikuti render ulang agar screenshot yang diambil sudah ter-update.
Garis elemen (mesh) pada permukaan bisa ditampilkan atau disembunyikan.
"""

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

SCALAR_NAME = "von Mises Stress"
MESH_EDGE_COLOR = "#2B3A4F"


def _overlay_font():
    for name in ("tahoma.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, 12)
        except OSError:
            continue
    return ImageFont.load_default(size=12)


class MeshViewer:
    def __init__(self, width=560, height=480):
        self.plotter = pv.Plotter(off_screen=True, window_size=[width, height])
        self.plotter.set_background("#F5F7FA")
        self._loaded = False
        self._surface = None
        self._units = "MPa"
        self.show_mesh = False

    def set_size(self, width, height):
        self.plotter.window_size = [max(200, int(width)), max(200, int(height))]

    def _draw(self, keep_camera):
        saved = self.plotter.camera_position if keep_camera else None
        self.plotter.clear()
        self.plotter.add_mesh(
            self._surface,
            scalars=SCALAR_NAME,
            cmap="jet",
            show_edges=self.show_mesh,
            edge_color=MESH_EDGE_COLOR,
            line_width=0.6,
            scalar_bar_args={
                "title": f"von Mises Stress ({self._units})",
                "vertical": True,
                "fmt": "%.2e",
                "title_font_size": 14,
                "label_font_size": 12,
            },
        )
        self.plotter.add_axes()
        if keep_camera and saved is not None:
            self.plotter.camera_position = saved
        else:
            self.plotter.camera_position = "iso"
            self.plotter.reset_camera()
        self.plotter.render()

    def load(self, path, units="MPa"):
        """Baca file .vtu dan tampilkan permukaannya dengan kontur stress dan legend."""
        grid = pv.read(path)
        self._surface = grid.extract_surface()
        self._units = units
        self._draw(keep_camera=False)
        self._loaded = True

    def set_mesh(self, on):
        """Tampilkan atau sembunyikan garis elemen pada permukaan, tanpa mengubah sudut pandang."""
        self.show_mesh = bool(on)
        if self._loaded:
            self._draw(keep_camera=True)

    def rotate(self, d_azimuth, d_elevation):
        if not self._loaded:
            return
        cam = self.plotter.renderer.camera  # kamera VTK: punya Azimuth/Elevation/Zoom
        cam.Azimuth(d_azimuth)
        cam.Elevation(d_elevation)
        cam.OrthogonalizeViewUp()
        self.plotter.render()

    def zoom(self, factor):
        if not self._loaded:
            return
        self.plotter.renderer.camera.Zoom(factor)
        self.plotter.render()

    def reset(self):
        if not self._loaded:
            return
        self.plotter.camera_position = "iso"
        self.plotter.reset_camera()
        self.plotter.render()

    def render_photo(self, overlay_lines=None):
        """Kembalikan gambar PIL dari tampilan saat ini.

        overlay_lines: daftar teks yang digambar langsung di atas geometri
        (tanpa kotak atau latar), sehingga geometri tetap terlihat saat zoom.
        """
        img = self.plotter.screenshot(return_img=True)
        pil = Image.fromarray(np.asarray(img, dtype=np.uint8))
        if overlay_lines:
            d = ImageDraw.Draw(pil)
            font = _overlay_font()
            y = 4
            for line in overlay_lines:
                d.text((4, y), line, font=font, fill=(0, 0, 0))
                y += 17
        return pil
