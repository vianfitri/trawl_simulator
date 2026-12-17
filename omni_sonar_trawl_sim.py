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
    QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox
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
    elongation: float = 1.6
    morph_phase: float = 0.0
    harmonics: List[Tuple[int, float, float]] = field(default_factory=list)
    detected_alpha: float = 0.0
    last_bearing: float = 0.0
    last_range: float = 0.0
    is_visible: bool = False
    in_beam_slice: bool = False

    def __post_init__(self):
        if not self.harmonics:
            rng = random.Random(hash(self.id))
            self.harmonics = [
                (2, rng.uniform(0.10, 0.22), rng.uniform(0, math.tau)),
                (3, rng.uniform(0.08, 0.18), rng.uniform(0, math.tau)),
                (5, rng.uniform(0.04, 0.10), rng.uniform(0, math.tau)),
            ]


@dataclass
class WakeParticle:
    x: float
    y: float
    age: float
    max_age: float
    spread: float


class SonarDisplayWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(660, 660)
        self.setMouseTracking(True)

        # Parameter Kapal
        self.vessel_x = 0.0
        self.vessel_y = 0.0
        self.vessel_heading = 35.0   # Derajat (0 = Utara)
        self.vessel_speed = 2.6      # m/s (~5 knot saat towing trawl)

        # Parameter Sonar
        self.max_range = 500.0       # Meter
        self.gain = 80               # 0 - 100
        self.tilt_angle = -8.0       # Derajat (0 = horizontal, negatif = miring ke bawah)
        self.vertical_beamwidth = 11.0  # Lebar pancaran vertikal (derajat)
        self.beam_angle = 0.0
        self.scan_speed = 135.0      # Derajat per detik
        self.head_up = True
        self.is_running = True
        self.sim_time = 0.0

        # Parameter Trawl Gear
        self.trawl_deployed = True
        self.warp_length = 220.0     # Jarak horizontal trawl dari buritan (meter)
        self.door_spread = 75.0      # Lebar bukaan antar trawl doors (meter)
        self.trawl_depth = 32.0      # Kedalaman mulut jaring (meter)
        self.trawl_bearing_world = (self.vessel_heading + 180.0) % 360.0
        self.trawl_alpha = 0.85      # Intensitas gema trawl saat tersapu beam
        self.show_trawl_overlay = True  # Garis bantu proyeksi vektor trawl

        # Jejak Propeller Wake
        self.wake_particles: List[WakeParticle] = []
        self._wake_accum = 0.0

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
            FishSchool("FS-01", 135.0, 205.0, 30.0, 34.0, 0.92, -0.5, -0.4, elongation=1.9, morph_phase=0.4),
            FishSchool("FS-02", -210.0, 145.0, 42.0, 48.0, 0.85, 0.7, -0.3, elongation=2.3, morph_phase=1.8),
            FishSchool("FS-03", 75.0, -280.0, 22.0, 24.0, 0.78, -0.4, 0.6, elongation=1.4, morph_phase=3.1),
            FishSchool("FS-04", -115.0, -175.0, 55.0, 42.0, 0.95, 0.3, 0.5, elongation=2.1, morph_phase=4.5),
            FishSchool("FS-05", 295.0, -85.0, 35.0, 30.0, 0.68, -0.6, 0.2, elongation=1.7, morph_phase=2.2),
        ]

    def _compute_tilt_response(self, horizontal_range: float, target_depth: float) -> float:
        """Menghitung faktor kekuatan gema berdasarkan irisan vertikal beam (Tilt Angle)."""
        if horizontal_range < 5.0:
            return 0.2
        target_elev_deg = -math.degrees(math.atan2(target_depth, horizontal_range))
        angle_diff = abs(target_elev_deg - self.tilt_angle)
        half_bw = self.vertical_beamwidth * 0.5
        if angle_diff <= half_bw:
            return 1.0
        elif angle_diff <= half_bw * 1.9:
            # Sidelobe / tepi beam melemah bertahap
            return max(0.0, 1.0 - (angle_diff - half_bw) / (half_bw * 0.9))
        return 0.0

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

        # Otomatis sesuaikan kedalaman ikan dekat dengan kedalaman beam saat ini agar langsung terdeteksi
        beam_center_depth = max(10.0, dist_m * math.tan(math.radians(abs(self.tilt_angle))))
        idx = len(self.schools) + 1
        new_school = FishSchool(
            id=f"FS-{idx:02d}",
            x=wx,
            y=wy,
            depth=round(beam_center_depth + random.uniform(-6.0, 6.0), 1),
            radius=round(random.uniform(20.0, 52.0), 1),
            density=round(random.uniform(0.68, 0.98), 2),
            vx=round(random.uniform(-1.0, 1.0), 2),
            vy=round(random.uniform(-1.0, 1.0), 2),
            elongation=round(random.uniform(1.3, 2.4), 2),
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

        # 2. Update dinamika arah trawl (mengekor buritan dengan jeda hidrodinamik)
        astern_world = (self.vessel_heading + 180.0) % 360.0
        diff_ang = (astern_world - self.trawl_bearing_world + 540.0) % 360.0 - 180.0
        self.trawl_bearing_world = (self.trawl_bearing_world + diff_ang * 0.65 * self.dt) % 360.0

        # 3. Generasi partikel Propeller Wake di buritan kapal
        self._wake_accum += self.dt
        if self._wake_accum >= 0.12:
            self._wake_accum = 0.0
            stern_x = self.vessel_x - 14.0 * math.sin(hdg_rad)
            stern_y = self.vessel_y - 14.0 * math.cos(hdg_rad)
            self.wake_particles.append(WakeParticle(
                x=stern_x + random.uniform(-2.0, 2.0),
                y=stern_y + random.uniform(-2.0, 2.0),
                age=0.0,
                max_age=28.0,
                spread=random.uniform(2.5, 5.0)
            ))

        for wp in self.wake_particles:
            wp.age += self.dt
            wp.spread += 0.35 * self.dt
        self.wake_particles = [wp for wp in self.wake_particles if wp.age < wp.max_age]

        # 4. Update sudut sapuan sonar
        prev_beam = self.beam_angle
        self.beam_angle = (self.beam_angle + self.scan_speed * self.dt) % 360.0

        # 5. Update deteksi Trawl saat tersapu beam
        if self.trawl_deployed:
            trawl_disp_brg = (self.trawl_bearing_world - self.vessel_heading + 360.0) % 360.0 if self.head_up else self.trawl_bearing_world
            if self._angle_crossed(prev_beam, self.beam_angle, trawl_disp_brg):
                tilt_resp = self._compute_tilt_response(self.warp_length, self.trawl_depth)
                gain_factor = self.gain / 75.0
                self.trawl_alpha = min(1.0, tilt_resp * gain_factor)
            else:
                self.trawl_alpha = max(0.0, self.trawl_alpha - 0.14 * self.dt)

        # 6. Update posisi kelompok ikan & deteksi sapuan beam + tilt angle
        for fs in self.schools:
            fs.x += fs.vx * self.dt
            fs.y += fs.vy * self.dt
            fs.morph_phase += self.dt * 0.85

            dx = fs.x - self.vessel_x
            dy = fs.y - self.vessel_y
            rng = math.hypot(dx, dy)

            true_bearing = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
            display_bearing = (true_bearing - self.vessel_heading + 360.0) % 360.0 if self.head_up else true_bearing

            fs.last_range = rng
            fs.last_bearing = true_bearing
            fs.is_visible = rng <= self.max_range

            tilt_resp = self._compute_tilt_response(rng, fs.depth)
            fs.in_beam_slice = (tilt_resp > 0.25)

            if fs.is_visible and self._angle_crossed(prev_beam, self.beam_angle, display_bearing):
                attenuation = max(0.25, 1.0 - (rng / self.max_range) * 0.45)
                gain_factor = self.gain / 75.0
                strength = min(1.0, fs.density * attenuation * gain_factor * tilt_resp)
                if strength > 0.15:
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
        swim_world_rad = math.atan2(fs.vx, fs.vy)
        swim_disp_rad = swim_world_rad - (math.radians(self.vessel_heading) if self.head_up else 0.0)
        rot_rad = swim_disp_rad - math.pi / 2.0

        cos_rot = math.cos(rot_rad)
        sin_rot = math.sin(rot_rad)
        pulse = 1.0 + 0.09 * math.sin(fs.morph_phase * 0.7)

        points = []
        steps = 28
        for i in range(steps):
            theta = (i / steps) * math.tau
            radial_mod = 1.0
            for freq, amp, phase_off in fs.harmonics:
                radial_mod += amp * math.sin(freq * theta + fs.morph_phase + phase_off)

            r = base_r_px * layer_scale * pulse * radial_mod
            lx = r * fs.elongation * math.cos(theta)
            ly = r * (1.0 / math.sqrt(fs.elongation)) * math.sin(theta)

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

    def _draw_propeller_wake(self, painter: QPainter, cx: float, cy: float, scale: float):
        """Menggambar turbulensi gelembung baling-baling (Propeller Wake Clutter) di buritan."""
        rng_gen = random.Random(42)
        for wp in self.wake_particles:
            sx, sy = self._world_to_screen(wp.x, wp.y, cx, cy, scale)
            life_ratio = 1.0 - (wp.age / wp.max_age)
            # Wake paling kuat di permukaan (tilt dangkal)
            tilt_att = max(0.25, 1.0 - abs(self.tilt_angle) / 35.0)
            alpha = int(95 * (life_ratio ** 1.4) * tilt_att * (self.gain / 80.0))
            if alpha <= 4:
                continue

            r_px = max(2.0, wp.spread / scale)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(45, 195, 175, min(140, alpha)))
            painter.drawEllipse(QPointF(sx, sy), r_px, r_px)

            # Bintik gelembung acak di dalam pusaran wake
            painter.setBrush(QColor(140, 245, 225, min(180, int(alpha * 1.3))))
            for _ in range(3):
                ox = rng_gen.uniform(-r_px, r_px)
                oy = rng_gen.uniform(-r_px, r_px)
                painter.drawEllipse(QPointF(sx + ox, sy + oy), 1.1, 1.1)

    def _draw_trawl_gear(self, painter: QPainter, cx: float, cy: float, scale: float):
        """Menggambar gema akustik Trawl Doors, lengkungan mulut jaring, kantong codend, & overlay."""
        if not self.trawl_deployed or self.warp_length > self.max_range:
            return

        trawl_rad = math.radians(self.trawl_bearing_world)
        # Posisi tengah mulut jaring di dunia nyata
        mouth_wx = self.vessel_x + self.warp_length * math.sin(trawl_rad)
        mouth_wy = self.vessel_y + self.warp_length * math.cos(trawl_rad)

        # Vektor tegak lurus arah trawl (untuk port & starboard trawl doors)
        perp_rad = trawl_rad + math.pi / 2.0
        half_spread = self.door_spread * 0.5

        port_door_w = (mouth_wx - half_spread * math.sin(perp_rad), mouth_wy - half_spread * math.cos(perp_rad))
        stbd_door_w = (mouth_wx + half_spread * math.sin(perp_rad), mouth_wy + half_spread * math.cos(perp_rad))

        # Titik puncak lengkungan headrope/groundrope (sedikit lebih jauh di belakang doors)
        bosom_dist = self.warp_length + self.door_spread * 0.35
        bosom_wx = self.vessel_x + bosom_dist * math.sin(trawl_rad)
        bosom_wy = self.vessel_y + bosom_dist * math.cos(trawl_rad)

        # Titik kantong ujung (Codend)
        codend_dist = bosom_dist + self.door_spread * 0.85
        codend_wx = self.vessel_x + codend_dist * math.sin(trawl_rad)
        codend_wy = self.vessel_y + codend_dist * math.cos(trawl_rad)

        p_port = QPointF(*self._world_to_screen(*port_door_w, cx, cy, scale))
        p_stbd = QPointF(*self._world_to_screen(*stbd_door_w, cx, cy, scale))
        p_bosom = QPointF(*self._world_to_screen(bosom_wx, bosom_wy, cx, cy, scale))
        p_codend = QPointF(*self._world_to_screen(codend_wx, codend_wy, cx, cy, scale))
        p_mouth_center = QPointF(*self._world_to_screen(mouth_wx, mouth_wy, cx, cy, scale))

        # 1. Garis Bantu Navigasi / Trawl Vector Overlay (tidak tergantung sapuan beam)
        if self.show_trawl_overlay:
            painter.setPen(QPen(QColor(0, 212, 255, 75), 1.0, Qt.DashDotLine))
            painter.drawLine(QPointF(cx, cy), p_port)
            painter.drawLine(QPointF(cx, cy), p_stbd)
            painter.drawLine(QPointF(cx, cy), p_mouth_center)

        if self.trawl_alpha <= 0.03:
            return

        alpha = int(255 * self.trawl_alpha)

        # 2. Badan Jaring Samar (V-cone menuju Codend)
        net_poly = QPolygonF([p_port, p_bosom, p_stbd, p_codend])
        painter.setPen(QPen(QColor(40, 210, 120, int(alpha * 0.35)), 1.0, Qt.DotLine))
        painter.setBrush(QColor(25, 180, 100, int(alpha * 0.16)))
        painter.drawPolygon(net_poly)

        # 3. Lengkungan Mulut Jaring (Headrope & Groundrope Echo Arc)
        # Gunakan kurva Bezier kuadratik melalui p_port -> kontrol -> p_stbd
        ctrl_x = 2 * p_bosom.x() - 0.5 * (p_port.x() + p_stbd.x())
        ctrl_y = 2 * p_bosom.y() - 0.5 * (p_port.y() + p_stbd.y())

        arc_path = QPainterPath()
        arc_path.moveTo(p_port)
        arc_path.quadTo(QPointF(ctrl_x, ctrl_y), p_stbd)

        # Lapisan gema kuning-oranye pada bibir mulut jaring
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 200, 20, int(alpha * 0.75)), 3.2))
        painter.drawPath(arc_path)
        painter.setPen(QPen(QColor(255, 90, 30, int(alpha * 0.85)), 1.4))
        painter.drawPath(arc_path)

        # 4. Gema Codend (kantong ujung trawl)
        codend_grad = QRadialGradient(p_codend, 9.0)
        codend_grad.setColorAt(0.0, QColor(255, 160, 20, int(alpha * 0.8)))
        codend_grad.setColorAt(1.0, QColor(40, 220, 110, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(codend_grad))
        painter.drawEllipse(p_codend, 9.0, 9.0)

        # 5. Trawl Doors (Otter Boards) - Dua titik gema merah terang sangat kuat
        for label, pt in [("PORT DOOR", p_port), ("STBD DOOR", p_stbd)]:
            door_grad = QRadialGradient(pt, 10.0)
            door_grad.setColorAt(0.0, QColor(255, 45, 25, alpha))
            door_grad.setColorAt(0.5, QColor(255, 190, 0, int(alpha * 0.85)))
            door_grad.setColorAt(1.0, QColor(40, 220, 110, 0))
            painter.setBrush(QBrush(door_grad))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(pt, 10.0, 10.0)

        # Label telemetri Trawl di layar PPI
        painter.setPen(QColor(255, 215, 120, max(120, alpha)))
        painter.setFont(QFont("Consolas", 8, QFont.Bold))
        painter.drawText(
            QPointF(p_bosom.x() + 10, p_bosom.y() + 12),
            f"TRAWL ({self.trawl_depth:.0f}m | Spr:{self.door_spread:.0f}m)"
        )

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

        # 2. Gambar Propeller Wake Clutter
        self._draw_propeller_wake(painter, cx, cy, scale)

        # 3. Gambar Jaring Trawl & Trawl Doors
        self._draw_trawl_gear(painter, cx, cy, scale)

        # 4. Gambar Kelompok Ikan (Kontur Organik Multi-Lapis)
        for fs in self.schools:
            if not fs.is_visible or fs.detected_alpha <= 0.02:
                continue

            sx, sy = self._world_to_screen(fs.x, fs.y, cx, cy, scale)
            base_r_px = max(9.0, fs.radius / scale)
            alpha = int(255 * fs.detected_alpha)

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

            rng_gen = random.Random(hash(fs.id))
            painter.setBrush(QColor(255, 245, 190, int(alpha * 0.75)))
            for _ in range(16):
                ang = rng_gen.uniform(0, math.tau)
                dist = rng_gen.uniform(0, base_r_px * 0.85)
                pt = QPointF(sx + dist * math.cos(ang), sy + dist * math.sin(ang))
                if outer_poly and outer_poly.containsPoint(pt, Qt.OddEvenFill):
                    painter.drawEllipse(pt, 1.4, 1.4)

            is_sel = (self.selected_school and self.selected_school.id == fs.id)
            if is_sel:
                sel_poly = self._build_school_polygon(fs, sx, sy, base_r_px, layer_scale=1.18)
                painter.setPen(QPen(QColor("#00f0ff"), 1.5, Qt.DashLine))
                painter.setBrush(Qt.NoBrush)
                painter.drawPolygon(sel_poly)

            offset_x = base_r_px * math.sqrt(fs.elongation) + 6
            painter.setPen(QColor(210, 245, 255, max(120, alpha)))
            painter.setFont(QFont("Consolas", 8, QFont.Bold))
            painter.drawText(QPointF(sx + offset_x, sy - 2), f"{fs.id} ({fs.depth:.0f}m)")

        # 5. Efek Sapuan Beam Omni-Sonar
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

        # 6. Cincin Jarak (Range Rings) + Indikator Kedalaman Beam pada setiap ring
        rings = 4
        painter.setFont(QFont("Consolas", 8))
        tan_tilt = math.tan(math.radians(abs(self.tilt_angle)))
        for i in range(1, rings + 1):
            r = radius_px * (i / rings)
            ring_m = self.max_range * (i / rings)
            beam_d = ring_m * tan_tilt
            painter.setPen(QPen(QColor(55, 130, 165, 110), 1, Qt.DotLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), r, r)

            painter.setPen(QColor("#7ec8e3"))
            painter.drawText(QPointF(cx + 4, cy - r + 12), f"{int(ring_m)}m (D:{beam_d:.0f}m)")

        # 7. Skala Derajat Azimuth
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

        # 8. Garis Haluan Kapal & Simbol Kapal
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

        # 9. HUD Overlay
        painter.setPen(QColor("#a8e6ff"))
        painter.setFont(QFont("Consolas", 9, QFont.Bold))
        mode_str = "HEAD-UP" if self.head_up else "NORTH-UP"
        painter.drawText(14, 22, f"MODE  : {mode_str}")
        painter.drawText(14, 38, f"HDG   : {self.vessel_heading:05.1f}°")
        painter.drawText(14, 54, f"SPD   : {self.vessel_speed * 1.94384:.1f} kt")
        painter.drawText(14, 70, f"RANGE : {int(self.max_range)} m")
        painter.drawText(14, 86, f"TILT  : {self.tilt_angle:+.1f}°")

        rng_m, brg_deg = self.mouse_range_bearing
        cursor_depth = rng_m * tan_tilt
        painter.setPen(QColor("#69d2e7"))
        painter.drawText(
            14, self.height() - 14,
            f"CURSOR -> BRG: {brg_deg:05.1f}° | RNG: {rng_m:05.1f}m | BEAM DEPTH: {cursor_depth:.1f}m"
        )


class OmniSonarWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Omni-Directional Scanning Sonar Simulator — Pelagic Trawl & Fish Tracker")
        self.resize(1160, 760)
        self._apply_dark_theme()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(12)

        self.sonar_widget = SonarDisplayWidget()
        main_layout.addWidget(self.sonar_widget, stretch=3)

        side_panel = QFrame()
        side_panel.setFixedWidth(385)
        side_panel.setObjectName("SidePanel")
        side_layout = QVBoxLayout(side_panel)
        side_layout.setSpacing(8)

        # Group 1: Kontrol Sonar & Tilt Angle
        grp_sonar = QGroupBox("KONTROL SONAR & TILT ANGLE")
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

        # Tilt Angle Slider (-30 deg hingga 0 deg)
        self.lbl_tilt = QLabel("Tilt Angle Transduser: -8.0°")
        self.lbl_tilt.setStyleSheet("color: #ffd166; font-weight: bold;")
        lay_sonar.addWidget(self.lbl_tilt)
        self.slider_tilt = QSlider(Qt.Horizontal)
        self.slider_tilt.setRange(-30, 0)
        self.slider_tilt.setValue(-8)
        self.slider_tilt.valueChanged.connect(self._on_tilt_changed)
        lay_sonar.addWidget(self.slider_tilt)

        self.lbl_gain = QLabel("Receiver Gain: 80%")
        lay_sonar.addWidget(self.lbl_gain)
        self.slider_gain = QSlider(Qt.Horizontal)
        self.slider_gain.setRange(20, 100)
        self.slider_gain.setValue(80)
        self.slider_gain.valueChanged.connect(self._on_gain_changed)
        lay_sonar.addWidget(self.slider_gain)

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

        # Group 2: Kontrol Trawl Gear
        grp_trawl = QGroupBox("PARAMETER JARING TRAWL (BURITAN)")
        lay_trawl = QVBoxLayout(grp_trawl)

        row_chk = QHBoxLayout()
        self.chk_trawl = QCheckBox("Trawl Deployed")
        self.chk_trawl.setChecked(True)
        self.chk_trawl.toggled.connect(self._on_trawl_toggled)
        self.chk_overlay = QCheckBox("Trawl Vector Overlay")
        self.chk_overlay.setChecked(True)
        self.chk_overlay.toggled.connect(self._on_overlay_toggled)
        row_chk.addWidget(self.chk_trawl)
        row_chk.addWidget(self.chk_overlay)
        lay_trawl.addLayout(row_chk)

        self.lbl_warp = QLabel("Jarak Trawl (Warp Horz): 220 m")
        lay_trawl.addWidget(self.lbl_warp)
        self.slider_warp = QSlider(Qt.Horizontal)
        self.slider_warp.setRange(80, 450)
        self.slider_warp.setValue(220)
        self.slider_warp.valueChanged.connect(self._on_warp_changed)
        lay_trawl.addWidget(self.slider_warp)

        self.lbl_spread = QLabel("Bukaan Pintu (Door Spread): 75 m")
        lay_trawl.addWidget(self.lbl_spread)
        self.slider_spread = QSlider(Qt.Horizontal)
        self.slider_spread.setRange(30, 140)
        self.slider_spread.setValue(75)
        self.slider_spread.valueChanged.connect(self._on_spread_changed)
        lay_trawl.addWidget(self.slider_spread)

        self.lbl_tdepth = QLabel("Kedalaman Mulut Jaring: 32 m")
        lay_trawl.addWidget(self.lbl_tdepth)
        self.slider_tdepth = QSlider(Qt.Horizontal)
        self.slider_tdepth.setRange(10, 120)
        self.slider_tdepth.setValue(32)
        self.slider_tdepth.valueChanged.connect(self._on_tdepth_changed)
        lay_trawl.addWidget(self.slider_tdepth)

        side_layout.addWidget(grp_trawl)

        # Group 3: Detail Target Terpilih
        grp_sel = QGroupBox("TARGET KELOMPOK IKAN TERPILIH")
        lay_sel = QVBoxLayout(grp_sel)
        self.lbl_selected_info = QLabel("Klik target ikan di layar sonar untuk detail.")
        self.lbl_selected_info.setWordWrap(True)
        self.lbl_selected_info.setStyleSheet("color: #7ef9ff; font-family: Consolas;")
        lay_sel.addWidget(self.lbl_selected_info)
        side_layout.addWidget(grp_sel)

        # Group 4: Tabel Posisi Kelompok Ikan
        grp_table = QGroupBox("DAFTAR POSISI KELOMPOK IKAN (LIVE)")
        lay_table = QVBoxLayout(grp_table)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID", "BRG (°)", "RNG (m)", "DEPTH", "BEAM"])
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
                margin-top: 8px;
                padding-top: 10px;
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
                padding: 4px 8px;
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
        self.sonar_widget.max_range = [250.0, 500.0, 1000.0, 1500.0][idx]

    def _on_mode_changed(self, idx: int):
        self.sonar_widget.head_up = (idx == 0)

    def _on_tilt_changed(self, val: int):
        self.sonar_widget.tilt_angle = float(val)
        self.lbl_tilt.setText(f"Tilt Angle Transduser: {val:+d}.0°")

    def _on_gain_changed(self, val: int):
        self.sonar_widget.gain = val
        self.lbl_gain.setText(f"Receiver Gain: {val}%")

    def _on_hdg_changed(self, val: int):
        self.sonar_widget.vessel_heading = float(val)
        self.lbl_hdg.setText(f"Haluan Kapal (Heading): {val:03d}°")

    def _on_trawl_toggled(self, checked: bool):
        self.sonar_widget.trawl_deployed = checked

    def _on_overlay_toggled(self, checked: bool):
        self.sonar_widget.show_trawl_overlay = checked

    def _on_warp_changed(self, val: int):
        self.sonar_widget.warp_length = float(val)
        self.lbl_warp.setText(f"Jarak Trawl (Warp Horz): {val} m")

    def _on_spread_changed(self, val: int):
        self.sonar_widget.door_spread = float(val)
        self.lbl_spread.setText(f"Bukaan Pintu (Door Spread): {val} m")

    def _on_tdepth_changed(self, val: int):
        self.sonar_widget.trawl_depth = float(val)
        self.lbl_tdepth.setText(f"Kedalaman Mulut Jaring: {val} m")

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
            if fs.is_visible and fs.in_beam_slice:
                status_color = QColor("#8ef5b5")
                beam_str = "HIT"
            elif fs.is_visible:
                status_color = QColor("#f4a261")
                beam_str = "MISS"
            else:
                status_color = QColor("#6c7a89")
                beam_str = "OUT"

            items = [
                QTableWidgetItem(fs.id),
                QTableWidgetItem(f"{fs.last_bearing:05.1f}°"),
                QTableWidgetItem(f"{fs.last_range:05.1f}"),
                QTableWidgetItem(f"{fs.depth:.0f}m"),
                QTableWidgetItem(beam_str),
            ]
            for col, item in enumerate(items):
                item.setForeground(status_color)
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)

        sel = self.sonar_widget.selected_school
        if sel:
            spd_kt = math.hypot(sel.vx, sel.vy) * 1.94384
            course = (math.degrees(math.atan2(sel.vx, sel.vy)) + 360.0) % 360.0
            opt_tilt = -math.degrees(math.atan2(sel.depth, max(1.0, sel.last_range)))
            est_biomass = (math.pi * (sel.radius ** 2) * 12.0) * sel.density * 0.45 / 1000.0
            self.lbl_selected_info.setText(
                f"ID Target   : {sel.id} ({'TERDETEKSI BEAM' if sel.in_beam_slice else f'ATUR TILT ~{opt_tilt:.1f}°'})\n"
                f"Posisi Rel  : Bearing {sel.last_bearing:05.1f}° | Jarak {sel.last_range:05.1f} m\n"
                f"Kedalaman   : {sel.depth:.1f} m | Ideal Tilt: {opt_tilt:+.1f}°\n"
                f"Gerak Ikan  : Haluan {course:05.1f}° | Kecepatan {spd_kt:.1f} kt\n"
                f"Estimasi    : Kepadatan {int(sel.density * 100)}% (~{est_biomass:.1f} Ton)"
            )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = OmniSonarWindow()
    window.show()
    sys.exit(app.exec())