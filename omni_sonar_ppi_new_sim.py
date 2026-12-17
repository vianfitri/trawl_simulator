import sys
import math
import random
import numpy as np
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, QTimer, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QImage,
    QPolygonF, QPainterPath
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
    depth: float      # Kedalaman ikan (meter)
    radius: float     # Radius rata-rata gerombolan (meter)
    density: float    # Kepadatan akustik (0.4 - 1.0)
    vx: float         # Kecepatan X (m/s)
    vy: float         # Kecepatan Y (m/s)
    elongation: float = 1.6
    morph_phase: float = 0.0
    harmonics: List[Tuple[int, float, float]] = field(default_factory=list)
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


def build_simrad_acoustic_lut() -> np.ndarray:
    """
    Lookup Table (LUT) 256 warna BGRA bergaya Simrad SU90 / Fishfinder:
    0       : Hitam gelap (air bersih / tanpa gema)
    1..55   : Biru tua -> Biru cerah (reverberation / gema sangat lemah)
    56..115 : Cyan / Hijau kebiruan (lapisan tipis / plankton)
    116..175: Kuning cerah -> Oranye (gerombolan ikan sedang)
    176..255: Merah terang -> Merah marun/bata tua (inti gerombolan padat / seabed)
    """
    stops = [
        (0,   (10, 7, 6, 255)),       # Hitam gelap
        (35,  (95, 18, 8, 255)),      # Biru tua
        (75,  (195, 75, 12, 255)),    # Biru cerah
        (115, (165, 175, 20, 255)),   # Cyan-hijau
        (155, (25, 210, 235, 255)),   # Kuning cerah
        (195, (18, 115, 245, 255)),   # Oranye terang
        (230, (25, 28, 245, 255)),    # Merah terang
        (255, (45, 14, 155, 255)),    # Merah marun / bata tua
    ]
    lut = np.zeros((256, 4), dtype=np.uint8)
    for i in range(len(stops) - 1):
        idx0, c0 = stops[i]
        idx1, c1 = stops[i + 1]
        span = max(1, idx1 - idx0)
        for k in range(span + 1):
            t = k / span
            for ch in range(4):
                lut[idx0 + k, ch] = int(c0[ch] * (1.0 - t) + c1[ch] * t)
    return lut


