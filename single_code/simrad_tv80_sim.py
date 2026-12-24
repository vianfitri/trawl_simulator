import sys
import math
import random
from datetime import datetime
import numpy as np

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QLinearGradient,
    QPainterPath, QImage
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QSlider, QFrame, QSizePolicy
)

# =====================================================================
# PALET WARNA KHAS SIMRAD TV80 (MARINE DARK SLATE / NAVY)
# =====================================================================
BG_MAIN = QColor("#080f19")
BG_PANEL = QColor("#0c1624")
BG_HEADER = QColor("#12243a")
BORDER_PANEL = QColor("#1e3856")
TEXT_PRIMARY = QColor("#e6f0fa")
TEXT_MUTED = QColor("#7f9bb8")
ACCENT_CYAN = QColor("#00d4ff")
ACCENT_GREEN = QColor("#2ee56b")
ACCENT_AMBER = QColor("#ffb020")
ACCENT_RED = QColor("#ff4545")


class PanelFrame(QFrame):
    """Wadah panel bergaya Simrad TV80 dengan header bar kecil di atasnya."""
    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            PanelFrame {{
                background-color: {BG_PANEL.name()};
                border: 1px solid {BORDER_PANEL.name()};
                border-radius: 3px;
            }}
        """)
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(1, 1, 1, 1)
        self.main_layout.setSpacing(0)

        # Header Bar Panel
        header = QWidget()
        header.setFixedHeight(24)
        header.setStyleSheet(f"""
            background-color: {BG_HEADER.name()};
            border-bottom: 1px solid {BORDER_PANEL.name()};
        """)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(8, 0, 8, 0)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet(
            f"color: {TEXT_PRIMARY.name()}; font-weight: bold; font-size: 11px; border: none;"
        )
        lbl_sub = QLabel(subtitle)
        lbl_sub.setStyleSheet(
            f"color: {ACCENT_CYAN.name()}; font-size: 10px; border: none;"
        )
        h_layout.addWidget(lbl_title)
        h_layout.addStretch()
        h_layout.addWidget(lbl_sub)

        self.main_layout.addWidget(header)


# =====================================================================
# 1. PANEL GEOMETRI TRAWL (TOP-DOWN VIEW)
# =====================================================================
class TrawlGeometryWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 240)
        self.door_spread = 112.4      # meter
        self.wing_spread = 28.6       # meter
        self.port_roll = -4.2         # derajat
        self.stbd_roll = 3.8          # derajat
        self.port_pitch = 6.1         # derajat
        self.stbd_pitch = 5.9         # derajat
        self.warp_length = 420.0      # meter
        self.catch_fill = 0.45        # 0.0 - 1.0
        self.phase = 0.0

    def update_state(self, spread, roll_p, roll_s, pitch_p, pitch_s, catch_fill, phase):
        self.door_spread = spread
        self.port_roll = roll_p
        self.stbd_roll = roll_s
        self.port_pitch = pitch_p
        self.stbd_pitch = pitch_s
        self.catch_fill = catch_fill
        self.phase = phase
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # Latar & Grid Skala Jarak
        painter.fillRect(0, 0, w, h, QColor("#07101c"))
        pen_grid = QPen(QColor("#13263d"), 1, Qt.DashLine)
        painter.setPen(pen_grid)

        cx = w * 0.5
        for i in range(1, 6):
            y = h * (i / 6.0)
            painter.drawLine(0, int(y), w, int(y))
        painter.drawLine(int(cx), 0, int(cx), h)

        # Posisi Kapal di Atas
        vessel_y = 26
        vessel_path = QPainterPath()
        vessel_path.moveTo(cx, vessel_y - 16)
        vessel_path.lineTo(cx + 10, vessel_y - 4)
        vessel_path.lineTo(cx + 10, vessel_y + 14)
        vessel_path.lineTo(cx - 10, vessel_y + 14)
        vessel_path.lineTo(cx - 10, vessel_y - 4)
        vessel_path.closeSubpath()
        painter.setPen(QPen(ACCENT_CYAN, 1.5))
        painter.setBrush(QBrush(QColor("#173a5e")))
        painter.drawPath(vessel_path)

        # Kalkulasi Koordinat Trawl Doors (Skala Dinamis)
        px_per_meter = min(w / 180.0, 2.6)
        half_spread_px = (self.door_spread * 0.5) * px_per_meter
        sway = math.sin(self.phase * 0.7) * 4.0

        door_y = h * 0.44
        port_x = cx - half_spread_px + sway
        stbd_x = cx + half_spread_px + sway

        # Kabel Warp dari Kapal ke Doors
        painter.setPen(QPen(QColor("#6989ab"), 1.5))
        painter.drawLine(QPointF(cx - 4, vessel_y + 14), QPointF(port_x, door_y))
        painter.drawLine(QPointF(cx + 4, vessel_y + 14), QPointF(stbd_x, door_y))

        # Sweeps & Bridles dari Doors ke Sayap Jaring
        wing_half_px = (self.wing_spread * 0.5) * px_per_meter
        wing_y = h * 0.62
        wing_port_x = cx - wing_half_px + sway * 1.2
        wing_stbd_x = cx + wing_half_px + sway * 1.2

        painter.setPen(QPen(QColor("#43a078"), 1.3))
        painter.drawLine(QPointF(port_x, door_y), QPointF(wing_port_x, wing_y))
        painter.drawLine(QPointF(stbd_x, door_y), QPointF(wing_stbd_x, wing_y))

        # Badan Jaring & Cod-End
        cod_y = h * 0.88
        cod_x = cx + sway * 1.4
        net_path = QPainterPath()
        net_path.moveTo(wing_port_x, wing_y)
        net_path.quadTo(cx, wing_y + 14, wing_stbd_x, wing_y)
        net_path.lineTo(cod_x + 7, cod_y - 16)
        net_path.quadTo(cod_x + 9, cod_y, cod_x, cod_y + 4)
        net_path.quadTo(cod_x - 9, cod_y, cod_x - 7, cod_y - 16)
        net_path.closeSubpath()

        painter.setPen(QPen(ACCENT_GREEN, 1.5))
        painter.setBrush(QBrush(QColor(46, 229, 107, 45)))
        painter.drawPath(net_path)

        # Indikator Kepenuhan Cod-End (Merah/Amber jika penuh)
        fill_color = ACCENT_RED if self.catch_fill > 0.8 else ACCENT_AMBER
        painter.setBrush(QBrush(fill_color))
        painter.setPen(Qt.NoPen)
        fill_r = 4 + self.catch_fill * 5
        painter.drawEllipse(QPointF(cod_x, cod_y - 6), fill_r, fill_r * 1.4)

        # Gambar Trawl Doors (Port & Starboard)
        self._draw_door(painter, port_x, door_y, -22, "PORT DOOR", self.port_roll, self.port_pitch, True)
        self._draw_door(painter, stbd_x, door_y, 22, "STBD DOOR", self.stbd_roll, self.stbd_pitch, False)

        # Garis Ukur Door Spread
        painter.setPen(QPen(ACCENT_CYAN, 1, Qt.DotLine))
        painter.drawLine(QPointF(port_x, door_y), QPointF(stbd_x, door_y))

        badge_rect = QRectF(cx - 58, door_y - 11, 116, 22)
        painter.setBrush(QBrush(QColor("#0a192b")))
        painter.setPen(QPen(ACCENT_CYAN, 1))
        painter.drawRoundedRect(badge_rect, 3, 3)
        painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
        painter.setPen(ACCENT_CYAN)
        painter.drawText(badge_rect, Qt.AlignCenter, f"SPREAD: {self.door_spread:.1f} m")

        # Info Warp di Pojok Kiri Atas
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(TEXT_MUTED)
        painter.drawText(10, 18, f"WARP OUT: {self.warp_length:.0f} m")
        painter.drawText(10, 32, f"WING SPREAD: {self.wing_spread:.1f} m")

    def _draw_door(self, painter, x, y, angle_deg, label, roll, pitch, is_port):
        painter.save()
        painter.translate(x, y)
        painter.rotate(angle_deg)
        painter.setPen(QPen(ACCENT_AMBER, 1.5))
        painter.setBrush(QBrush(QColor("#3d2c10")))
        painter.drawRect(QRectF(-3, -11, 6, 22))
        painter.restore()

        painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
        painter.setPen(TEXT_PRIMARY)
        offset_x = -85 if is_port else 12
        painter.drawText(int(x + offset_x), int(y - 6), label)
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(ACCENT_GREEN if abs(roll) < 12 else ACCENT_RED)
        painter.drawText(int(x + offset_x), int(y + 7), f"R:{roll:+.1f}° P:{pitch:+.1f}°")


# =====================================================================
# 2. PANEL PX TRAWLEYE (NET ECHOGRAM WATERFALL)
# =====================================================================
class TrawlEyeEchogramWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 240)
        self.cols = 240
        self.rows = 140
        # Buffer intensitas (0.0 - 1.0)
        self.data = np.zeros((self.rows, self.cols), dtype=np.float32)
        self.gain = 1.0
        self.lut = self._build_simrad_colormap()

    def _build_simrad_colormap(self):
        """Skala warna klasik echogram Simrad (Biru gelap -> Cyan -> Hijau -> Kuning -> Merah/Cokelat)."""
        stops = [
            (0.00, (6, 14, 26)),
            (0.18, (12, 42, 84)),
            (0.35, (0, 145, 190)),
            (0.55, (46, 210, 90)),
            (0.75, (245, 220, 40)),
            (0.90, (235, 65, 35)),
            (1.00, (140, 20, 20)),
        ]
        lut = np.zeros((256, 3), dtype=np.uint8)
        for i in range(256):
            v = i / 255.0
            for idx in range(len(stops) - 1):
                p0, c0 = stops[idx]
                p1, c1 = stops[idx + 1]
                if p0 <= v <= p1:
                    t = (v - p0) / (p1 - p0 + 1e-6)
                    lut[i] = [
                        int(c0[0] + t * (c1[0] - c0[0])),
                        int(c0[1] + t * (c1[1] - c0[1])),
                        int(c0[2] + t * (c1[2] - c0[2])),
                    ]
                    break
        return lut

    def push_ping(self, vertical_opening: float, clearance: float, phase: float):
        """Menambahkan 1 kolom ping baru dari sensor PX TrawlEye di headrope."""
        col = np.random.uniform(0.02, 0.10, size=self.rows).astype(np.float32)

        # Garis Headrope (bagian atas layar, sekitar baris 8)
        col[6:10] = 0.85

        # Posisi Footrope & Seabed berdasarkan bukaan vertikal dan clearance (skala 0 - 40m)
        max_range_m = 40.0
        footrope_row = int(np.clip((vertical_opening / max_range_m) * self.rows, 20, self.rows - 25))
        seabed_row = int(np.clip(((vertical_opening + clearance) / max_range_m) * self.rows, footrope_row + 6, self.rows - 5))

        # Gema Footrope (garis tipis terang)
        col[footrope_row - 1:footrope_row + 2] = 0.78

        # Gema Dasar Laut (Seabed - pita tebal merah/cokelat)
        col[seabed_row:seabed_row + 5] = 0.98
        col[seabed_row + 5:min(self.rows, seabed_row + 14)] = np.linspace(0.65, 0.25, min(self.rows, seabed_row + 14) - (seabed_row + 5))

        # Simulasi gerombolan ikan masuk ke mulut jaring (antara headrope & footrope)
        if math.sin(phase * 0.45) > 0.15:
            school_center = int(14 + (footrope_row - 18) * (0.5 + 0.35 * math.sin(phase * 1.1)))
            school_half = random.randint(4, 10)
            s_start = max(11, school_center - school_half)
            s_end = min(footrope_row - 2, school_center + school_half)
            if s_end > s_start:
                col[s_start:s_end] = np.random.uniform(0.55, 0.92, size=s_end - s_start)

        # Geser waterfall ke kiri
        self.data[:, :-1] = self.data[:, 1:]
        self.data[:, -1] = col
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        w, h = self.width(), self.height()

        scaled = np.clip(self.data * self.gain * 255.0, 0, 255).astype(np.uint8)
        rgb = self.lut[scaled]
        img = QImage(rgb.data, self.cols, self.rows, self.cols * 3, QImage.Format_RGB888)
        painter.drawImage(QRectF(0, 0, w, h), img)

        # Overlay Skala Kedalaman dari Headrope (0m - 40m)
        painter.setPen(QPen(QColor(255, 255, 255, 55), 1, Qt.DashLine))
        painter.setFont(QFont("Segoe UI", 8))
        for m in (10, 20, 30):
            y = int((m / 40.0) * h)
            painter.drawLine(0, y, w, y)
            painter.setPen(TEXT_PRIMARY)
            painter.drawText(w - 34, y - 3, f"{m} m")
            painter.setPen(QPen(QColor(255, 255, 255, 55), 1, Qt.DashLine))

        painter.setPen(ACCENT_CYAN)
        painter.drawText(8, 16, "HEADROPE (0.0 m)")


# =====================================================================
# 3. PANEL TELEMETRY DIGITAL GAUGES
# =====================================================================
class TelemetryCard(QFrame):
    def __init__(self, title: str, unit: str, color: QColor = ACCENT_CYAN, parent=None):
        super().__init__(parent)
        self.accent = color
        self.setStyleSheet(f"""
            TelemetryCard {{
                background-color: #091320;
                border: 1px solid #182e47;
                border-radius: 3px;
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(2)

        top = QHBoxLayout()
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet(f"color: {TEXT_MUTED.name()}; font-size: 10px; font-weight: bold; border: none;")
        lbl_u = QLabel(unit)
        lbl_u.setStyleSheet(f"color: {color.name()}; font-size: 10px; font-weight: bold; border: none;")
        top.addWidget(lbl_t)
        top.addStretch()
        top.addWidget(lbl_u)

        self.lbl_val = QLabel("--.-")
        self.lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_val.setStyleSheet(
            f"color: {TEXT_PRIMARY.name()}; font-family: 'Consolas', 'Segoe UI'; font-size: 24px; font-weight: bold; border: none;"
        )

        layout.addLayout(top)
        layout.addWidget(self.lbl_val)

    def set_value(self, val_str: str):
        self.lbl_val.setText(val_str)


# =====================================================================
# 4. PANEL SPECTRUM ANALYZER & CATCH MONITOR
# =====================================================================
class SpectrumAndCatchWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 200)
        self.freqs = np.linspace(38.0, 52.0, 140)  # kHz
        self.spectrum = np.full(140, -115.0)
        self.catch_pct = 45.0

    def update_spectrum(self, catch_pct: float, phase: float):
        self.catch_pct = catch_pct
        # Noise floor kapal (-115 dB s/d -105 dB)
        noise = -114.0 + np.random.normal(0, 1.8, size=self.freqs.shape)
        # Puncak sinyal kanal sensor PX (misal di 42.5 kHz, 45.2 kHz, 48.0 kHz)
        peaks = (
            26.0 * np.exp(-0.5 * ((self.freqs - 42.5) / 0.25) ** 2)
            + 31.0 * np.exp(-0.5 * ((self.freqs - 45.2) / 0.22) ** 2)
            + 22.0 * np.exp(-0.5 * ((self.freqs - 48.0) / 0.28) ** 2)
        )
        self.spectrum = np.clip(noise + peaks + math.sin(phase) * 1.5, -125, -70)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        painter.fillRect(0, 0, w, h, QColor("#07101c"))

        # Bagian Atas: Bar Indikator Cod-End Catch
        bar_rect = QRectF(12, 10, w - 24, 24)
        painter.setPen(QPen(BORDER_PANEL, 1))
        painter.setBrush(QBrush(QColor("#0d1d30")))
        painter.drawRoundedRect(bar_rect, 3, 3)

        fill_w = (bar_rect.width() - 4) * (self.catch_pct / 100.0)
        fill_col = ACCENT_GREEN if self.catch_pct < 70 else (ACCENT_AMBER if self.catch_pct < 90 else ACCENT_RED)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(fill_col))
        painter.drawRoundedRect(QRectF(bar_rect.x() + 2, bar_rect.y() + 2, fill_w, bar_rect.height() - 4), 2, 2)

        painter.setPen(TEXT_PRIMARY)
        painter.setFont(QFont("Segoe UI", 9, QFont.Bold))
        painter.drawText(bar_rect, Qt.AlignCenter, f"COD-END CATCH SENSOR: {self.catch_pct:.0f}% FULL")

        # Bagian Bawah: Hydrophone Spectrum Analyzer (38 kHz - 52 kHz)
        plot = QRectF(42, 46, w - 56, h - 72)
        painter.setPen(QPen(QColor("#162c46"), 1))
        painter.drawRect(plot)

        # Grid dB
        painter.setFont(QFont("Segoe UI", 8))
        for db in (-80, -95, -110):
            norm_y = (-70.0 - db) / 55.0
            y = plot.top() + norm_y * plot.height()
            painter.setPen(QPen(QColor("#13263d"), 1, Qt.DashLine))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(TEXT_MUTED)
            painter.drawText(6, int(y + 4), f"{db}dB")

        # Kurva Spektrum
        path = QPainterPath()
        for i, val in enumerate(self.spectrum):
            x = plot.left() + (i / (len(self.spectrum) - 1)) * plot.width()
            norm_y = (-70.0 - val) / 55.0
            y = plot.top() + np.clip(norm_y, 0.0, 1.0) * plot.height()
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)

        painter.setPen(QPen(ACCENT_CYAN, 1.6))
        painter.drawPath(path)

        # Label Frekuensi X-Axis
        painter.setPen(TEXT_MUTED)
        for f_khz in (38, 42, 45, 48, 52):
            nx = (f_khz - 38.0) / 14.0
            x = plot.left() + nx * plot.width()
            painter.drawText(int(x - 14), int(plot.bottom() + 14), f"{f_khz}kHz")


