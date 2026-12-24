import sys
import math
import random
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, QTimer, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont,
    QConicalGradient, QRadialGradient, QPolygonF, QPainterPath
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QSlider, QPushButton, QComboBox, QFrame, QGroupBox,
    QTableWidget, QTableWidgetItem, QHeaderView
)


@dataclass
class FishSchool:
    id: str
    x: float          # Posisi X dunia (meter, Timur +)
    y: float          # Posisi Y dunia (meter, Utara +)
    depth: float      # Kedalaman (meter)
    radius: float     # Radius rata-rata gerombolan (meter)
    density: float    # Kepadatan akustik / Target Strength (0.4 - 1.0)
    vx: float         # Kecepatan X (m/s)
    vy: float         # Kecepatan Y (m/s)
    elongation: float = 1.6       # Rasio pemanjangan bentuk (1.0 = bulat, >1.5 = lonjong)
    morph_phase: float = 0.0      # Fase animasi perubahan bentuk
    # Koefisien harmonik (frekuensi, amplitudo, offset fase) untuk kontur organik
    harmonics: List[Tuple[int, float, float]] = field(default_factory=list)
    detected_alpha: float = 0.0
    last_bearing: float = 0.0
    last_range: float = 0.0
    is_visible: bool = False

    def __post_init__(self):
        if not self.harmonics:
            rng = random.Random(hash(self.id))
            self.harmonics = [
                (2, rng.uniform(0.10, 0.22), rng.uniform(0, math.tau)),
                (3, rng.uniform(0.08, 0.18), rng.uniform(0, math.tau)),
                (5, rng.uniform(0.04, 0.10), rng.uniform(0, math.tau)),
            ]


class SonarDisplayWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(640, 640)
        self.setMouseTracking(True)

        # Parameter Kapal
        self.vessel_x = 0.0
        self.vessel_y = 0.0
        self.vessel_heading = 35.0   # Derajat (0 = Utara)
        self.vessel_speed = 2.5      # m/s

        # Parameter Sonar
        self.max_range = 500.0       # Meter
        self.gain = 75               # 0 - 100
        self.beam_angle = 0.0        # Sudut sapuan saat ini (0 - 360)
        self.scan_speed = 120.0      # Derajat per detik
        self.head_up = True          # True = Head-Up, False = North-Up
        self.is_running = True
        self.sim_time = 0.0

        # Data Kelompok Ikan
        self.schools: List[FishSchool] = []
        self.selected_school: Optional[FishSchool] = None
        self.mouse_range_bearing = (0.0, 0.0)

        self._init_default_schools()

        # Timer Simulasi (30 FPS)
        self.dt = 0.033
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_simulation)
        self.timer.start(int(self.dt * 1000))

    def _init_default_schools(self):
        self.schools = [
            FishSchool("FS-01", 140.0, 210.0, 28.0, 34.0, 0.92, -0.6, -0.4, elongation=1.9, morph_phase=0.4),
            FishSchool("FS-02", -220.0, 150.0, 42.0, 48.0, 0.85, 0.8, -0.3, elongation=2.3, morph_phase=1.8),
            FishSchool("FS-03", 80.0, -290.0, 18.0, 24.0, 0.78, -0.5, 0.7, elongation=1.4, morph_phase=3.1),
            FishSchool("FS-04", -120.0, -180.0, 55.0, 42.0, 0.95, 0.3, 0.5, elongation=2.1, morph_phase=4.5),
            FishSchool("FS-05", 310.0, -90.0, 35.0, 30.0, 0.68, -0.7, 0.2, elongation=1.7, morph_phase=2.2),
        ]

    def spawn_school_at_screen(self, sx: float, sy: float):
        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius_px = min(cx, cy) - 45.0
        if radius_px <= 0:
            return

        dx_px = sx - cx
        dy_px = cy - sy
        dist_px = math.hypot(dx_px, dy_px)
        if dist_px > radius_px:
            return

        scale = self.max_range / radius_px
        rel_angle_rad = math.atan2(dx_px, dy_px)
        world_angle_rad = rel_angle_rad + (math.radians(self.vessel_heading) if self.head_up else 0.0)

        dist_m = dist_px * scale
        wx = self.vessel_x + dist_m * math.sin(world_angle_rad)
        wy = self.vessel_y + dist_m * math.cos(world_angle_rad)

        idx = len(self.schools) + 1
        new_school = FishSchool(
            id=f"FS-{idx:02d}",
            x=wx,
            y=wy,
            depth=round(random.uniform(15.0, 65.0), 1),
            radius=round(random.uniform(18.0, 55.0), 1),
            density=round(random.uniform(0.65, 0.98), 2),
            vx=round(random.uniform(-1.1, 1.1), 2),
            vy=round(random.uniform(-1.1, 1.1), 2),
            elongation=round(random.uniform(1.3, 2.5), 2),
            morph_phase=random.uniform(0, math.tau),
            detected_alpha=1.0
        )
        self.schools.append(new_school)
        self.selected_school = new_school

    def update_simulation(self):
        if not self.is_running:
            self.update()
            return

        self.sim_time += self.dt

        # 1. Update posisi kapal
        hdg_rad = math.radians(self.vessel_heading)
        self.vessel_x += self.vessel_speed * math.sin(hdg_rad) * self.dt
        self.vessel_y += self.vessel_speed * math.cos(hdg_rad) * self.dt

        # 2. Update sudut sapuan sonar
        prev_beam = self.beam_angle
        self.beam_angle = (self.beam_angle + self.scan_speed * self.dt) % 360.0

        # 3. Update posisi kelompok ikan, morfologi & deteksi sapuan beam
        for fs in self.schools:
            fs.x += fs.vx * self.dt
            fs.y += fs.vy * self.dt
            fs.morph_phase += self.dt * 0.85  # Kecepatan denyut/perubahan kontur

            dx = fs.x - self.vessel_x
            dy = fs.y - self.vessel_y
            rng = math.hypot(dx, dy)

            true_bearing = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
            display_bearing = (true_bearing - self.vessel_heading + 360.0) % 360.0 if self.head_up else true_bearing

            fs.last_range = rng
            fs.last_bearing = true_bearing
            fs.is_visible = rng <= self.max_range

            if fs.is_visible and self._angle_crossed(prev_beam, self.beam_angle, display_bearing):
                attenuation = max(0.25, 1.0 - (rng / self.max_range) * 0.5)
                gain_factor = self.gain / 75.0
                strength = min(1.0, fs.density * attenuation * gain_factor)
                if strength > 0.25:
                    fs.detected_alpha = strength
            else:
                fs.detected_alpha = max(0.0, fs.detected_alpha - 0.16 * self.dt)

        self.update()

    @staticmethod
    def _angle_crossed(a1: float, a2: float, target: float) -> bool:
        if a1 <= a2:
            return a1 <= target <= a2
        return target >= a1 or target <= a2

    def _build_school_polygon(self, fs: FishSchool, sx: float, sy: float, base_r_px: float, layer_scale: float = 1.0) -> QPolygonF:
        """Membentuk poligon amoeboid dinamis yang memanjang searah vektor renang ikan."""
        # Orientasi renang di layar (radian dari sumbu +X layar)
        swim_world_rad = math.atan2(fs.vx, fs.vy)
        swim_disp_rad = swim_world_rad - (math.radians(self.vessel_heading) if self.head_up else 0.0)
        # Konversi dari azimuth (0 = atas) ke sudut layar standar (0 = kanan)
        rot_rad = swim_disp_rad - math.pi / 2.0

        cos_rot = math.cos(rot_rad)
        sin_rot = math.sin(rot_rad)

        # Faktor bernapas (ekspansi-kontraksi ukuran gerombolan ~ +-10%)
        pulse = 1.0 + 0.09 * math.sin(fs.morph_phase * 0.7)

        points = []
        steps = 28
        for i in range(steps):
            theta = (i / steps) * math.tau

            # Deformasi harmonik tepi agar tidak bulat simetris
            radial_mod = 1.0
            for freq, amp, phase_off in fs.harmonics:
                radial_mod += amp * math.sin(freq * theta + fs.morph_phase + phase_off)

            r = base_r_px * layer_scale * pulse * radial_mod

            # Koordinat lokal sebelum rotasi (sumbu X dipanjangkan sesuai elongation)
            lx = r * fs.elongation * math.cos(theta)
            ly = r * (1.0 / math.sqrt(fs.elongation)) * math.sin(theta)

            # Rotasi sejajar arah renang & translasi ke posisi layar
            px = sx + (lx * cos_rot - ly * sin_rot)
            py = sy + (lx * sin_rot + ly * cos_rot)
            points.append(QPointF(px, py))

        return QPolygonF(points)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            clicked = self._find_school_at_pixel(event.position().x(), event.position().y())
            if clicked:
                self.selected_school = clicked
            else:
                self.spawn_school_at_screen(event.position().x(), event.position().y())
            self.update()

    def mouseMoveEvent(self, event):
        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius_px = min(cx, cy) - 45.0
        if radius_px <= 0:
            return

        dx_px = event.position().x() - cx
        dy_px = cy - event.position().y()
        dist_px = math.hypot(dx_px, dy_px)
        scale = self.max_range / radius_px

        rel_deg = (math.degrees(math.atan2(dx_px, dy_px)) + 360.0) % 360.0
        true_deg = (rel_deg + self.vessel_heading) % 360.0 if self.head_up else rel_deg
        rng_m = min(self.max_range, dist_px * scale)

        self.mouse_range_bearing = (rng_m, true_deg)
        self.update()

    def _find_school_at_pixel(self, px: float, py: float) -> Optional[FishSchool]:
        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius_px = min(cx, cy) - 45.0
        scale = self.max_range / radius_px

        for fs in self.schools:
            if not fs.is_visible:
                continue
            sx, sy = self._world_to_screen(fs.x, fs.y, cx, cy, scale)
            base_r_px = max(10.0, fs.radius / scale)
            poly = self._build_school_polygon(fs, sx, sy, base_r_px, layer_scale=1.15)
            if poly.containsPoint(QPointF(px, py), Qt.OddEvenFill):
                return fs
        return None

    def _world_to_screen(self, wx: float, wy: float, cx: float, cy: float, scale: float):
        dx = wx - self.vessel_x
        dy = wy - self.vessel_y
        rng = math.hypot(dx, dy)
        true_rad = math.atan2(dx, dy)
        disp_rad = true_rad - (math.radians(self.vessel_heading) if self.head_up else 0.0)

        r_px = rng / scale
        sx = cx + r_px * math.sin(disp_rad)
        sy = cy - r_px * math.cos(disp_rad)
        return sx, sy

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        painter.fillRect(self.rect(), QColor("#07111a"))

        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius_px = min(cx, cy) - 45.0
        if radius_px <= 20:
            return
        scale = self.max_range / radius_px

        # 1. Lingkaran Dasar PPI
        bg_grad = QRadialGradient(cx, cy, radius_px)
        bg_grad.setColorAt(0.0, QColor("#0b2330"))
        bg_grad.setColorAt(1.0, QColor("#06151e"))
        painter.setBrush(QBrush(bg_grad))
        painter.setPen(QPen(QColor("#1d4e68"), 2))
        painter.drawEllipse(QPointF(cx, cy), radius_px, radius_px)

        painter.save()
        clip_path = QPainterPath()
        clip_path.addEllipse(QPointF(cx, cy), radius_px, radius_px)
        painter.setClipPath(clip_path)

        # 2. Gambar Kelompok Ikan (Kontur Organik Multi-Lapis)
        for fs in self.schools:
            if not fs.is_visible or fs.detected_alpha <= 0.02:
                continue

            sx, sy = self._world_to_screen(fs.x, fs.y, cx, cy, scale)
            base_r_px = max(9.0, fs.radius / scale)
            alpha = int(255 * fs.detected_alpha)

            # Lapisan kontur akustik dari tepi (hijau) ke inti padat (merah-oranye)
            layers = [
                (1.05, QColor(30, 210, 105, int(alpha * 0.42))),
                (0.75, QColor(245, 200, 15, int(alpha * 0.72))),
                (0.45, QColor(255, 65, 30, int(alpha * 0.92))),
            ]

            painter.setPen(Qt.NoPen)
            outer_poly = None
            for l_scale, color in layers:
                poly = self._build_school_polygon(fs, sx, sy, base_r_px, layer_scale=l_scale)
                if outer_poly is None:
                    outer_poly = poly
                painter.setBrush(QBrush(color))
                painter.drawPolygon(poly)

            # Bintik-bintik kepadatan ikan yang mengikuti kontur poligon
            rng_gen = random.Random(hash(fs.id))
            painter.setBrush(QColor(255, 245, 190, int(alpha * 0.75)))
            for _ in range(16):
                ang = rng_gen.uniform(0, math.tau)
                dist = rng_gen.uniform(0, base_r_px * 0.85)
                pt = QPointF(sx + dist * math.cos(ang), sy + dist * math.sin(ang))
                if outer_poly and outer_poly.containsPoint(pt, Qt.OddEvenFill):
                    painter.drawEllipse(pt, 1.4, 1.4)

            # Garis batas putus-putus saat target dipilih
            is_sel = (self.selected_school and self.selected_school.id == fs.id)
            if is_sel:
                sel_poly = self._build_school_polygon(fs, sx, sy, base_r_px, layer_scale=1.18)
                painter.setPen(QPen(QColor("#00f0ff"), 1.5, Qt.DashLine))
                painter.setBrush(Qt.NoBrush)
                painter.drawPolygon(sel_poly)

            # Label ID & Kedalaman di sisi kanan bentuk
            offset_x = base_r_px * math.sqrt(fs.elongation) + 6
            painter.setPen(QColor(210, 245, 255, max(120, alpha)))
            painter.setFont(QFont("Consolas", 8, QFont.Bold))
            painter.drawText(QPointF(sx + offset_x, sy - 2), f"{fs.id} ({fs.depth:.0f}m)")

        # 3. Efek Sapuan Beam Omni-Sonar
        qt_angle = (90.0 - self.beam_angle) % 360.0
        sweep_grad = QConicalGradient(cx, cy, qt_angle)
        sweep_grad.setColorAt(0.0, QColor(0, 255, 170, 115))
        sweep_grad.setColorAt(0.12, QColor(0, 255, 170, 25))
        sweep_grad.setColorAt(0.20, QColor(0, 255, 170, 0))
        sweep_grad.setColorAt(1.0, QColor(0, 255, 170, 0))

        painter.setBrush(QBrush(sweep_grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), radius_px, radius_px)

        beam_rad = math.radians(self.beam_angle)
        bx = cx + radius_px * math.sin(beam_rad)
        by = cy - radius_px * math.cos(beam_rad)
        painter.setPen(QPen(QColor("#00ffaa"), 1.8))
        painter.drawLine(QPointF(cx, cy), QPointF(bx, by))

        painter.restore()

        # 4. Cincin Jarak (Range Rings)
        rings = 4
        painter.setFont(QFont("Consolas", 8))
        for i in range(1, rings + 1):
            r = radius_px * (i / rings)
            painter.setPen(QPen(QColor(55, 130, 165, 110), 1, Qt.DotLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), r, r)

            dist_label = f"{int(self.max_range * (i / rings))}m"
            painter.setPen(QColor("#7ec8e3"))
            painter.drawText(QPointF(cx + 4, cy - r + 12), dist_label)

        # 5. Skala Derajat Azimuth
        for deg in range(0, 360, 10):
            disp_deg = (deg - self.vessel_heading + 360.0) % 360.0 if self.head_up else deg
            rad = math.radians(disp_deg)
            inner = radius_px - (8 if deg % 30 == 0 else 4)
            outer = radius_px
            x1, y1 = cx + inner * math.sin(rad), cy - inner * math.cos(rad)
            x2, y2 = cx + outer * math.sin(rad), cy - outer * math.cos(rad)

            painter.setPen(QPen(QColor("#4aa3c7") if deg % 30 == 0 else QColor("#265970"), 1))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            if deg % 30 == 0:
                tx = cx + (radius_px + 18) * math.sin(rad) - 12
                ty = cy - (radius_px + 18) * math.cos(rad) + 4
                lbl = "N" if deg == 0 else ("E" if deg == 90 else ("S" if deg == 180 else ("W" if deg == 270 else f"{deg:03d}")))
                painter.setPen(QColor("#ff6b6b") if deg == 0 else QColor("#9ad4ea"))
                painter.drawText(QPointF(tx, ty), lbl)

        # 6. Garis Haluan Kapal & Simbol Kapal
        hdg_disp_rad = 0.0 if self.head_up else math.radians(self.vessel_heading)
        hx = cx + radius_px * math.sin(hdg_disp_rad)
        hy = cy - radius_px * math.cos(hdg_disp_rad)
        painter.setPen(QPen(QColor(255, 90, 90, 180), 1.5, Qt.DashLine))
        painter.drawLine(QPointF(cx, cy), QPointF(hx, hy))

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(0.0 if self.head_up else self.vessel_heading)
        ship_poly = QPolygonF([
            QPointF(0, -12),
            QPointF(6, 4),
            QPointF(4, 11),
            QPointF(-4, 11),
            QPointF(-6, 4),
        ])
        painter.setBrush(QColor("#ffffff"))
        painter.setPen(QPen(QColor("#00d4ff"), 1.5))
        painter.drawPolygon(ship_poly)
        painter.restore()

        # 7. HUD Overlay
        painter.setPen(QColor("#a8e6ff"))
        painter.setFont(QFont("Consolas", 9, QFont.Bold))
        mode_str = "HEAD-UP" if self.head_up else "NORTH-UP"
        painter.drawText(14, 22, f"MODE  : {mode_str}")
        painter.drawText(14, 38, f"HDG   : {self.vessel_heading:05.1f}°")
        painter.drawText(14, 54, f"SPD   : {self.vessel_speed * 1.94384:.1f} kt")
        painter.drawText(14, 70, f"RANGE : {int(self.max_range)} m")

        rng_m, brg_deg = self.mouse_range_bearing
        painter.setPen(QColor("#69d2e7"))
        painter.drawText(14, self.height() - 14, f"CURSOR -> BRG: {brg_deg:05.1f}° | RNG: {rng_m:05.1f} m  (Klik layar untuk tambah target ikan)")


class OmniSonarWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Omni-Directional Scanning Sonar Simulator — Dynamic Fish Schools")
        self.resize(1120, 720)
        self._apply_dark_theme()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(12)

        self.sonar_widget = SonarDisplayWidget()
        main_layout.addWidget(self.sonar_widget, stretch=3)

        side_panel = QFrame()
        side_panel.setFixedWidth(370)
        side_panel.setObjectName("SidePanel")
        side_layout = QVBoxLayout(side_panel)
        side_layout.setSpacing(10)

        # Group 1: Kontrol Sonar
        grp_sonar = QGroupBox("KONTROL SONAR & NAVIGASI")
        lay_sonar = QVBoxLayout(grp_sonar)

        row_rng = QHBoxLayout()
        row_rng.addWidget(QLabel("Jangkauan (Range):"))
        self.combo_range = QComboBox()
        self.combo_range.addItems(["250 m", "500 m", "1000 m", "1500 m"])
        self.combo_range.setCurrentIndex(1)
        self.combo_range.currentIndexChanged.connect(self._on_range_changed)
        row_rng.addWidget(self.combo_range)
        lay_sonar.addLayout(row_rng)

        row_mode = QHBoxLayout()
        row_mode.addWidget(QLabel("Orientasi PPI:"))
        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["Head-Up (Haluan Atas)", "North-Up (Utara Atas)"])
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        row_mode.addWidget(self.combo_mode)
        lay_sonar.addLayout(row_mode)

        self.lbl_gain = QLabel("Receiver Gain: 75%")
        lay_sonar.addWidget(self.lbl_gain)
        self.slider_gain = QSlider(Qt.Horizontal)
        self.slider_gain.setRange(20, 100)
        self.slider_gain.setValue(75)
        self.slider_gain.valueChanged.connect(self._on_gain_changed)
        lay_sonar.addWidget(self.slider_gain)

        self.lbl_scan = QLabel("Kecepatan Sapuan: 120°/s")
        lay_sonar.addWidget(self.lbl_scan)
        self.slider_scan = QSlider(Qt.Horizontal)
        self.slider_scan.setRange(30, 300)
        self.slider_scan.setValue(120)
        self.slider_scan.valueChanged.connect(self._on_scan_changed)
        lay_sonar.addWidget(self.slider_scan)

        self.lbl_hdg = QLabel("Haluan Kapal (Heading): 035°")
        lay_sonar.addWidget(self.lbl_hdg)
        self.slider_hdg = QSlider(Qt.Horizontal)
        self.slider_hdg.setRange(0, 359)
        self.slider_hdg.setValue(35)
        self.slider_hdg.valueChanged.connect(self._on_hdg_changed)
        lay_sonar.addWidget(self.slider_hdg)

        row_btn = QHBoxLayout()
        self.btn_toggle = QPushButton("PAUSE SCAN")
        self.btn_toggle.clicked.connect(self._on_toggle_scan)
        self.btn_reset = QPushButton("RESET TARGET")
        self.btn_reset.clicked.connect(self._on_reset_targets)
        row_btn.addWidget(self.btn_toggle)
        row_btn.addWidget(self.btn_reset)
        lay_sonar.addLayout(row_btn)

        side_layout.addWidget(grp_sonar)

        # Group 2: Detail Target Terpilih
        grp_sel = QGroupBox("TARGET KELOMPOK IKAN TERPILIH")
        lay_sel = QVBoxLayout(grp_sel)
        self.lbl_selected_info = QLabel("Klik target ikan di layar sonar untuk detail.")
        self.lbl_selected_info.setWordWrap(True)
        self.lbl_selected_info.setStyleSheet("color: #7ef9ff; font-family: Consolas;")
        lay_sel.addWidget(self.lbl_selected_info)
        side_layout.addWidget(grp_sel)

        # Group 3: Tabel Posisi Kelompok Ikan
        grp_table = QGroupBox("DAFTAR POSISI KELOMPOK IKAN (LIVE)")
        lay_table = QVBoxLayout(grp_table)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID", "BRG (°)", "RNG (m)", "DEPTH", "DENS"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.cellClicked.connect(self._on_table_clicked)
        lay_table.addWidget(self.table)
        side_layout.addWidget(grp_table, stretch=1)

        main_layout.addWidget(side_panel)

        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self._refresh_telemetry)
        self.ui_timer.start(250)

    def _apply_dark_theme(self):
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #0b121a;
                color: #d8eaf2;
                font-family: "Segoe UI", sans-serif;
                font-size: 12px;
            }
            #SidePanel {
                background-color: #0f1924;
                border: 1px solid #1e354a;
                border-radius: 6px;
            }
            QGroupBox {
                border: 1px solid #1e354a;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 12px;
                font-weight: bold;
                color: #5bc0eb;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QComboBox, QPushButton {
                background-color: #162636;
                border: 1px solid #284b6b;
                border-radius: 4px;
                padding: 5px 8px;
                color: #e0f4ff;
            }
            QPushButton:hover {
                background-color: #1f374f;
                border-color: #00d4ff;
            }
            QTableWidget {
                background-color: #091119;
                gridline-color: #1b3145;
                border: 1px solid #1e354a;
                font-family: Consolas;
                font-size: 11px;
            }
            QHeaderView::section {
                background-color: #132230;
                color: #7ec8e3;
                border: 1px solid #1e354a;
                padding: 4px;
                font-weight: bold;
            }
        """)

    def _on_range_changed(self, idx: int):
        ranges = [250.0, 500.0, 1000.0, 1500.0]
        self.sonar_widget.max_range = ranges[idx]

    def _on_mode_changed(self, idx: int):
        self.sonar_widget.head_up = (idx == 0)

    def _on_gain_changed(self, val: int):
        self.sonar_widget.gain = val
        self.lbl_gain.setText(f"Receiver Gain: {val}%")

    def _on_scan_changed(self, val: int):
        self.sonar_widget.scan_speed = float(val)
        self.lbl_scan.setText(f"Kecepatan Sapuan: {val}°/s")

    def _on_hdg_changed(self, val: int):
        self.sonar_widget.vessel_heading = float(val)
        self.lbl_hdg.setText(f"Haluan Kapal (Heading): {val:03d}°")

    def _on_toggle_scan(self):
        self.sonar_widget.is_running = not self.sonar_widget.is_running
        self.btn_toggle.setText("PAUSE SCAN" if self.sonar_widget.is_running else "RESUME SCAN")

    def _on_reset_targets(self):
        self.sonar_widget._init_default_schools()
        self.sonar_widget.selected_school = None

    def _on_table_clicked(self, row: int, _col: int):
        if 0 <= row < len(self.sonar_widget.schools):
            self.sonar_widget.selected_school = self.sonar_widget.schools[row]

    def _refresh_telemetry(self):
        schools = self.sonar_widget.schools
        self.table.setRowCount(len(schools))

        for row, fs in enumerate(schools):
            status_color = QColor("#8ef5b5") if fs.is_visible else QColor("#6c7a89")
            items = [
                QTableWidgetItem(fs.id),
                QTableWidgetItem(f"{fs.last_bearing:05.1f}°"),
                QTableWidgetItem(f"{fs.last_range:05.1f}"),
                QTableWidgetItem(f"{fs.depth:.1f}m"),
                QTableWidgetItem(f"{int(fs.density * 100)}%"),
            ]
            for col, item in enumerate(items):
                item.setForeground(status_color)
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)

        sel = self.sonar_widget.selected_school
        if sel:
            spd_kt = math.hypot(sel.vx, sel.vy) * 1.94384
            course = (math.degrees(math.atan2(sel.vx, sel.vy)) + 360.0) % 360.0
            major_axis = sel.radius * 2.0 * sel.elongation
            minor_axis = sel.radius * 2.0 / math.sqrt(sel.elongation)
            est_biomass = (math.pi * (sel.radius ** 2) * 12.0) * sel.density * 0.45 / 1000.0
            self.lbl_selected_info.setText(
                f"ID Target   : {sel.id} {'[IN RANGE]' if sel.is_visible else '[OUT OF RANGE]'}\n"
                f"Posisi Rel  : Bearing {sel.last_bearing:05.1f}° | Jarak {sel.last_range:05.1f} m\n"
                f"Dimensi     : ~{major_axis:.0f}m x {minor_axis:.0f}m | Kedalaman {sel.depth:.1f} m\n"
                f"Gerak Ikan  : Haluan {course:05.1f}° | Kecepatan {spd_kt:.1f} kt\n"
                f"Estimasi    : Kepadatan {int(sel.density * 100)}% (~{est_biomass:.1f} Ton)"
            )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = OmniSonarWindow()
    window.show()
    sys.exit(app.exec())