class EchogramFishfinderWidget(QWidget):
    """
    Panel Echogram Fishfinder bergulir (scrolling) tanpa garis sweep.
    Kolom paling kanan selalu berisi ping terbaru, bergeser ke kiri seiring waktu.
    """
    def __init__(self, lut_bgra: np.ndarray, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 280)
        self.setMouseTracking(True)
        self.lut_bgra = lut_bgra

        self.history_cols = 340
        self.depth_bins = 220
        self.echo_history = np.zeros((self.depth_bins, self.history_cols), dtype=np.float32)

        self.detection_range = 120.0
        self.show_seabed = False
        self.mouse_depth_m = 0.0

    def set_detection_range(self, rng_m: float):
        if abs(self.detection_range - rng_m) > 1e-3:
            self.detection_range = max(15.0, float(rng_m))
            self.echo_history.fill(0.0)
            self.update()

    def set_show_seabed(self, enabled: bool):
        self.show_seabed = bool(enabled)
        self.update()

    def push_column(self, col_data: np.ndarray):
        if col_data.shape[0] != self.depth_bins:
            col_data = np.interp(
                np.linspace(0.0, 1.0, self.depth_bins),
                np.linspace(0.0, 1.0, col_data.shape[0]),
                col_data
            ).astype(np.float32)
        self.echo_history[:, :-1] = self.echo_history[:, 1:]
        self.echo_history[:, -1] = np.clip(col_data, 0.0, 1.0)

    def _plot_rect(self) -> Tuple[int, int, int, int]:
        ml, mr, mt, mb = 14, 58, 36, 26
        return ml, mt, max(50, self.width() - ml - mr), max(50, self.height() - mt - mb)

    def mouseMoveEvent(self, event):
        ml, mt, pw, ph = self._plot_rect()
        sy = event.position().y()
        if mt <= sy <= mt + ph:
            self.mouse_depth_m = ((sy - mt) / ph) * self.detection_range
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#06080d"))

        ml, mt, pw, ph = self._plot_rect()

        idx_map = np.clip((self.echo_history * 255.0).astype(np.uint8), 0, 255)
        bgra_img = self.lut_bgra[idx_map]
        qimg = QImage(
            bgra_img.data,
            self.history_cols,
            self.depth_bins,
            self.history_cols * 4,
            QImage.Format_ARGB32
        ).copy()

        painter.drawImage(
            ml, mt,
            qimg.scaled(pw, ph, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        )

        painter.setFont(QFont("Consolas", 8))
        divisions = 4
        for i in range(divisions + 1):
            frac = i / divisions
            y = mt + int(frac * ph)
            val_m = frac * self.detection_range
            if 0 < i < divisions:
                painter.setPen(QPen(QColor(226, 232, 240, 55), 1, Qt.DotLine))
                painter.drawLine(ml, y, ml + pw, y)
            painter.setPen(QColor("#e2e8f0"))
            painter.drawText(ml + pw + 6, y + 4, f"{val_m:.0f}m")

        painter.setPen(QPen(QColor("#334155"), 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(ml, mt, pw, ph)

        painter.setPen(QColor("#38bdf8"))
        painter.setFont(QFont("Consolas", 9, QFont.Bold))
        seabed_lbl = "SEABED: ON" if self.show_seabed else "SEABED: OFF"
        painter.drawText(
            ml, 20,
            f"ECHOGRAM FISHFINDER  |  DETECTION: {self.detection_range:.0f}m  |  {seabed_lbl}"
        )

        painter.setPen(QColor("#94a3b8"))
        painter.setFont(QFont("Consolas", 8))
        painter.drawText(
            ml, self.height() - 8,
            f"DEPTH CURSOR: {self.mouse_depth_m:05.1f}m    |    <<< OLDER        LIVE PING >>>"
        )


class PPIRadialRingWidget(QWidget):
    """
    Layar PPI Omni Sonar dengan propagasi gema mengembang dari CENTER ke LUAR
    (tanpa garis sapuan berputar seperti radar).
    """
    def __init__(self, echogram_widget: Optional[EchogramFishfinderWidget] = None, parent=None):
        super().__init__(parent)
        self.setMinimumSize(560, 560)
        self.setMouseTracking(True)
        self.echogram = echogram_widget

        self.num_angles = 360
        self.num_bins = 240
        self.echo_grid = np.zeros((self.num_angles, self.num_bins), dtype=np.float32)
        self._pending_ping_grid = np.zeros((self.num_angles, self.num_bins), dtype=np.float32)

        # Progress propagasi ring gema dari tengah (0.0) ke tepi luar (1.0)
        self.ping_progress = 1.0
        self.ring_speed = 1.15         # Siklus ring per detik (bisa diatur)
        self.show_wavefront_ring = True

        self.show_afterglow = True

        self.lut_bgra = build_simrad_acoustic_lut()
        if self.echogram is not None:
            self.echogram.lut_bgra = self.lut_bgra

        self.tex_size = 520
        self._init_polar_raster_map()

        # Parameter Kapal & Batimetri
        self.vessel_x = 0.0
        self.vessel_y = 0.0
        self.vessel_heading = 35.0
        self.vessel_speed = 2.6
        self.sea_depth = 85.0
        self.seabed_slope_deg = 5.5
        self.slope_azimuth_deg = 55.0

        # Parameter Sonar
        self.max_range = 500.0
        self.gain = 82
        self.clutter_filter = 30
        self.tilt_angle = -11.0
        self.vertical_beamwidth = 11.0
        self.head_up = True
        self.is_running = True
        self.sim_time = 0.0
        self.distance_traveled = 0.0

        self.schools: List[FishSchool] = []
        self.selected_school: Optional[FishSchool] = None
        self.mouse_range_bearing = (0.0, 0.0)
        self._init_default_schools()

        self.dt = 0.033
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_simulation)
        self.timer.start(int(self.dt * 1000))

    def _init_polar_raster_map(self):
        half = self.tex_size / 2.0
        y_idx, x_idx = np.indices((self.tex_size, self.tex_size), dtype=np.float32)
        dx = x_idx - half
        dy = half - y_idx

        r_norm = np.hypot(dx, dy) / half
        self.valid_mask = r_norm <= 1.0

        angles_deg = (np.degrees(np.arctan2(dx, dy)) + 360.0) % 360.0
        self.angle_map = np.clip(angles_deg.astype(np.int32), 0, self.num_angles - 1)
        self.bin_map = np.clip((r_norm * (self.num_bins - 1)).astype(np.int32), 0, self.num_bins - 1)

    def _init_default_schools(self):
        self.schools = [
            FishSchool("FS-01", 135.0, 205.0, 42.0, 34.0, 0.94, -0.5, -0.4, elongation=1.9, morph_phase=0.4),
            FishSchool("FS-02", -210.0, 145.0, 52.0, 48.0, 0.88, 0.7, -0.3, elongation=2.3, morph_phase=1.8),
            FishSchool("FS-03", 75.0, -280.0, 58.0, 26.0, 0.82, -0.4, 0.6, elongation=1.4, morph_phase=3.1),
            FishSchool("FS-04", -115.0, -175.0, 44.0, 42.0, 0.96, 0.3, 0.5, elongation=2.1, morph_phase=4.5),
            FishSchool("FS-05", 295.0, -85.0, 56.0, 30.0, 0.75, -0.6, 0.2, elongation=1.7, morph_phase=2.2),
        ]
        self.echo_grid.fill(0.0)
        self._pending_ping_grid.fill(0.0)
        self.ping_progress = 1.0

    def _compute_tilt_response(self, horizontal_range: float, target_depth: float) -> float:
        if horizontal_range < 5.0:
            return 0.25
        target_elev_deg = -math.degrees(math.atan2(target_depth, horizontal_range))
        angle_diff = abs(target_elev_deg - self.tilt_angle)
        half_bw = self.vertical_beamwidth * 0.5
        if angle_diff <= half_bw:
            return 1.0
        elif angle_diff <= half_bw * 1.9:
            return max(0.0, 1.0 - (angle_diff - half_bw) / (half_bw * 0.9))
        return 0.0

    def _seabed_depth_array(self, wx_arr: np.ndarray, wy_arr: np.ndarray) -> np.ndarray:
        dx = wx_arr - self.vessel_x
        dy = wy_arr - self.vessel_y
        slope_rad = math.radians(self.slope_azimuth_deg)
        upslope_dist = dx * math.sin(slope_rad) + dy * math.cos(slope_rad)
        slope_change = upslope_dist * math.tan(math.radians(self.seabed_slope_deg))

        undulation = (
            7.5 * np.sin(wx_arr * 0.0042 + wy_arr * 0.0031) +
            4.2 * np.cos(wx_arr * 0.0085 - wy_arr * 0.0068) +
            2.4 * np.sin(wx_arr * 0.017 + wy_arr * 0.015)
        )
        return np.maximum(14.0, self.sea_depth - slope_change + undulation)

    def spawn_school_at_screen(self, sx: float, sy: float):
        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius_px = min(cx, cy) - 42.0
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

        local_bottom = float(self._seabed_depth_array(np.array([wx]), np.array([wy]))[0])
        beam_center_depth = min(
            local_bottom - 6.0,
            max(10.0, dist_m * math.tan(math.radians(abs(self.tilt_angle))))
        )
        idx = len(self.schools) + 1
        new_school = FishSchool(
            id=f"FS-{idx:02d}",
            x=wx,
            y=wy,
            depth=round(beam_center_depth, 1),
            radius=round(random.uniform(22.0, 50.0), 1),
            density=round(random.uniform(0.78, 0.98), 2),
            vx=round(random.uniform(-0.8, 0.8), 2),
            vy=round(random.uniform(-0.8, 0.8), 2),
            elongation=round(random.uniform(1.3, 2.3), 2),
            morph_phase=random.uniform(0, math.tau),
        )
        self.schools.append(new_school)
        self.selected_school = new_school

    def _compute_full_ping_grid(self) -> np.ndarray:
        """Menghitung seluruh grid gema (360 sudut x num_bins jarak) untuk 1 siklus ping."""
        grid = np.zeros((self.num_angles, self.num_bins), dtype=np.float32)
        ranges = np.linspace(2.0, self.max_range, self.num_bins, dtype=np.float32)
        gain_mult = (self.gain / 75.0) ** 1.15
        clutter_thresh = (self.clutter_filter / 100.0) * 0.32

        for disp_deg in range(self.num_angles):
            speckle = np.random.rayleigh(scale=0.095, size=self.num_bins).astype(np.float32)
            tvg = 0.85 + 0.30 * (ranges / self.max_range)
            ray = speckle * tvg * gain_mult

            world_deg = (disp_deg + self.vessel_heading) % 360.0 if self.head_up else float(disp_deg)
            world_rad = math.radians(world_deg)
            sin_w = math.sin(world_rad)
            cos_w = math.cos(world_rad)

            wx_arr = self.vessel_x + ranges * sin_w
            wy_arr = self.vessel_y + ranges * cos_w

            if self.tilt_angle < -0.5:
                local_depths = self._seabed_depth_array(wx_arr, wy_arr)
                elev_angles = -np.degrees(np.arctan2(local_depths, ranges))
                half_bw = self.vertical_beamwidth * 0.55
                lower_beam_edge = self.tilt_angle - half_bw

                seabed_mask = elev_angles >= lower_beam_edge
                if np.any(seabed_mask):
                    elev_hit = elev_angles[seabed_mask]
                    r_hit = ranges[seabed_mask]
                    delta_from_center = elev_hit - self.tilt_angle

                    main_lobe = np.exp(-0.5 * (delta_from_center / (half_bw * 0.65)) ** 2)
                    tail_decay = np.where(
                        delta_from_center > 0.0,
                        np.exp(-delta_from_center * 0.055) * (1.0 - 0.18 * (r_hit / self.max_range)),
                        0.0
                    )
                    envelope = np.maximum(main_lobe, 0.78 * tail_decay)
                    n_hit = np.count_nonzero(seabed_mask)
                    bottom_texture = np.random.uniform(0.78, 1.16, size=n_hit).astype(np.float32)
                    seabed_echo = (0.32 + 0.64 * envelope) * bottom_texture * gain_mult
                    ray[seabed_mask] = np.maximum(ray[seabed_mask], seabed_echo)

            for fs in self.schools:
                if not fs.is_visible or not fs.in_beam_slice:
                    continue
                dx = fs.x - self.vessel_x
                dy = fs.y - self.vessel_y
                along = dx * sin_w + dy * cos_w
                max_r = fs.radius * fs.elongation * 1.35
                if abs(along - fs.last_range) > max_r:
                    continue

                perp = abs(dx * cos_w - dy * sin_w)
                if perp <= max_r:
                    swim_rad = math.atan2(fs.vx, fs.vy)
                    rel_angle = world_rad - swim_rad
                    harm = 1.0 + sum(
                        amp * math.sin(f * rel_angle + fs.morph_phase + ph)
                        for f, amp, ph in fs.harmonics
                    )
                    eff_radius = fs.radius * harm * (1.0 + 0.08 * math.sin(fs.morph_phase))

                    r_start = max(2.0, along - eff_radius * fs.elongation)
                    r_end = min(self.max_range, along + eff_radius * fs.elongation)
                    b_start = int((r_start / self.max_range) * (self.num_bins - 1))
                    b_end = int((r_end / self.max_range) * (self.num_bins - 1))

                    tilt_resp = self._compute_tilt_response(fs.last_range, fs.depth)
                    for b in range(b_start, b_end + 1):
                        r_bin = ranges[b]
                        px = self.vessel_x + r_bin * sin_w - fs.x
                        py = self.vessel_y + r_bin * cos_w - fs.y

                        cos_s, sin_s = math.cos(-swim_rad), math.sin(-swim_rad)
                        ly = (px * sin_s + py * cos_s) / fs.elongation
                        lx = (px * cos_s - py * sin_s) * math.sqrt(fs.elongation)

                        norm_dist = math.hypot(lx, ly) / max(1.0, eff_radius)
                        if norm_dist <= 1.0:
                            core_profile = (1.0 - norm_dist ** 1.7)
                            fish_speckle = random.uniform(0.84, 1.18)
                            echo_val = fs.density * core_profile * tilt_resp * gain_mult * fish_speckle
                            ray[b] = max(ray[b], echo_val)

            grid[disp_deg, :] = np.clip(ray - clutter_thresh, 0.0, 1.0)

        return grid

    def _step_radial_ring_propagation(self):
        """
        Memperbarui `echo_grid` secara radial dari center (bin 0) ke tepi luar (bin num_bins - 1)
        seperti gelombang ping / ring gema yang mengembang keluar.
        """
        prev_prog = self.ping_progress
        self.ping_progress += self.ring_speed * self.dt

        # Mulai siklus ring gema baru dari tengah saat siklus sebelumnya selesai
        if prev_prog >= 1.0 and self.ping_progress >= 1.0:
            self.ping_progress = 0.0
            prev_prog = 0.0
            self._pending_ping_grid = self._compute_full_ping_grid()
            # Peluruhan halus gema lama agar ring baru terlihat jelas muncul dari tengah
            if self.show_afterglow:
                self.echo_grid *= 0.72
            else:
                self.echo_grid.fill(0.0)

        b_start = max(0, min(self.num_bins, int(prev_prog * self.num_bins)))
        b_end = max(0, min(self.num_bins, int(min(1.0, self.ping_progress) * self.num_bins)))

        if b_end > b_start:
            if self.show_afterglow:
                self.echo_grid[:, b_start:b_end] = np.maximum(
                    self.echo_grid[:, b_start:b_end] * 0.35,
                    self._pending_ping_grid[:, b_start:b_end]
                )
            else:
                self.echo_grid[:, b_start:b_end] = self._pending_ping_grid[:, b_start:b_end]

    def _update_echogram_column(self):
        """Mengupdate 1 kolom vertikal Echogram Fishfinder secara bergulir tanpa sweep."""
        if self.echogram is None:
            return

        det_range = self.echogram.detection_range
        n_bins = self.echogram.depth_bins
        depths = np.linspace(0.5, det_range, n_bins, dtype=np.float32)

        gain_mult = (self.gain / 75.0) ** 1.15
        clutter_thresh = (self.clutter_filter / 100.0) * 0.28

        col = np.random.rayleigh(scale=0.055, size=n_bins).astype(np.float32) * gain_mult

        for fs in self.schools:
            dx = fs.x - self.vessel_x
            dy = fs.y - self.vessel_y
            rng = math.hypot(dx, dy)
            if rng > det_range * 1.4:
                continue

            vert_span = max(4.0, fs.radius * 0.35)
            proximity_weight = max(0.2, 1.0 - (rng / (det_range * 1.4)))

            diff = np.abs(depths - fs.depth)
            mask = diff <= vert_span * 1.5
            if np.any(mask):
                profile = np.exp(-0.5 * (diff[mask] / (vert_span * 0.55)) ** 2)
                texture = np.random.uniform(0.82, 1.18, size=np.count_nonzero(mask)).astype(np.float32)
                val = fs.density * profile * texture * gain_mult * proximity_weight * 1.1
                col[mask] = np.maximum(col[mask], val)

        if self.echogram.show_seabed:
            local_bottom = float(self._seabed_depth_array(
                np.array([self.vessel_x]), np.array([self.vessel_y])
            )[0])
            if local_bottom <= det_range:
                below_mask = depths >= (local_bottom - 1.2)
                if np.any(below_mask):
                    dz = depths[below_mask] - local_bottom
                    env = np.where(dz < 0.0, np.exp(-0.5 * (dz / 0.8) ** 2), np.exp(-dz * 0.14))
                    tex = np.random.uniform(0.82, 1.18, size=np.count_nonzero(below_mask)).astype(np.float32)
                    col[below_mask] = np.maximum(col[below_mask], (0.35 + 0.65 * env) * tex * gain_mult)

        col = np.clip(col - clutter_thresh, 0.0, 1.0)
        self.echogram.push_column(col)
        self.echogram.update()

    def update_simulation(self):
        if not self.is_running:
            self.update()
            return

        self.sim_time += self.dt
        ds = self.vessel_speed * self.dt
        self.distance_traveled += ds

        hdg_rad = math.radians(self.vessel_heading)
        self.vessel_x += ds * math.sin(hdg_rad)
        self.vessel_y += ds * math.cos(hdg_rad)

        for fs in self.schools:
            fs.x += fs.vx * self.dt
            fs.y += fs.vy * self.dt
            fs.morph_phase += self.dt * 0.85

            dx = fs.x - self.vessel_x
            dy = fs.y - self.vessel_y
            rng = math.hypot(dx, dy)
            fs.last_range = rng
            fs.last_bearing = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
            fs.is_visible = rng <= self.max_range
            fs.in_beam_slice = self._compute_tilt_response(rng, fs.depth) > 0.25

        # Update ring gema PPI dari center ke luar
        self._step_radial_ring_propagation()

        # Update echogram bergulir (tanpa sweep)
        self._update_echogram_column()

        self.update()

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
        radius_px = min(cx, cy) - 42.0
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
        radius_px = min(cx, cy) - 42.0
        scale = self.max_range / radius_px

        for fs in self.schools:
            if not fs.is_visible:
                continue
            sx, sy = self._world_to_screen(fs.x, fs.y, cx, cy, scale)
            r_px = max(14.0, (fs.radius * fs.elongation) / scale)
            if math.hypot(px - sx, py - sy) <= r_px:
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

    def _render_acoustic_ppi_image(self) -> QImage:
        indices = np.clip((self.echo_grid[self.angle_map, self.bin_map] * 255.0).astype(np.uint8), 0, 255)
        rgba_img = self.lut_bgra[indices]
        rgba_img[~self.valid_mask, 3] = 0
        return QImage(rgba_img.data, self.tex_size, self.tex_size, self.tex_size * 4, QImage.Format_ARGB32).copy()

    def _draw_color_scale_bar(self, painter: QPainter):
        bar_w = 13
        bar_h = 160
        x0 = self.width() - 32
        y0 = 22

        painter.setFont(QFont("Consolas", 7, QFont.Bold))
        painter.setPen(QColor("#d9a79c"))
        painter.drawText(x0 - 10, y0 - 6, "dB")

        for i in range(bar_h):
            ratio = 1.0 - (i / bar_h)
            idx = int(ratio * 255)
            b, g, r, _ = self.lut_bgra[idx]
            painter.setPen(QColor(int(r), int(g), int(b)))
            painter.drawLine(x0, y0 + i, x0 + bar_w, y0 + i)

        painter.setPen(QPen(QColor("#475569"), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(x0, y0, bar_w, bar_h)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#0d0807"))

        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius_px = min(cx, cy) - 42.0
        if radius_px <= 20:
            return
        scale = self.max_range / radius_px

        # 1. Raster PPI (ring gema mengembang dari center ke luar)
        ppi_img = self._render_acoustic_ppi_image()
        painter.drawImage(
            cx - radius_px, cy - radius_px,
            ppi_img.scaled(int(radius_px * 2), int(radius_px * 2), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        )

        painter.setPen(QPen(QColor("#6e2620"), 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), radius_px, radius_px)

        # 2. Ring wavefront halus saat propagasi dari tengah ke luar
        painter.save()
        clip_path = QPainterPath()
        clip_path.addEllipse(QPointF(cx, cy), radius_px, radius_px)
        painter.setClipPath(clip_path)

        if self.show_wavefront_ring and 0.01 < self.ping_progress < 0.99:
            ring_r_px = radius_px * self.ping_progress
            alpha = int(130 * (1.0 - 0.5 * self.ping_progress))
            painter.setPen(QPen(QColor(255, 190, 140, alpha), 1.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), ring_r_px, ring_r_px)

        for fs in self.schools:
            if not fs.is_visible:
                continue
            sx, sy = self._world_to_screen(fs.x, fs.y, cx, cy, scale)
            is_sel = (self.selected_school and self.selected_school.id == fs.id)
            if is_sel:
                r_sel = max(14.0, (fs.radius * fs.elongation) / scale)
                painter.setPen(QPen(QColor("#00f5d4"), 1.5, Qt.DashLine))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(QPointF(sx, sy), r_sel, r_sel)

            if fs.in_beam_slice or is_sel:
                painter.setPen(QColor("#ffe5d9") if fs.in_beam_slice else QColor("#9e7670"))
                painter.setFont(QFont("Consolas", 8, QFont.Bold))
                painter.drawText(QPointF(sx + 10, sy - 4), f"{fs.id} ({fs.depth:.0f}m)")

        painter.restore()

        # 3. Cincin jarak
        rings = 4
        painter.setFont(QFont("Consolas", 8))
        tan_tilt = math.tan(math.radians(abs(self.tilt_angle)))
        for i in range(1, rings + 1):
            r = radius_px * (i / rings)
            ring_m = self.max_range * (i / rings)
            beam_d = ring_m * tan_tilt
            painter.setPen(QPen(QColor(180, 95, 80, 95), 1, Qt.DotLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), r, r)

            painter.setPen(QColor("#e09f95"))
            painter.drawText(QPointF(cx + 4, cy - r + 12), f"{int(ring_m)}m (D:{beam_d:.0f}m)")

        # 4. Skala azimuth
        for deg in range(0, 360, 15):
            disp_deg = (deg - self.vessel_heading + 360.0) % 360.0 if self.head_up else deg
            rad = math.radians(disp_deg)
            inner = radius_px - (7 if deg % 30 == 0 else 4)
            outer = radius_px
            x1, y1 = cx + inner * math.sin(rad), cy - inner * math.cos(rad)
            x2, y2 = cx + outer * math.sin(rad), cy - outer * math.cos(rad)

            painter.setPen(QPen(QColor("#b55d52") if deg % 30 == 0 else QColor("#5c2924"), 1))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            if deg % 30 == 0:
                tx = cx + (radius_px + 16) * math.sin(rad) - 10
                ty = cy - (radius_px + 16) * math.cos(rad) + 4
                lbl = "N" if deg == 0 else ("E" if deg == 90 else ("S" if deg == 180 else ("W" if deg == 270 else f"{deg:03d}")))
                painter.setPen(QColor("#ff595e") if deg == 0 else QColor("#d9a79c"))
                painter.drawText(QPointF(tx, ty), lbl)

        # 5. Simbol kapal
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(0.0 if self.head_up else self.vessel_heading)
        ship_poly = QPolygonF([
            QPointF(0, -11),
            QPointF(6, 4),
            QPointF(4, 10),
            QPointF(-4, 10),
            QPointF(-6, 4),
        ])
        painter.setBrush(QColor("#fff3b0"))
        painter.setPen(QPen(QColor("#ff595e"), 1.5))
        painter.drawPolygon(ship_poly)
        painter.restore()

        self._draw_color_scale_bar(painter)

        painter.setPen(QColor("#f5cac3"))
        painter.setFont(QFont("Consolas", 9, QFont.Bold))
        mode_str = "HEAD-UP" if self.head_up else "NORTH-UP"
        painter.drawText(12, 20, f"PPI RADIAL RING | {mode_str} | RNG: {int(self.max_range)}m | TILT: {self.tilt_angle:+.1f}°")

        rng_m, brg_deg = self.mouse_range_bearing
        painter.setPen(QColor("#f28482"))
        painter.drawText(
            12, self.height() - 10,
            f"CURSOR -> BRG: {brg_deg:05.1f}° | RNG: {rng_m:05.1f}m | DEPTH: {rng_m * tan_tilt:.1f}m"
        )


class CombinedSonarEchogramWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PPI Radial Ring Sonar + Echogram Fishfinder")
        self.resize(1460, 820)
        self._apply_dark_theme()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        self.echogram_widget = EchogramFishfinderWidget(build_simrad_acoustic_lut())
        self.ppi_widget = PPIRadialRingWidget(echogram_widget=self.echogram_widget)
        main_layout.addWidget(self.ppi_widget, stretch=3)

        center_col = QVBoxLayout()
        center_col.setSpacing(8)
        center_col.addWidget(self.echogram_widget, stretch=3)

        grp_table = QGroupBox("DAFTAR GEROMBOLAN IKAN (LIVE)")
        lay_table = QVBoxLayout(grp_table)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID", "BRG (°)", "RNG (m)", "DEPTH", "BEAM"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.cellClicked.connect(self._on_table_clicked)
        lay_table.addWidget(self.table)
        center_col.addWidget(grp_table, stretch=1)

        main_layout.addLayout(center_col, stretch=2)

        side_panel = QFrame()
        side_panel.setFixedWidth(340)
        side_panel.setObjectName("SidePanel")
        side_layout = QVBoxLayout(side_panel)
        side_layout.setSpacing(7)

        grp_echo = QGroupBox("PENGATURAN ECHOGRAM FISHFINDER")
        lay_echo = QVBoxLayout(grp_echo)

        self.lbl_echo_rng = QLabel("Jarak / Kedalaman Deteksi Echogram: 120 m")
        self.lbl_echo_rng.setStyleSheet("color: #38bdf8; font-weight: bold;")
        lay_echo.addWidget(self.lbl_echo_rng)
        self.slider_echo_rng = QSlider(Qt.Horizontal)
        self.slider_echo_rng.setRange(20, 400)
        self.slider_echo_rng.setValue(120)
        self.slider_echo_rng.valueChanged.connect(self._on_echo_rng_changed)
        lay_echo.addWidget(self.slider_echo_rng)

        self.chk_seabed = QCheckBox("Tampilkan Seabed di Echogram (Opsional)")
        self.chk_seabed.setChecked(False)
        self.chk_seabed.toggled.connect(self._on_seabed_toggled)
        lay_echo.addWidget(self.chk_seabed)

        side_layout.addWidget(grp_echo)

        grp_ppi = QGroupBox("KONTROL PPI RING & AKUSTIK")
        lay_ppi = QVBoxLayout(grp_ppi)

        self.lbl_ring_spd = QLabel("Kecepatan Ring Gema (Center -> Luar): 1.15x")
        lay_ppi.addWidget(self.lbl_ring_spd)
        self.slider_ring_spd = QSlider(Qt.Horizontal)
        self.slider_ring_spd.setRange(30, 300)  # 0.30x - 3.00x
        self.slider_ring_spd.setValue(115)
        self.slider_ring_spd.valueChanged.connect(self._on_ring_spd_changed)
        lay_ppi.addWidget(self.slider_ring_spd)

        self.chk_ring_line = QCheckBox("Tampilkan Garis Ring Wavefront")
        self.chk_ring_line.setChecked(True)
        self.chk_ring_line.toggled.connect(self._on_ring_line_toggled)
        lay_ppi.addWidget(self.chk_ring_line)

        self.chk_afterglow = QCheckBox("Efek Afterglow PPI (Jejak Ping)")
        self.chk_afterglow.setChecked(True)
        self.chk_afterglow.toggled.connect(self._on_afterglow_toggled)
        lay_ppi.addWidget(self.chk_afterglow)

        row_rng = QHBoxLayout()
        row_rng.addWidget(QLabel("Range PPI:"))
        self.combo_range = QComboBox()
        self.combo_range.addItems(["250 m", "500 m", "1000 m", "1500 m"])
        self.combo_range.setCurrentIndex(1)
        self.combo_range.currentIndexChanged.connect(self._on_range_changed)
        row_rng.addWidget(self.combo_range)
        lay_ppi.addLayout(row_rng)

        row_mode = QHBoxLayout()
        row_mode.addWidget(QLabel("Orientasi:"))
        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["Head-Up", "North-Up"])
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        row_mode.addWidget(self.combo_mode)
        lay_ppi.addLayout(row_mode)

        self.lbl_tilt = QLabel("Tilt Angle Transduser: -11.0°")
        lay_ppi.addWidget(self.lbl_tilt)
        self.slider_tilt = QSlider(Qt.Horizontal)
        self.slider_tilt.setRange(-30, 0)
        self.slider_tilt.setValue(-11)
        self.slider_tilt.valueChanged.connect(self._on_tilt_changed)
        lay_ppi.addWidget(self.slider_tilt)

        self.lbl_gain = QLabel("Receiver Gain: 82%")
        lay_ppi.addWidget(self.lbl_gain)
        self.slider_gain = QSlider(Qt.Horizontal)
        self.slider_gain.setRange(20, 100)
        self.slider_gain.setValue(82)
        self.slider_gain.valueChanged.connect(self._on_gain_changed)
        lay_ppi.addWidget(self.slider_gain)

        self.lbl_clutter = QLabel("Clutter Filter: 30%")
        lay_ppi.addWidget(self.lbl_clutter)
        self.slider_clutter = QSlider(Qt.Horizontal)
        self.slider_clutter.setRange(0, 85)
        self.slider_clutter.setValue(30)
        self.slider_clutter.valueChanged.connect(self._on_clutter_changed)
        lay_ppi.addWidget(self.slider_clutter)

        self.lbl_hdg = QLabel("Heading Kapal: 035°")
        lay_ppi.addWidget(self.lbl_hdg)
        self.slider_hdg = QSlider(Qt.Horizontal)
        self.slider_hdg.setRange(0, 359)
        self.slider_hdg.setValue(35)
        self.slider_hdg.valueChanged.connect(self._on_hdg_changed)
        lay_ppi.addWidget(self.slider_hdg)

        row_btn = QHBoxLayout()
        self.btn_toggle = QPushButton("PAUSE")
        self.btn_toggle.clicked.connect(self._on_toggle)
        self.btn_reset = QPushButton("RESET TARGET")
        self.btn_reset.clicked.connect(self._on_reset)
        row_btn.addWidget(self.btn_toggle)
        row_btn.addWidget(self.btn_reset)
        lay_ppi.addLayout(row_btn)

        side_layout.addWidget(grp_ppi)
        side_layout.addStretch()

        main_layout.addWidget(side_panel)

        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self._refresh_table)
        self.ui_timer.start(250)

    def _apply_dark_theme(self):
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #0b0f17;
                color: #e2e8f0;
                font-family: "Segoe UI", sans-serif;
                font-size: 12px;
            }
            #SidePanel {
                background-color: #111827;
                border: 1px solid #1e293b;
                border-radius: 6px;
            }
            QGroupBox {
                border: 1px solid #1e293b;
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 10px;
                font-weight: bold;
                color: #38bdf8;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QComboBox, QPushButton {
                background-color: #1e293b;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                color: #f8fafc;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #38bdf8;
            }
            QTableWidget {
                background-color: #090d16;
                gridline-color: #1e293b;
                border: 1px solid #1e293b;
                font-family: Consolas;
                font-size: 11px;
            }
            QHeaderView::section {
                background-color: #1e293b;
                color: #cbd5e1;
                border: 1px solid #334155;
                padding: 4px;
                font-weight: bold;
            }
        """)

    def _on_echo_rng_changed(self, val: int):
        self.echogram_widget.set_detection_range(float(val))
        self.lbl_echo_rng.setText(f"Jarak / Kedalaman Deteksi Echogram: {val} m")

    def _on_seabed_toggled(self, checked: bool):
        self.echogram_widget.set_show_seabed(checked)

    def _on_ring_spd_changed(self, val: int):
        spd = val / 100.0
        self.ppi_widget.ring_speed = spd
        self.lbl_ring_spd.setText(f"Kecepatan Ring Gema (Center -> Luar): {spd:.2f}x")

    def _on_ring_line_toggled(self, checked: bool):
        self.ppi_widget.show_wavefront_ring = checked

    def _on_range_changed(self, idx: int):
        self.ppi_widget.max_range = [250.0, 500.0, 1000.0, 1500.0][idx]
        self.ppi_widget.echo_grid.fill(0.0)
        self.ppi_widget.ping_progress = 1.0

    def _on_mode_changed(self, idx: int):
        self.ppi_widget.head_up = (idx == 0)
        self.ppi_widget.echo_grid.fill(0.0)
        self.ppi_widget.ping_progress = 1.0

    def _on_tilt_changed(self, val: int):
        self.ppi_widget.tilt_angle = float(val)
        self.lbl_tilt.setText(f"Tilt Angle Transduser: {val:+d}.0°")

    def _on_gain_changed(self, val: int):
        self.ppi_widget.gain = val
        self.lbl_gain.setText(f"Receiver Gain: {val}%")

    def _on_clutter_changed(self, val: int):
        self.ppi_widget.clutter_filter = val
        self.lbl_clutter.setText(f"Clutter Filter: {val}%")

    def _on_hdg_changed(self, val: int):
        self.ppi_widget.vessel_heading = float(val)
        self.lbl_hdg.setText(f"Heading Kapal: {val:03d}°")

    def _on_toggle(self):
        self.ppi_widget.is_running = not self.ppi_widget.is_running
        self.btn_toggle.setText("PAUSE" if self.ppi_widget.is_running else "RESUME")

    def _on_reset(self):
        self.ppi_widget._init_default_schools()
        self.ppi_widget.selected_school = None

    def _on_table_clicked(self, row: int, _col: int):
        if 0 <= row < len(self.ppi_widget.schools):
            self.ppi_widget.selected_school = self.ppi_widget.schools[row]

    def _on_afterglow_toggled(self, checked: bool):
        self.ppi_widget.show_afterglow = checked
        if not checked:
            self.ppi_widget.echo_grid.fill(0.0)

    def _refresh_table(self):
        schools = self.ppi_widget.schools
        self.table.setRowCount(len(schools))
        for row, fs in enumerate(schools):
            if fs.is_visible and fs.in_beam_slice:
                color = QColor("#facc15")
                beam_str = "HIT"
            elif fs.is_visible:
                color = QColor("#38bdf8")
                beam_str = "MISS"
            else:
                color = QColor("#64748b")
                beam_str = "OUT"

            items = [
                QTableWidgetItem(fs.id),
                QTableWidgetItem(f"{fs.last_bearing:05.1f}°"),
                QTableWidgetItem(f"{fs.last_range:05.1f}"),
                QTableWidgetItem(f"{fs.depth:.0f}m"),
                QTableWidgetItem(beam_str),
            ]
            for col, item in enumerate(items):
                item.setForeground(color)
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CombinedSonarEchogramWindow()
    window.show()
    sys.exit(app.exec())