# =====================================================================
# MAIN WINDOW: SIMRAD TV80
# =====================================================================
class SimradTV80Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Simrad TV80 - Trawl Monitoring System")
        self.resize(1280, 800)
        self.setStyleSheet(f"background-color: {BG_MAIN.name()}; color: {TEXT_PRIMARY.name()};")

        self.phase = 0.0
        self.catch_fill = 0.32
        self.running = True

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(6, 6, 6, 6)
        root_layout.setSpacing(6)

        # --- TOP BAR KHAS SIMRAD TV80 ---
        top_bar = QFrame()
        top_bar.setFixedHeight(38)
        top_bar.setStyleSheet(f"""
            background-color: #102238;
            border: 1px solid {BORDER_PANEL.name()};
            border-radius: 3px;
        """)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(12, 0, 12, 0)

        lbl_brand = QLabel("SIMRAD  TV80")
        lbl_brand.setStyleSheet("color: #ffffff; font-size: 15px; font-weight: bold; letter-spacing: 1px; border: none;")

        lbl_mode = QLabel("MODE: PELAGIC / SEMI-PELAGIC TRAWL  |  RX: SR70 ONLINE")
        lbl_mode.setStyleSheet(f"color: {ACCENT_GREEN.name()}; font-size: 11px; font-weight: bold; border: none;")

        self.lbl_clock = QLabel()
        self.lbl_clock.setStyleSheet(f"color: {TEXT_PRIMARY.name()}; font-family: Consolas; font-size: 12px; border: none;")

        # Kontrol Gain Echogram
        lbl_gain = QLabel("ECHOGAIN:")
        lbl_gain.setStyleSheet(f"color: {TEXT_MUTED.name()}; font-size: 10px; border: none;")
        self.slider_gain = QSlider(Qt.Horizontal)
        self.slider_gain.setRange(50, 200)
        self.slider_gain.setValue(100)
        self.slider_gain.setFixedWidth(90)
        self.slider_gain.valueChanged.connect(self._on_gain_changed)

        self.btn_sim = QPushButton("SIMULATION: RUNNING")
        self.btn_sim.setCheckable(True)
        self.btn_sim.setChecked(True)
        self.btn_sim.setStyleSheet(f"""
            QPushButton {{
                background-color: #173c2a;
                color: {ACCENT_GREEN.name()};
                border: 1px solid {ACCENT_GREEN.name()};
                padding: 4px 10px;
                font-size: 11px;
                font-weight: bold;
                border-radius: 2px;
            }}
            QPushButton:!checked {{
                background-color: #3a1a1a;
                color: {ACCENT_RED.name()};
                border: 1px solid {ACCENT_RED.name()};
            }}
        """)
        self.btn_sim.clicked.connect(self._toggle_sim)

        tb_layout.addWidget(lbl_brand)
        tb_layout.addSpacing(20)
        tb_layout.addWidget(lbl_mode)
        tb_layout.addStretch()
        tb_layout.addWidget(lbl_gain)
        tb_layout.addWidget(self.slider_gain)
        tb_layout.addSpacing(12)
        tb_layout.addWidget(self.btn_sim)
        tb_layout.addSpacing(12)
        tb_layout.addWidget(self.lbl_clock)

        root_layout.addWidget(top_bar)

        # --- 4-VIEW GRID (2x2) ---
        grid = QGridLayout()
        grid.setSpacing(6)

        # Panel 1: Trawl Geometry
        p_geom = PanelFrame("TRAWL GEOMETRY (TOP-DOWN)", "PX MULTISENSOR + DOOR SENSORS")
        self.geom_widget = TrawlGeometryWidget()
        p_geom.main_layout.addWidget(self.geom_widget)

        # Panel 2: PX TrawlEye Echogram
        p_echo = PanelFrame("PX TRAWLEYE ECHOGRAM", "CH1: 45.2 kHz  |  RANGE: 40 m")
        self.echo_widget = TrawlEyeEchogramWidget()
        p_echo.main_layout.addWidget(self.echo_widget)

        # Panel 3: Telemetry Digital Gauges
        p_telem = PanelFrame("GEAR TELEMETRY DATA", "REAL-TIME ACOUSTIC LINK")
        telem_container = QWidget()
        telem_grid = QGridLayout(telem_container)
        telem_grid.setContentsMargins(8, 8, 8, 8)
        telem_grid.setSpacing(8)

        self.card_depth = TelemetryCard("HEADROPE DEPTH", "m", ACCENT_CYAN)
        self.card_spread = TelemetryCard("DOOR SPREAD", "m", ACCENT_GREEN)
        self.card_opening = TelemetryCard("VERTICAL OPENING", "m", ACCENT_CYAN)
        self.card_clearance = TelemetryCard("BOTTOM CLEARANCE", "m", ACCENT_AMBER)
        self.card_flow = TelemetryCard("TRAWL FLOW / SPEED", "kn", ACCENT_GREEN)
        self.card_temp = TelemetryCard("WATER TEMP", "°C", ACCENT_CYAN)

        telem_grid.addWidget(self.card_depth, 0, 0)
        telem_grid.addWidget(self.card_spread, 0, 1)
        telem_grid.addWidget(self.card_opening, 0, 2)
        telem_grid.addWidget(self.card_clearance, 1, 0)
        telem_grid.addWidget(self.card_flow, 1, 1)
        telem_grid.addWidget(self.card_temp, 1, 2)
        p_telem.main_layout.addWidget(telem_container)

        # Panel 4: Spectrum Analyzer & Catch
        p_spec = PanelFrame("HYDROPHONE SPECTRUM & CATCH", "SR70 RECEIVER DIAGNOSTICS")
        self.spec_widget = SpectrumAndCatchWidget()
        p_spec.main_layout.addWidget(self.spec_widget)

        grid.addWidget(p_geom, 0, 0)
        grid.addWidget(p_echo, 0, 1)
        grid.addWidget(p_telem, 1, 0)
        grid.addWidget(p_spec, 1, 1)

        grid.setRowStretch(0, 3)
        grid.setRowStretch(1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        root_layout.addLayout(grid)

        # Timer Update Simulasi (150 ms)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(150)
        self._tick()

    def _on_gain_changed(self, value: int):
        self.echo_widget.gain = value / 100.0

    def _toggle_sim(self, checked: bool):
        self.running = checked
        self.btn_sim.setText("SIMULATION: RUNNING" if checked else "SIMULATION: PAUSED")

    def _tick(self):
        self.lbl_clock.setText(datetime.utcnow().strftime("UTC %H:%M:%S"))
        if not self.running:
            return

        self.phase += 0.12
        depth = 148.5 + math.sin(self.phase * 0.3) * 3.2
        spread = 112.0 + math.sin(self.phase * 0.5) * 2.8
        opening = 18.4 + math.cos(self.phase * 0.6) * 1.1
        clearance = 8.5 + math.sin(self.phase * 0.4) * 2.4
        flow = 3.6 + math.sin(self.phase * 0.8) * 0.2
        temp = 6.4 + math.cos(self.phase * 0.2) * 0.1

        roll_p = -4.0 + math.sin(self.phase * 0.9) * 1.5
        roll_s = 3.8 + math.cos(self.phase * 0.85) * 1.4
        pitch_p = 6.0 + math.sin(self.phase * 0.7) * 0.9
        pitch_s = 5.8 + math.cos(self.phase * 0.75) * 0.9

        self.catch_fill = min(1.0, self.catch_fill + 0.0008)
        if self.catch_fill >= 1.0:
            self.catch_fill = 0.15

        # Update semua panel
        self.card_depth.set_value(f"{depth:.1f}")
        self.card_spread.set_value(f"{spread:.1f}")
        self.card_opening.set_value(f"{opening:.1f}")
        self.card_clearance.set_value(f"{clearance:.1f}")
        self.card_flow.set_value(f"{flow:.1f}")
        self.card_temp.set_value(f"{temp:.1f}")

        self.geom_widget.update_state(spread, roll_p, roll_s, pitch_p, pitch_s, self.catch_fill, self.phase)
        self.echo_widget.push_ping(opening, clearance, self.phase)
        self.spec_widget.update_spectrum(self.catch_fill * 100.0, self.phase)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 9))
    win = SimradTV80Window()
    win.show()
    sys.exit(app.exec())