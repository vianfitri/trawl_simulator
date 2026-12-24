import sys
import math
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QLinearGradient, QRadialGradient, QPainterPath
)
from PySide6.QtNetwork import QTcpSocket
from PySide6.QtWidgets import QApplication, QWidget, QHBoxLayout, QVBoxLayout
from single_code.nmea_codec import parse_nmea_sentence


class SimradTitleBarWidget(QWidget):
    """Title bar bergaya Simrad PI50/TV80 (Dark Mode) dengan data GPS, Hdg, Spd, Temp, Bottom."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(48)

        # Data Telemetri Title Bar (Default sesuai acuan gambar)
        self.lat_text = "00° 0.000"
        self.lat_hemi = "N"
        self.lon_text = "000° 0.000"
        self.lon_hemi = "E"

        self.heading = 0.0
        self.speed_kts = 0.0
        self.water_temp = 10.0
        self.bottom_depth = 19.6

    def update_nav_data(self, lat_text: str = None, lat_hemi: str = None,
                        lon_text: str = None, lon_hemi: str = None,
                        heading: float = None, speed_kts: float = None,
                        water_temp: float = None, bottom_depth: float = None):
        if lat_text is not None:
            self.lat_text = lat_text
        if lat_hemi is not None:
            self.lat_hemi = lat_hemi
        if lon_text is not None:
            self.lon_text = lon_text
        if lon_hemi is not None:
            self.lon_hemi = lon_hemi
        if heading is not None:
            self.heading = heading
        if speed_kts is not None:
            self.speed_kts = speed_kts
        if water_temp is not None:
            self.water_temp = water_temp
        if bottom_depth is not None:
            self.bottom_depth = bottom_depth
        self.update()

    def _draw_separator(self, painter: QPainter, x: float, h: int):
        painter.setPen(QPen(QColor("#233245"), 1.0))
        painter.drawLine(QPointF(x, 6), QPointF(x, h - 6))
        painter.setPen(QPen(QColor("#0a0f16"), 1.0))
        painter.drawLine(QPointF(x + 1, 6), QPointF(x + 1, h - 6))

    def _draw_metric(self, painter: QPainter, x: float, label: str, val_str: str,
                     unit: str = "", min_val_w: float = 54.0) -> float:
        """Menggambar kolom metrik (Label kecil di atas, angka biru/terang besar di bawah)."""
        # Label atas
        painter.setPen(QColor("#8ca6c2"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Normal))
        painter.drawText(QPointF(x, 14), label)

        # Nilai utama
        f_val = QFont("Segoe UI", 18, QFont.Normal)
        painter.setFont(f_val)
        painter.setPen(QColor("#69a8e3"))
        actual_w = painter.fontMetrics().horizontalAdvance(val_str)
        slot_w = max(min_val_w, actual_w)
        painter.drawText(QPointF(x, 38), val_str)

        cursor_x = x + slot_w
        if unit:
            painter.setFont(QFont("Segoe UI", 9.0, QFont.Normal))
            painter.setPen(QColor("#8ca6c2"))
            unit_w = painter.fontMetrics().horizontalAdvance(unit)
            painter.drawText(QPointF(cursor_x + 3, 37), unit)
            cursor_x += unit_w + 3

        return cursor_x

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # Latar belakang gradasi gelap metalik agar serasi dengan panel canvas (#111822)
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#1e2938"))
        bg.setColorAt(0.5, QColor("#151e2b"))
        bg.setColorAt(1.0, QColor("#0f1620"))
        painter.fillRect(0, 0, w, h, bg)

        # Garis batas bawah
        painter.setPen(QPen(QColor("#2c415c"), 1.2))
        painter.drawLine(0, h - 1, w, h - 1)

        # 1. Badge Logo "PI 50"
        badge_rect = QRectF(8, 9, 86, 30)
        painter.setPen(QPen(QColor("#435d7a"), 1.0))
        painter.setBrush(QBrush(QColor("#253447")))
        painter.drawRoundedRect(badge_rect, 4, 4)

        # Bagian kiri hitam untuk "PI"
        pi_rect = QRectF(9, 10, 42, 28)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor("#0a0e14")))
        painter.drawRoundedRect(pi_rect, 3, 3)

        painter.setPen(QColor("#e2edf8"))
        painter.setFont(QFont("Segoe UI", 13, QFont.Bold))
        painter.drawText(pi_rect, Qt.AlignCenter, "PI")

        # Bagian kanan "50"
        s50_rect = QRectF(52, 10, 40, 28)
        painter.setPen(QColor("#93c5fd"))
        painter.setFont(QFont("Segoe UI", 13, QFont.Bold))
        painter.drawText(s50_rect, Qt.AlignCenter, "50")

        # 2. Ikon Chevron Ganda (Menu Collapse/Expand)
        chev_x = 114
        painter.setPen(QPen(QColor("#8cb3d9"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for dy in (-4, 4):
            p = QPainterPath()
            p.moveTo(chev_x - 7, h * 0.5 + dy - 4)
            p.lineTo(chev_x, h * 0.5 + dy + 2)
            p.lineTo(chev_x + 7, h * 0.5 + dy - 4)
            painter.drawPath(p)

        self._draw_separator(painter, 134, h)

        # 3. Ikon Kamera (Snapshot)
        cam_rect = QRectF(146, 14, 28, 20)
        painter.setPen(QPen(QColor("#8cb3d9"), 1.3))
        painter.setBrush(QBrush(QColor("#1e2d40")))
        painter.drawRoundedRect(cam_rect, 3, 3)
        painter.drawRect(QRectF(154, 11, 12, 3))
        painter.setBrush(QBrush(QColor("#0f172a")))
        painter.drawEllipse(QPointF(160, 24), 5.0, 5.0)
        painter.setBrush(QBrush(QColor("#4ea8de")))
        painter.drawEllipse(QPointF(160, 24), 2.0, 2.0)

        self._draw_separator(painter, 188, h)

        # 4. Posisi GPS (Lat / Lon dua baris rata kanan)
        gps_right_x = 342.0
        painter.setFont(QFont("Segoe UI", 12.5, QFont.Normal))
        f_hemi = QFont("Segoe UI", 8.0, QFont.Bold)

        # Baris atas: Latitude
        painter.setPen(QColor("#69a8e3"))
        lat_w = painter.fontMetrics().horizontalAdvance(self.lat_text)
        painter.drawText(QPointF(gps_right_x - lat_w - 14, 20), self.lat_text)
        painter.setFont(f_hemi)
        painter.setPen(QColor("#9cb6d1"))
        painter.drawText(QPointF(gps_right_x - 11, 20), self.lat_hemi)

        # Baris bawah: Longitude
        painter.setFont(QFont("Segoe UI", 12.5, QFont.Normal))
        painter.setPen(QColor("#69a8e3"))
        lon_w = painter.fontMetrics().horizontalAdvance(self.lon_text)
        painter.drawText(QPointF(gps_right_x - lon_w - 14, 39), self.lon_text)
        painter.setFont(f_hemi)
        painter.setPen(QColor("#9cb6d1"))
        painter.drawText(QPointF(gps_right_x - 11, 39), self.lon_hemi)

        # 5. Metrik Hdg, Spd, Temp, Bottom
        cursor = gps_right_x + 22.0
        cursor = self._draw_metric(painter, cursor, "Hdg", f"{self.heading:.1f}", unit="°", min_val_w=48.0)
        cursor += 24.0
        cursor = self._draw_metric(painter, cursor, "Spd", f"{self.speed_kts:.1f}", unit="kts", min_val_w=42.0)
        cursor += 24.0
        cursor = self._draw_metric(painter, cursor, "Temp", f"{self.water_temp:.1f}", unit="°C", min_val_w=52.0)
        cursor += 24.0
        self._draw_metric(painter, cursor, "Bottom", f"{self.bottom_depth:.1f}", unit="m", min_val_w=54.0)

class TrawlFrontViewWidget(QWidget):
    """Panel kanan: Tampilan Front-Side Jaring Trawl, Otterboard Kiri/Kanan, dan Kedalaman (Depths)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(460, 740)

        # Data Geometri & Kedalaman (Default sesuai referensi gambar)
        self.door_spread = 24.9
        self.nominal_spread = 25.0
        self.vertical_opening = 14.8
        self.nominal_opening = 15.0
        self.phase = 0.0

        self.depth_headrope = 187.0
        self.depth_stbd_wing = 180.0
        self.depth_port_wing = 183.0
        self.depth_door = 181.0

        self.headrope_trend = 1   # 1 = naik/dangkal (panah atas), -1 = turun/dalam, 0 = stabil
        self.port_wing_trend = 1
        self.stbd_wing_trend = 0

    def update_telemetry(self, door_spread: float, vertical_opening: float, phase: float,
                         depth_headrope: float, depth_stbd_wing: float,
                         depth_port_wing: float, depth_door: float,
                         hr_trend: int, pw_trend: int, sw_trend: int):
        self.door_spread = door_spread
        self.vertical_opening = vertical_opening
        self.phase = phase
        self.depth_headrope = depth_headrope
        self.depth_stbd_wing = depth_stbd_wing
        self.depth_port_wing = depth_port_wing
        self.depth_door = depth_door
        self.headrope_trend = hr_trend
        self.port_wing_trend = pw_trend
        self.stbd_wing_trend = sw_trend
        self.update()

    def _draw_depth_readout(self, painter: QPainter, center_x: float, baseline_y: float,
                            depth_val: float, label_text: str, sub_num: str = "0",
                            trend: int = 0):
        """Menggambar readout kedalaman dengan posisi stabil (anti-jitter)."""
        int_str = f"{int(round(depth_val))}"

        f_val = QFont("Segoe UI", 24, QFont.Normal)
        f_unit = QFont("Segoe UI", 14, QFont.Normal)
        f_lbl = QFont("Segoe UI", 8.5, QFont.Normal)

        # Gunakan lebar acuan tetap ("888") agar posisi horizontal tidak bergeser saat angka berubah
        painter.setFont(f_val)
        fixed_val_w = painter.fontMetrics().horizontalAdvance("888")
        actual_val_w = painter.fontMetrics().horizontalAdvance(int_str)

        painter.setFont(f_unit)
        unit_w = painter.fontMetrics().horizontalAdvance("m")

        total_fixed_w = fixed_val_w + 3 + unit_w
        anchor_left = center_x - total_fixed_w * 0.5
        # Rata kanan angka di dalam slot tetap agar digit satuan sejajar
        num_x = anchor_left + (fixed_val_w - actual_val_w)

        # Segitiga indikator tren (posisi terkunci pada anchor_left)
        if trend != 0:
            tri_x = anchor_left - 14
            tri_y = baseline_y - 9
            tri = QPainterPath()
            if trend > 0:
                tri.moveTo(tri_x, tri_y - 6)
                tri.lineTo(tri_x + 7, tri_y + 4)
                tri.lineTo(tri_x - 7, tri_y + 4)
            else:
                tri.moveTo(tri_x, tri_y + 6)
                tri.lineTo(tri_x + 7, tri_y - 4)
                tri.lineTo(tri_x - 7, tri_y - 4)
            tri.closeSubpath()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor("#5b9bd5")))
            painter.drawPath(tri)

        # Angka Kedalaman
        painter.setPen(QColor("#5694cf"))
        painter.setFont(f_val)
        painter.drawText(QPointF(num_x, baseline_y), int_str)

        # Satuan 'm' (posisi terkunci)
        painter.setFont(f_unit)
        painter.drawText(QPointF(anchor_left + fixed_val_w + 3, baseline_y), "m")

        # Lingkaran indikator sensor (posisi terkunci)
        painter.setPen(QPen(QColor("#3d5a78"), 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(anchor_left + total_fixed_w + 10, baseline_y - 18), 3.2, 3.2)

        # Garis horizontal tipis di bawah angka
        line_w = max(96.0, total_fixed_w + 34.0)
        line_left = center_x - line_w * 0.5
        painter.setPen(QPen(QColor("#2c4663"), 1.1))
        painter.drawLine(QPointF(line_left, baseline_y + 4), QPointF(line_left + line_w, baseline_y + 4))

        # Nomor channel & label teks
        painter.setPen(QColor("#6d8eb0"))
        painter.setFont(f_lbl)
        painter.drawText(QPointF(line_left + 2, baseline_y + 16), sub_num)

        lbl_w = painter.fontMetrics().horizontalAdvance(label_text)
        painter.drawText(QPointF(center_x - lbl_w * 0.5 + 6, baseline_y + 16), label_text)

    def _draw_otterboard(self, painter: QPainter, center: QPointF, height: float,
                         is_port: bool, tilt_deg: float = 0.0):
        """Menggambar Otterboard (V-Door melengkung) kanan/kiri tampak depan."""
        painter.save()
        painter.translate(center)
        painter.rotate(tilt_deg)

        half_h = height * 0.5
        curve_dir = 1.0 if is_port else -1.0  # Melengkung ke arah luar
        bend_x = 8.0 * curve_dir
        thickness = 6.5

        # Badan utama papan trawl (V-shape melengkung)
        door_path = QPainterPath()
        door_path.moveTo(-thickness * 0.5, -half_h)
        door_path.quadTo(bend_x - thickness * 0.5, 0, -thickness * 0.5, half_h)
        door_path.lineTo(thickness * 0.5, half_h)
        door_path.quadTo(bend_x + thickness * 0.5, 0, thickness * 0.5, -half_h)
        door_path.closeSubpath()

        # Warna aksen sesuai konvensi maritim (Port = Merah/Maroon, Stbd = Hijau/Teal gelap)
        if is_port:
            c_top = QColor("#8f2d2d")
            c_bot = QColor("#4a1818")
            c_edge = QColor("#d9534f")
        else:
            c_top = QColor("#256e43")
            c_bot = QColor("#143d25")
            c_edge = QColor("#45b374")

        grad = QLinearGradient(0, -half_h, 0, half_h)
        grad.setColorAt(0.0, c_top)
        grad.setColorAt(0.5, c_edge)
        grad.setColorAt(1.0, c_bot)

        painter.setPen(QPen(QColor("#8aa4bf"), 1.0))
        painter.setBrush(QBrush(grad))
        painter.drawPath(door_path)

        # Strip biru keunguan di tengah papan (keel/shoe)
        painter.setPen(QPen(QColor("#3b6ea5"), 2.0))
        painter.drawLine(QPointF(bend_x * 0.55, -half_h * 0.6), QPointF(bend_x * 0.55, half_h * 0.6))

        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx = w * 0.5

        # 1. Background Gelap & Grid Halus (Serasi dengan panel kiri)
        painter.fillRect(0, 0, w, h, QColor("#111822"))

        painter.setPen(QPen(QColor("#1a2533"), 1.0))
        step = 40
        for x in range(int(cx % step), w, step):
            painter.drawLine(x, 0, x, h)
        for y in range(0, h, step):
            painter.drawLine(0, y, w, y)

        # Garis pemisah vertikal dengan panel Top View
        painter.setPen(QPen(QColor("#26384f"), 1.5))
        painter.drawLine(0, 0, 0, h)

        # Header Judul Kiri Atas "Depths"
        painter.setPen(QColor("#4e7ca8"))
        painter.setFont(QFont("Segoe UI", 12, QFont.Normal))
        painter.drawText(QPointF(16, 26), "Depths")

        # Label Orientasi Kecil (Looking Aft: Left = STBD, Right = PORT)
        painter.setPen(QColor("#476788"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
        painter.drawText(QPointF(16, 46), "STBD (LEFT)")
        port_lbl = "PORT (RIGHT)"
        pw_lbl = painter.fontMetrics().horizontalAdvance(port_lbl)
        painter.drawText(QPointF(w - pw_lbl - 16, 46), port_lbl)

        # 2. Kalkulasi Geometri Front View Dinamis
        sway_y = math.sin(self.phase * 0.8) * 0.8
        spread_ratio = max(0.45, min(1.45, self.door_spread / self.nominal_spread))
        open_ratio = max(0.45, min(1.45, self.vertical_opening / self.nominal_opening))

        # Kemiringan vertikal berdasarkan selisih kedalaman Stbd Wing vs Port Wing
        depth_diff = self.depth_port_wing - self.depth_stbd_wing  # Positif jika Port lebih dalam (turun)
        wing_tilt_px = max(-24.0, min(24.0, depth_diff * 3.5))

        cy_base = h * 0.56        # Titik referensi tetap untuk HUD/Telemetry
        cy = cy_base + sway_y     # Titik pusat jaring yang ikut berayun halus
        net_half_w = min(w * 0.27, 130.0 * spread_ratio)
        net_half_h = min(h * 0.22, 108.0 * open_ratio)

        # Titik sudut mulut jaring bagian depan (Kiri = STBD, Kanan = PORT)
        stbd_top = QPointF(cx - net_half_w, cy - net_half_h - wing_tilt_px * 0.5)
        port_top = QPointF(cx + net_half_w, cy - net_half_h + wing_tilt_px * 0.5)

        stbd_bot = QPointF(cx - net_half_w * 0.96, cy + net_half_h - wing_tilt_px * 0.4)
        port_bot = QPointF(cx + net_half_w * 0.96, cy + net_half_h + wing_tilt_px * 0.4)

        # Titik tengah lengkungan Headrope (atas) & Footrope (bawah)
        hr_arch_y = (stbd_top.y() + port_top.y()) * 0.5 - 16.0 * open_ratio
        fr_sag_y = (stbd_bot.y() + port_bot.y()) * 0.5 + 8.0 * open_ratio

        # Posisi Otterboards (Kiri = STBD Door, Kanan = PORT Door)
        door_offset_x = net_half_w + min(52.0, 38.0 * spread_ratio)
        door_h = net_half_h * 1.18

        stbd_door_center = QPointF(cx - door_offset_x, cy - wing_tilt_px * 0.6)
        port_door_center = QPointF(cx + door_offset_x, cy + wing_tilt_px * 0.6)

        # 3. Gambar Bridles / Sweeps (Kabel penghubung Otterboard ke Wing Atas & Bawah)
        painter.setPen(QPen(QColor("#526880"), 1.2))
        # Stbd Bridles
        stbd_door_top = QPointF(stbd_door_center.x() + 2, stbd_door_center.y() - door_h * 0.35)
        stbd_door_bot = QPointF(stbd_door_center.x() + 2, stbd_door_center.y() + door_h * 0.35)
        painter.drawLine(stbd_door_top, stbd_top)
        painter.drawLine(stbd_door_bot, stbd_bot)

        # Port Bridles
        port_door_top = QPointF(port_door_center.x() - 2, port_door_center.y() - door_h * 0.35)
        port_door_bot = QPointF(port_door_center.x() - 2, port_door_center.y() + door_h * 0.35)
        painter.drawLine(port_door_top, port_top)
        painter.drawLine(port_door_bot, port_bot)

        # 4. Gambar Otterboard Kiri (STBD) & Kanan (PORT)
        tilt_angle = max(-10.0, min(10.0, depth_diff * 1.5))
        self._draw_otterboard(painter, stbd_door_center, door_h, is_port=False, tilt_deg=tilt_angle)
        self._draw_otterboard(painter, port_door_center, door_h, is_port=True, tilt_deg=tilt_angle)

        # 5. Gambar Badan Mulut Jaring Trawl (3D Front Tunnel)
        net_outer = QPainterPath()
        net_outer.moveTo(stbd_top)
        net_outer.quadTo(QPointF(cx, hr_arch_y), port_top)
        net_outer.lineTo(port_bot)
        net_outer.quadTo(QPointF(cx, fr_sag_y), stbd_bot)
        net_outer.closeSubpath()

        grad_net = QLinearGradient(stbd_top.x(), cy, port_top.x(), cy)
        grad_net.setColorAt(0.0, QColor("#1b4728"))
        grad_net.setColorAt(0.22, QColor("#2d6e40"))
        grad_net.setColorAt(0.50, QColor("#183b22"))
        grad_net.setColorAt(0.78, QColor("#2d6e40"))
        grad_net.setColorAt(1.0, QColor("#1b4728"))

        painter.setPen(QPen(QColor("#3d8c54"), 1.3))
        painter.setBrush(QBrush(grad_net))
        painter.drawPath(net_outer)

        # Tekstur garis mesh diagonal tipis pada sayap jaring
        painter.save()
        painter.setClipPath(net_outer)
        painter.setPen(QPen(QColor(82, 168, 108, 45), 0.9))
        mesh_step = 11
        for offset in range(-int(net_half_w * 2), int(net_half_w * 2), mesh_step):
            painter.drawLine(
                QPointF(cx + offset - 50, cy - net_half_h - 30),
                QPointF(cx + offset + 50, cy + net_half_h + 30)
            )
            painter.drawLine(
                QPointF(cx + offset + 50, cy - net_half_h - 30),
                QPointF(cx + offset - 50, cy + net_half_h + 30)
            )
        painter.restore()

        # Lubang Terowongan Tengah (Dark Tunnel Opening)
        tunnel_rx = net_half_w * 0.56
        tunnel_ry = net_half_h * 0.68
        tunnel_center = QPointF(cx, cy + 4.0)

        grad_tunnel = QRadialGradient(tunnel_center, max(tunnel_rx, tunnel_ry))
        grad_tunnel.setColorAt(0.0, QColor("#0d131a"))
        grad_tunnel.setColorAt(0.78, QColor("#16212e"))
        grad_tunnel.setColorAt(0.95, QColor("#234366"))
        grad_tunnel.setColorAt(1.0, QColor("#2b6b43"))

        painter.setPen(QPen(QColor("#2e5780"), 1.4))
        painter.setBrush(QBrush(grad_tunnel))
        painter.drawEllipse(tunnel_center, tunnel_rx, tunnel_ry)

        # 6. Headrope Floats (Pelampung Oranye/Kuning di sepanjang lengkungan atas)
        hr_curve = QPainterPath()
        hr_curve.moveTo(stbd_top)
        hr_curve.quadTo(QPointF(cx, hr_arch_y), port_top)

        num_floats = 12
        for i in range(num_floats):
            t = (i + 0.5) / num_floats
            pt = hr_curve.pointAtPercent(t)
            angle = -hr_curve.angleAtPercent(t)

            painter.save()
            painter.translate(pt)
            painter.rotate(angle)
            float_rect = QRectF(-6.5, -4.5, 13.0, 7.5)
            grad_fl = QLinearGradient(0, -4.5, 0, 3.0)
            grad_fl.setColorAt(0.0, QColor("#f5b041"))
            grad_fl.setColorAt(1.0, QColor("#9c640c"))
            painter.setPen(QPen(QColor("#fad7a0"), 0.7))
            painter.setBrush(QBrush(grad_fl))
            painter.drawRoundedRect(float_rect, 2.5, 2.5)
            painter.restore()

        # 7. Footrope Ground Gear / Bobbins (Pemberat hitam-abu di lengkungan bawah)
        fr_curve = QPainterPath()
        fr_curve.moveTo(stbd_bot)
        fr_curve.quadTo(QPointF(cx, fr_sag_y), port_bot)

        painter.setPen(QPen(QColor("#0a0e14"), 3.2))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(fr_curve)

        num_bobbins = 18
        for i in range(1, num_bobbins):
            pt = fr_curve.pointAtPercent(i / num_bobbins)
            painter.setPen(QPen(QColor("#475569"), 0.8))
            painter.setBrush(QBrush(QColor("#0f172a")))
            painter.drawRect(QRectF(pt.x() - 3.0, pt.y() - 2.2, 6.0, 4.4))

        # 8. Empat Readout Kedalaman (Terkunci terhadap cy_base agar tidak ikut bergoyang)
        static_top_y = cy_base - net_half_h
        static_hr_y = static_top_y - 16.0 * open_ratio

        # A. Depth (Headrope) - Tengah Atas
        self._draw_depth_readout(
            painter,
            center_x=cx,
            baseline_y=static_hr_y - 46.0,
            depth_val=self.depth_headrope,
            label_text="depth (headrope)",
            sub_num="2",
            trend=self.headrope_trend
        )

        # B. Depth (Stbd Wing) - Kiri Atas
        self._draw_depth_readout(
            painter,
            center_x=stbd_top.x() - 34.0,
            baseline_y=static_top_y - 22.0,
            depth_val=self.depth_stbd_wing,
            label_text="depth (stbd wing)",
            sub_num="0",
            trend=self.stbd_wing_trend
        )

        # C. Depth (Port Wing) - Kanan Atas
        self._draw_depth_readout(
            painter,
            center_x=port_top.x() + 42.0,
            baseline_y=static_top_y - 18.0,
            depth_val=self.depth_port_wing,
            label_text="depth (port wing)",
            sub_num="10",
            trend=self.port_wing_trend
        )

        # D. TrawlEye Depth (Door) - Kanan Bawah di samping Port Otterboard
        self._draw_depth_readout(
            painter,
            center_x=port_door_center.x() + 56.0,
            baseline_y=cy_base + 26.0,
            depth_val=self.depth_door,
            label_text="TrawlEye Depth (Door)",
            sub_num="0",
            trend=0
        )

        # Status Bar Bawah (Penyelaras tinggi dengan panel kiri)
        status_rect = QRectF(0, h - 22, w, 22)
        painter.fillRect(status_rect, QColor("#0c121a"))
        painter.setPen(QPen(QColor("#233245"), 1.0))
        painter.drawLine(0, h - 22, w, h - 22)

        painter.setPen(QColor("#8cb3d9"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
        footer_txt = (
            f"FRONT VIEW (LOOKING AFT)  |  Spread: {self.door_spread:.1f} m  |  "
            f"Opening: {self.vertical_opening:.1f} m"
        )
        painter.drawText(QRectF(14, h - 22, w - 20, 22), Qt.AlignVCenter | Qt.AlignLeft, footer_txt)

class TrawlNmeaClientWidget(QWidget):
    """Panel kiri: Tampilan Top-View Jaring Trawl & Koneksi NMEA 0183 TCP."""

    def __init__(self, host="127.0.0.1", port=5050,
                 front_view: TrawlFrontViewWidget = None, 
                 title_bar: SimradTitleBarWidget = None,
                 parent=None):
        
        super().__init__(parent)
        self.setMinimumSize(600, 740)
        self.front_view = front_view
        self.title_bar = title_bar

        self.host = host
        self.port = port
        self.rx_buffer = b""
        self.conn_status = "Menghubungkan NMEA TCP..."
        self.is_connected = False
        self.valid_packets = 0
        self.bad_checksums = 0

        # Data Catch Sensor (Persentase Penangkapan Ikan)
        self.catch_percent = 35.0      # 0.0 - 100.0 %
        self.catch_tonnage = 2.1       # Estimasi berat (ton)
        self.has_explicit_catch = False

        # Data Telemetri Utama
        self.vessel_heading = 45.0
        self.door_spread = 24.9
        self.port_sweep = 34.3
        self.stbd_sweep = 34.0
        self.flow_speed = 1.5
        self.vertical_opening = 14.8
        self.opening_trend = 1
        self.clearance = 0.4
        self.phase = 0.0

        # Data Akustik Port Door & Starboard Door
        self.port_brg = 228.3
        self.port_rel_brg = 183.3
        self.port_slant_rng = 238.7
        self.port_horiz_rng = 223.3

        self.stbd_brg = 221.8
        self.stbd_rel_brg = 176.8
        self.stbd_slant_rng = 236.9
        self.stbd_horiz_rng = 221.4

        # Data Kedalaman (Depths) untuk Front View
        self.depth_headrope = 187.0
        self.depth_stbd_wing = 180.0
        self.depth_port_wing = 183.0
        self.depth_door = 181.0
        self.hr_depth_trend = 1
        self.pw_depth_trend = 1
        self.sw_depth_trend = 0
        self.has_explicit_depth_nmea = False

        self.nominal_spread = 25.0
        self.nominal_sweep = 34.0

        self.socket = QTcpSocket(self)
        self.socket.connected.connect(self._on_connected)
        self.socket.disconnected.connect(self._on_disconnected)
        self.socket.readyRead.connect(self._on_ready_read)
        self.socket.errorOccurred.connect(self._on_socket_error)

        self.reconnect_timer = QTimer(self)
        self.reconnect_timer.timeout.connect(self._connect_to_server)
        self.reconnect_timer.start(2000)

        self._connect_to_server()
        self._sync_front_view()

    def _sync_front_view(self):
        if self.front_view is not None:
            self.front_view.update_telemetry(
                door_spread=self.door_spread,
                vertical_opening=self.vertical_opening,
                phase=self.phase,
                depth_headrope=self.depth_headrope,
                depth_stbd_wing=self.depth_stbd_wing,
                depth_port_wing=self.depth_port_wing,
                depth_door=self.depth_door,
                hr_trend=self.hr_depth_trend,
                pw_trend=self.pw_depth_trend,
                sw_trend=self.sw_depth_trend
            )

    def _connect_to_server(self):
        if self.socket.state() == QTcpSocket.SocketState.UnconnectedState:
            self.conn_status = f"Menghubungkan NMEA {self.host}:{self.port}..."
            self.update()
            self.socket.connectToHost(self.host, self.port)

    def _on_connected(self):
        self.is_connected = True
        self.rx_buffer = b""
        self.conn_status = f"NMEA 0183 AKTIF ({self.host}:{self.port})"
        self.update()

    def _on_disconnected(self):
        self.is_connected = False
        self.conn_status = "NMEA TERPUTUS - Menghubungkan ulang..."
        self.update()

    def _on_socket_error(self, socket_error):
        self.is_connected = False
        self.conn_status = f"Menunggu NMEA Server ({self.host}:{self.port})..."
        self.update()

    def _on_ready_read(self):
        self.rx_buffer += bytes(self.socket.readAll())
        while b"\n" in self.rx_buffer:
            raw_line, self.rx_buffer = self.rx_buffer.split(b"\n", 1)
            line_str = raw_line.decode("ascii", errors="ignore").strip()
            if not line_str:
                continue

            parsed = parse_nmea_sentence(line_str)
            if parsed is None:
                self.bad_checksums += 1
                continue

            self.valid_packets += 1
            formatter, fields = parsed
            self._handle_nmea_sentence(formatter, fields)

    def _handle_nmea_sentence(self, formatter: str, fields: list):
        try:
            # $HEHDT,<hdg>,T
            if formatter == "HEHDT" and len(fields) >= 2:
                self.vessel_heading = float(fields[0])
                self.update()

            # $PSIMP,C,<catch_pct>,P,<est_tons>,T,A
            elif formatter == "PSIMP" and len(fields) >= 6 and fields[0] == "C":
                if fields[5] == "A":
                    self.has_explicit_catch = True
                    self.catch_percent = max(0.0, min(100.0, float(fields[1])))
                    self.catch_tonnage = max(0.0, float(fields[3]))
                    self.update()

            # $PSIMP,D,<spread>,M,<port_warp>,M,<stbd_warp>,M,<phase>,A
            elif formatter == "PSIMP" and len(fields) >= 9 and fields[0] == "D":
                if fields[8] == "A":
                    self.door_spread = float(fields[1])
                    self.port_sweep = float(fields[3])
                    self.stbd_sweep = float(fields[5])
                    self.phase = float(fields[7])
                    self._sync_front_view()
                    self.update()

            # $PSIMP,P,<P/S>,<brg>,T,<rel_brg>,R,<slant_rng>,M,<horiz_rng>,M,A
            elif formatter == "PSIMP" and len(fields) >= 11 and fields[0] == "P":
                if fields[10] == "A":
                    side = fields[1]
                    brg = float(fields[2])
                    rel_brg = float(fields[4])
                    slant_rng = float(fields[6])
                    horiz_rng = float(fields[8])

                    if side == "P":
                        self.port_brg = brg
                        self.port_rel_brg = rel_brg
                        self.port_slant_rng = slant_rng
                        self.port_horiz_rng = horiz_rng
                    elif side == "S":
                        self.stbd_brg = brg
                        self.stbd_rel_brg = rel_brg
                        self.stbd_slant_rng = slant_rng
                        self.stbd_horiz_rng = horiz_rng

                    # Fallback kalkulasi kedalaman dari slant & horizontal range jika belum ada kalimat $PSIMP,Z
                    if not self.has_explicit_depth_nmea:
                        p_d = math.sqrt(max(0.0, self.port_slant_rng ** 2 - self.port_horiz_rng ** 2))
                        s_d = math.sqrt(max(0.0, self.stbd_slant_rng ** 2 - self.stbd_horiz_rng ** 2))
                        if p_d > 5.0 and s_d > 5.0:
                            new_door_d = p_d
                            self.depth_door = new_door_d
                            self.depth_port_wing = p_d + 2.0
                            self.depth_stbd_wing = s_d - 1.0
                            self.depth_headrope = max(p_d, s_d) + 5.5

                    self._sync_front_view()
                    self.update()

            # $PSIMP,Z,<hr_depth>,M,<stbd_wing_depth>,M,<port_wing_depth>,M,<door_depth>,M,A
            elif formatter == "PSIMP" and len(fields) >= 10 and fields[0] == "Z":
                if fields[9] == "A":
                    self.has_explicit_depth_nmea = True
                    new_hr = float(fields[1])
                    new_sw = float(fields[3])
                    new_pw = float(fields[5])
                    new_dd = float(fields[7])

                    self.hr_depth_trend = 1 if new_hr < self.depth_headrope - 0.1 else (-1 if new_hr > self.depth_headrope + 0.1 else 0)
                    self.pw_depth_trend = 1 if new_pw < self.depth_port_wing - 0.1 else (-1 if new_pw > self.depth_port_wing + 0.1 else 0)
                    self.sw_depth_trend = 1 if new_sw < self.depth_stbd_wing - 0.1 else (-1 if new_sw > self.depth_stbd_wing + 0.1 else 0)

                    self.depth_headrope = new_hr
                    self.depth_stbd_wing = new_sw
                    self.depth_port_wing = new_pw
                    self.depth_door = new_dd
                    self._sync_front_view()

            # $PTSAL,<flow>,N,<opening>,M,<clearance>,M,A
            elif formatter == "PTSAL" and len(fields) >= 7:
                if fields[6] == "A":
                    new_opening = float(fields[2])
                    if new_opening > self.vertical_opening + 0.01:
                        self.opening_trend = 1
                    elif new_opening < self.vertical_opening - 0.01:
                        self.opening_trend = -1

                    self.flow_speed = float(fields[0])
                    self.vertical_opening = new_opening
                    self.clearance = float(fields[4])
                    self._sync_front_view()
                    self.update()

                if not self.has_explicit_catch:
                    # Naik pelan seiring fase simulasi (simulasi ikan masuk)
                    self.catch_percent = (self.catch_percent + 0.08) % 100.0
                    self.catch_tonnage = self.catch_percent * 0.06  # Misal kapasitas penuh = 6 ton

        except (ValueError, IndexError):
            pass

    def _draw_background_grid(self, painter: QPainter, w: int, h: int, cx: float):
        """Menggambar latar gelap dan grid referensi halus khas TV80 Night Mode."""
        painter.fillRect(0, 0, w, h, QColor("#111822"))

        painter.setPen(QPen(QColor("#1a2533"), 1.0))
        step = 40
        for x in range(int(cx % step), w, step):
            painter.drawLine(x, 0, x, h)
        for y in range(0, h, step):
            painter.drawLine(0, y, w, y)

        painter.setPen(QPen(QColor("#26384f"), 1.2, Qt.DashLine))
        painter.drawLine(QPointF(cx, 0), QPointF(cx, h - 22))

    def _draw_badge_box(self, painter: QPainter, badge_text: str, box_rect: QRectF,
                        main_val: str, unit: str, prefix_zero: str = "0",
                        badge_on_right: bool = False, trend: int = 0,
                        bg_alpha: int = 230):
        badge_size = 24.0
        gap = 3.0

        if badge_on_right:
            badge_rect = QRectF(box_rect.right() + gap, box_rect.top(), badge_size, badge_size)
        else:
            badge_rect = QRectF(box_rect.left() - badge_size - gap, box_rect.top(), badge_size, badge_size)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor("#2c6ba3")))
        painter.drawRoundedRect(badge_rect, 2, 2)

        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Segoe UI", 12, QFont.Bold))
        painter.drawText(badge_rect, Qt.AlignCenter, badge_text)

        painter.setPen(QPen(QColor("#3c648c"), 1.2))
        painter.setBrush(QBrush(QColor(22, 33, 48, bg_alpha)))
        painter.drawRect(box_rect)

        if trend != 0:
            tri_x = box_rect.left() + 18
            tri_y = box_rect.center().y()
            tri = QPainterPath()
            if trend > 0:
                tri.moveTo(tri_x, tri_y - 6)
                tri.lineTo(tri_x + 7, tri_y + 5)
                tri.lineTo(tri_x - 7, tri_y + 5)
            else:
                tri.moveTo(tri_x, tri_y + 6)
                tri.lineTo(tri_x + 7, tri_y - 5)
                tri.lineTo(tri_x - 7, tri_y - 5)
            tri.closeSubpath()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor("#4fc3f7")))
            painter.drawPath(tri)

        if "." in main_val:
            int_part, dec_part = main_val.split(".", 1)
            dec_part = "." + dec_part
        else:
            int_part, dec_part = main_val, ""

        h_box = box_rect.height()
        int_font_size = int(h_box * 0.56)
        dec_font_size = int(h_box * 0.34)
        pre_font_size = int(h_box * 0.28)

        right_cursor = box_rect.right() - 8

        painter.setPen(QColor("#8cb3d9"))
        f_unit = QFont("Segoe UI", dec_font_size, QFont.Normal)
        painter.setFont(f_unit)
        unit_w = painter.fontMetrics().horizontalAdvance(unit)
        painter.drawText(
            QRectF(right_cursor - unit_w, box_rect.top(), unit_w, box_rect.height() - 4),
            Qt.AlignBottom | Qt.AlignRight, unit
        )
        right_cursor -= unit_w + 1

        if dec_part:
            painter.setPen(QColor("#d0e6fa"))
            f_dec = QFont("Segoe UI", dec_font_size, QFont.Bold)
            painter.setFont(f_dec)
            dec_w = painter.fontMetrics().horizontalAdvance(dec_part)
            painter.drawText(
                QRectF(right_cursor - dec_w, box_rect.top(), dec_w, box_rect.height() - 4),
                Qt.AlignBottom | Qt.AlignRight, dec_part
            )
            right_cursor -= dec_w + 1

        painter.setPen(QColor("#f2f7fc"))
        f_int = QFont("Segoe UI", int_font_size, QFont.Normal)
        painter.setFont(f_int)
        int_w = painter.fontMetrics().horizontalAdvance(int_part)
        painter.drawText(
            QRectF(right_cursor - int_w, box_rect.top(), int_w, box_rect.height() - 2),
            Qt.AlignBottom | Qt.AlignRight, int_part
        )
        right_cursor -= int_w + 6

        if prefix_zero:
            painter.setPen(QColor("#6c8eb0"))
            f_pre = QFont("Segoe UI", pre_font_size, QFont.Normal)
            painter.setFont(f_pre)
            pre_w = painter.fontMetrics().horizontalAdvance(prefix_zero)
            painter.drawText(
                QRectF(right_cursor - pre_w, box_rect.top() + 5, pre_w, box_rect.height() * 0.5),
                Qt.AlignTop | Qt.AlignRight, prefix_zero
            )

    def _draw_door_telemetry_box(self, painter: QPainter, box_rect: QRectF,
                                 title: str, badge_code: str, accent_color: str,
                                 brg: float, rel_brg: float, slant_rng: float, horiz_rng: float,
                                 door_pt: QPointF):
        painter.setPen(QPen(QColor(accent_color), 1.2, Qt.DashLine))
        anchor_x = box_rect.right() if box_rect.center().x() < door_pt.x() else box_rect.left()
        painter.drawLine(QPointF(anchor_x, box_rect.bottom() - 12), door_pt)

        painter.setPen(QPen(QColor("#3c648c"), 1.2))
        painter.setBrush(QBrush(QColor(22, 33, 48, 238)))
        painter.drawRect(box_rect)

        header_h = 20.0
        header_rect = QRectF(box_rect.left(), box_rect.top(), box_rect.width(), header_h)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(accent_color)))
        painter.drawRect(header_rect)

        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
        painter.drawText(
            QRectF(header_rect.left() + 6, header_rect.top(), header_rect.width() - 12, header_h),
            Qt.AlignVCenter | Qt.AlignLeft, title
        )
        painter.drawText(
            QRectF(header_rect.left() + 6, header_rect.top(), header_rect.width() - 12, header_h),
            Qt.AlignVCenter | Qt.AlignRight, badge_code
        )

        signed_rb = rel_brg - 360.0 if rel_brg > 180.0 else rel_brg

        rows = [
            ("BRG (True)", f"{brg:05.1f}°"),
            ("REL BRG", f"{signed_rb:+06.1f}°"),
            ("SLANT RNG", f"{slant_rng:05.1f} m"),
            ("HORIZ RNG", f"{horiz_rng:05.1f} m"),
        ]

        row_h = (box_rect.height() - header_h) / len(rows)
        for idx, (lbl, val) in enumerate(rows):
            ry = box_rect.top() + header_h + idx * row_h
            row_rect = QRectF(box_rect.left(), ry, box_rect.width(), row_h)

            if idx > 0:
                painter.setPen(QPen(QColor("#283d57"), 0.9))
                painter.drawLine(QPointF(box_rect.left() + 4, ry), QPointF(box_rect.right() - 4, ry))

            painter.setPen(QColor("#8cb3d9"))
            painter.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            painter.drawText(
                QRectF(row_rect.left() + 6, ry, row_rect.width() * 0.52, row_h),
                Qt.AlignVCenter | Qt.AlignLeft, lbl
            )

            painter.setPen(QColor("#f2f7fc"))
            painter.setFont(QFont("Consolas", 9.5, QFont.Bold))
            painter.drawText(
                QRectF(row_rect.left(), ry, row_rect.width() - 6, row_h),
                Qt.AlignVCenter | Qt.AlignRight, val
            )

    def _draw_catch_box(self, painter: QPainter, box_rect: QRectF,
                        pct: float, tons: float, target_pt: QPointF):
        """Kotak status persentase tangkapan ikan di samping cod-end."""
        # Garis penghubung putus-putus ke cod-end
        if pct < 60:
            accent = QColor("#22c55e")
        elif pct < 85:
            accent = QColor("#f59e0b")
        else:
            accent = QColor("#ef4444")

        painter.setPen(QPen(accent, 1.2, Qt.DashLine))
        painter.drawLine(QPointF(box_rect.left(), box_rect.center().y()), target_pt)

        # Background kotak gelap
        painter.setPen(QPen(QColor("#3c648c"), 1.2))
        painter.setBrush(QBrush(QColor(22, 33, 48, 238)))
        painter.drawRect(box_rect)

        # Header
        hdr = QRectF(box_rect.left(), box_rect.top(), box_rect.width(), 18)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(accent))
        painter.drawRect(hdr)

        painter.setPen(QColor("#0f172a") if pct < 85 else QColor("#ffffff"))
        painter.setFont(QFont("Segoe UI", 8.0, QFont.Bold))
        painter.drawText(hdr.adjusted(6, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, "COD-END CATCH")

        # Angka Persentase Besar
        painter.setPen(QColor("#f2f7fc"))
        painter.setFont(QFont("Consolas", 14, QFont.Bold))
        painter.drawText(
            QRectF(box_rect.left() + 8, box_rect.top() + 20, box_rect.width() - 16, 22),
            Qt.AlignVCenter | Qt.AlignLeft, f"{pct:4.1f}%"
        )

        # Estimasi Tonase
        painter.setPen(QColor("#8cb3d9"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Normal))
        painter.drawText(
            QRectF(box_rect.left() + 8, box_rect.top() + 22, box_rect.width() - 16, 20),
            Qt.AlignVCenter | Qt.AlignRight, f"{tons:.1f} t"
        )

        # Progress Bar Horizontal
        bar_bg = QRectF(box_rect.left() + 8, box_rect.bottom() - 14, box_rect.width() - 16, 7)
        painter.setPen(QPen(QColor("#283d57"), 0.8))
        painter.setBrush(QBrush(QColor("#0f172a")))
        painter.drawRoundedRect(bar_bg, 2, 2)

        fill_w = bar_bg.width() * max(0.0, min(1.0, pct / 100.0))
        if fill_w > 1.0:
            bar_fg = QRectF(bar_bg.left(), bar_bg.top(), fill_w, bar_bg.height())
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(accent))
            painter.drawRoundedRect(bar_fg, 2, 2)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx = w * 0.5

        self._draw_background_grid(painter, w, h, cx)

        sway = math.sin(self.phase * 0.8) * 2.5

        spread_ratio = max(0.35, min(1.55, self.door_spread / self.nominal_spread))
        warp_diff = self.stbd_sweep - self.port_sweep
        px_per_meter = 5.5
        port_y_offset = max(-35.0, min(55.0, -warp_diff * 0.5 * px_per_meter))
        stbd_y_offset = max(-35.0, min(55.0, warp_diff * 0.5 * px_per_meter))

        avg_sweep = (self.port_sweep + self.stbd_sweep) * 0.5
        sweep_len_offset = max(-20.0, min(35.0, (avg_sweep - self.nominal_sweep) * 1.4))
        skew_x = max(-32.0, min(32.0, warp_diff * 2.2))

        base_door_y = 135.0
        max_door_half = w * 0.42
        door_half_span = min(max_door_half, 165.0 * spread_ratio)

        port_door = QPointF(cx - door_half_span, base_door_y + port_y_offset)
        stbd_door = QPointF(cx + door_half_span, base_door_y + stbd_y_offset)

        base_wing_y = 310.0 + sweep_len_offset * 0.6
        wing_spread_factor = 1.0 + (spread_ratio - 1.0) * 0.65
        wing_half_w = min(door_half_span * 0.85, 88.0 * wing_spread_factor)

        port_wing = QPointF(
            cx - wing_half_w + skew_x * 0.6 + sway * 0.7,
            base_wing_y + port_y_offset * 0.75
        )
        stbd_wing = QPointF(
            cx + wing_half_w + skew_x * 0.6 + sway * 0.7,
            base_wing_y + stbd_y_offset * 0.75
        )

        port_mid = QPointF(
            port_door.x() * 0.38 + port_wing.x() * 0.62,
            port_door.y() * 0.32 + port_wing.y() * 0.68
        )
        stbd_mid = QPointF(
            stbd_door.x() * 0.38 + stbd_wing.x() * 0.62,
            stbd_door.y() * 0.32 + stbd_wing.y() * 0.68
        )

        stretch_y = 1.0 - (spread_ratio - 1.0) * 0.08
        wing_center_y = (port_wing.y() + stbd_wing.y()) * 0.5

        green_end_y = wing_center_y + 115.0 * stretch_y
        green_half_w = wing_half_w * 0.70

        blue_end_y = green_end_y + 145.0 * stretch_y
        blue_half_w = wing_half_w * 0.30

        cod_end_y = min(h - 28.0, blue_end_y + 105.0 * stretch_y)
        cod_tip_half_w = max(8.0, wing_half_w * 0.14)

        mid_cx = cx + skew_x * 0.85 + sway * 0.85
        cod_cx = cx + skew_x * 1.15 + sway * 1.1

        painter.setPen(QPen(QColor("#4ea8de"), 2.0))
        painter.drawLine(port_door, stbd_door)

        painter.setPen(QPen(QColor("#8d9eb5"), 1.8))
        painter.drawLine(port_door, port_mid)
        painter.drawLine(port_mid, port_wing)
        painter.drawLine(stbd_door, stbd_mid)
        painter.drawLine(stbd_mid, stbd_wing)

        painter.setPen(QPen(QColor("#e2edf8"), 1.6))
        painter.setBrush(QBrush(QColor("#e04848")))
        painter.drawEllipse(port_door, 6.2, 6.2)

        painter.setBrush(QBrush(QColor("#28b85c")))
        painter.drawEllipse(stbd_door, 6.2, 6.2)

        is_imbalanced = abs(warp_diff) > 1.5
        for pt_top, pt_bot, val_txt in [
            (port_door, port_mid, f"{self.port_sweep:.1f}m"),
            (stbd_door, stbd_mid, f"{self.stbd_sweep:.1f}m"),
        ]:
            mx = (pt_top.x() + pt_bot.x()) * 0.5
            my = (pt_top.y() + pt_bot.y()) * 0.5 + 8
            lbl_box = QRectF(mx - 32, my - 11, 64, 22)
            painter.setPen(QPen(QColor("#f59e0b" if is_imbalanced else "#476c91"), 1.2))
            painter.setBrush(QBrush(QColor("#332211" if is_imbalanced else "#182433")))
            painter.drawRect(lbl_box)
            painter.setPen(QColor("#fbbf24" if is_imbalanced else "#e2edf8"))
            painter.setFont(QFont("Segoe UI", 10, QFont.Bold if is_imbalanced else QFont.Normal))
            painter.drawText(lbl_box, Qt.AlignCenter, val_txt)

        # Cod-end Merah
        # red_path = QPainterPath()
        # red_path.moveTo(cod_cx - blue_half_w, blue_end_y)
        # red_path.quadTo(cod_cx, blue_end_y + 7, cod_cx + blue_half_w, blue_end_y)
        # red_path.lineTo(cod_cx + cod_tip_half_w, cod_end_y - 12)
        # red_path.quadTo(cod_cx + cod_tip_half_w, cod_end_y + 4, cod_cx, cod_end_y + 4)
        # red_path.quadTo(cod_cx - cod_tip_half_w, cod_end_y + 4, cod_cx - cod_tip_half_w, cod_end_y - 12)
        # red_path.closeSubpath()

        # grad_red = QLinearGradient(cod_cx - blue_half_w, 0, cod_cx + blue_half_w, 0)
        # grad_red.setColorAt(0.0, QColor("#7a2e2e"))
        # grad_red.setColorAt(0.35, QColor("#b84b4b"))
        # grad_red.setColorAt(0.75, QColor("#9e3c3c"))
        # grad_red.setColorAt(1.0, QColor("#662424"))
        # painter.setPen(QPen(QColor("#d96c6c"), 1.2))
        # painter.setBrush(QBrush(grad_red))
        # painter.drawPath(red_path)

        # painter.setPen(QPen(QColor("#cf6363"), 1.0))
        # for frac in (0.32, 0.65):
        #     ry = blue_end_y + (cod_end_y - blue_end_y) * frac
        #     hw = blue_half_w * (1 - frac) + cod_tip_half_w * frac
        #     painter.drawLine(QPointF(cod_cx - hw + 2, ry), QPointF(cod_cx + hw - 2, ry))

        # Faktor penggembungan cod-end berdasarkan persentase ikan (0.0 -> 1.0)
        fill_ratio = max(0.0, min(1.0, self.catch_percent / 100.0))
        bulge_w = fill_ratio * 18.0   # Melebar hingga +18px saat 100%
        cod_tip_half_w = max(8.0, wing_half_w * 0.14) + bulge_w

        # --- SEGMEN 3: COD-END MERAH + EFEK TERISI IKAN ---
        red_path = QPainterPath()
        red_path.moveTo(cod_cx - blue_half_w, blue_end_y)
        red_path.quadTo(cod_cx, blue_end_y + 7, cod_cx + blue_half_w, blue_end_y)
        red_path.lineTo(cod_cx + cod_tip_half_w, cod_end_y - 14)
        red_path.quadTo(cod_cx + cod_tip_half_w, cod_end_y + 6, cod_cx, cod_end_y + 6)
        red_path.quadTo(cod_cx - cod_tip_half_w, cod_end_y + 6, cod_cx - cod_tip_half_w, cod_end_y - 14)
        red_path.closeSubpath()

        # Warna dasar jaring merah gelap
        grad_red = QLinearGradient(cod_cx - blue_half_w, 0, cod_cx + blue_half_w, 0)
        grad_red.setColorAt(0.0, QColor("#5c2222"))
        grad_red.setColorAt(0.5, QColor("#8c3636"))
        grad_red.setColorAt(1.0, QColor("#4d1c1c"))
        painter.setPen(QPen(QColor("#d96c6c"), 1.2))
        painter.setBrush(QBrush(grad_red))
        painter.drawPath(red_path)

        # Clip area cod-end agar efek isi ikan (gradien fill) rapi di dalam jaring
        if fill_ratio > 0.01:
            painter.save()
            painter.setClipPath(red_path)

            cod_height = (cod_end_y + 6) - blue_end_y
            fill_top_y = (cod_end_y + 6) - (cod_height * fill_ratio)

            # Indikator warna: Hijau (<60%), Kuning/Oranye (60-85%), Merah Terang (>85%)
            if self.catch_percent < 60:
                fill_color = QColor(34, 197, 94, 185)     # Hijau
                line_color = QColor("#86efac")
            elif self.catch_percent < 85:
                fill_color = QColor(245, 158, 11, 200)    # Oranye
                line_color = QColor("#fde047")
            else:
                fill_color = QColor(239, 68, 68, 220)     # Merah penuh
                line_color = QColor("#fca5a5")

            painter.fillRect(
                QRectF(cod_cx - cod_tip_half_w - 20, fill_top_y, (cod_tip_half_w + 20) * 2, cod_height),
                fill_color
            )
            # Garis batas atas isi ikan
            painter.setPen(QPen(line_color, 1.5))
            painter.drawLine(
                QPointF(cod_cx - cod_tip_half_w - 15, fill_top_y),
                QPointF(cod_cx + cod_tip_half_w + 15, fill_top_y)
            )
            painter.restore()

        # Belly Biru
        blue_path = QPainterPath()
        blue_path.moveTo(mid_cx - green_half_w, green_end_y)
        blue_path.quadTo(mid_cx, green_end_y + 10, mid_cx + green_half_w, green_end_y)
        blue_path.lineTo(cod_cx + blue_half_w, blue_end_y)
        blue_path.quadTo(cod_cx, blue_end_y + 7, cod_cx - blue_half_w, blue_end_y)
        blue_path.closeSubpath()

        grad_blue = QLinearGradient(mid_cx - green_half_w, 0, mid_cx + green_half_w, 0)
        grad_blue.setColorAt(0.0, QColor("#255378"))
        grad_blue.setColorAt(0.35, QColor("#3f82b5"))
        grad_blue.setColorAt(0.75, QColor("#326d9c"))
        grad_blue.setColorAt(1.0, QColor("#1d4363"))
        painter.setPen(QPen(QColor("#5ea3d6"), 1.2))
        painter.setBrush(QBrush(grad_blue))
        painter.drawPath(blue_path)

        painter.setPen(QPen(QColor("#5599cc"), 1.0))
        for frac in (0.27, 0.54, 0.80):
            by = green_end_y + (blue_end_y - green_end_y) * frac
            hw = green_half_w * (1 - frac) + blue_half_w * frac
            bcx = mid_cx * (1 - frac) + cod_cx * frac
            painter.drawLine(QPointF(bcx - hw + 2, by), QPointF(bcx + hw - 2, by))

        # Mulut Jaring Hijau
        wing_mid_x = (port_wing.x() + stbd_wing.x()) * 0.5
        wing_mid_y = (port_wing.y() + stbd_wing.y()) * 0.5

        green_path = QPainterPath()
        green_path.moveTo(port_wing.x(), port_wing.y())
        green_path.quadTo(wing_mid_x, wing_mid_y + 42 * stretch_y, stbd_wing.x(), stbd_wing.y())
        green_path.quadTo(stbd_wing.x() + 6, (stbd_wing.y() + green_end_y) * 0.52,
                          mid_cx + green_half_w, green_end_y)
        green_path.quadTo(mid_cx, green_end_y + 10,
                          mid_cx - green_half_w, green_end_y)
        green_path.quadTo(port_wing.x() - 6, (port_wing.y() + green_end_y) * 0.52,
                          port_wing.x(), port_wing.y())
        green_path.closeSubpath()

        grad_green = QLinearGradient(port_wing.x(), 0, stbd_wing.x(), 0)
        grad_green.setColorAt(0.0, QColor(38, 89, 53, 215))
        grad_green.setColorAt(0.35, QColor(62, 138, 84, 215))
        grad_green.setColorAt(0.75, QColor(49, 115, 68, 215))
        grad_green.setColorAt(1.0, QColor(31, 74, 44, 215))
        painter.setPen(QPen(QColor("#5ec47c"), 1.3))
        painter.setBrush(QBrush(grad_green))
        painter.drawPath(green_path)

        # Headrope & Footrope
        hr_path = QPainterPath()
        hr_ctrl = QPointF(wing_mid_x, wing_mid_y + 46 * stretch_y)
        hr_path.moveTo(port_wing)
        hr_path.quadTo(hr_ctrl, stbd_wing)
        painter.setPen(QPen(QColor("#7ce098"), 1.8))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(hr_path)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor("#ffe63b")))
        for i in range(1, 18):
            pt = hr_path.pointAtPercent(i / 18.0)
            painter.drawEllipse(pt, 2.4, 2.4)

        fr_path = QPainterPath()
        fr_start = QPointF(port_wing.x() + 8 * spread_ratio, port_wing.y() + 14)
        fr_end = QPointF(stbd_wing.x() - 8 * spread_ratio, stbd_wing.y() + 14)
        fr_ctrl = QPointF(wing_mid_x + skew_x * 0.25, wing_mid_y + 145 * stretch_y)
        fr_path.moveTo(fr_start)
        fr_path.quadTo(fr_ctrl, fr_end)
        painter.setPen(QPen(QColor("#9aa8b8"), 2.0))
        painter.drawPath(fr_path)

        painter.setPen(QPen(QColor("#cbd5e1"), 0.8))
        painter.setBrush(QBrush(QColor("#1e293b")))
        for i in range(1, 14):
            pt = fr_path.pointAtPercent(i / 14.0)
            painter.drawRect(QRectF(pt.x() - 2.3, pt.y() - 2.3, 4.6, 4.6))

        # Telemetri Atas
        s_box = QRectF(cx - 105, 14, 210, 50)
        self._draw_badge_box(
            painter, "S", s_box, f"{self.door_spread:.1f}", "m",
            prefix_zero="0" if self.door_spread < 100 else "", badge_on_right=True
        )

        hdg_pill = QRectF(cx - 52, 68, 104, 20)
        painter.setPen(QPen(QColor("#3c648c"), 1.0))
        painter.setBrush(QBrush(QColor("#182433")))
        painter.drawRoundedRect(hdg_pill, 3, 3)
        painter.setPen(QColor("#93c5fd"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
        painter.drawText(hdg_pill, Qt.AlignCenter, f"HDG {self.vessel_heading:05.1f}° T")

        arrow = QPainterPath()
        arrow.moveTo(cx, 92)
        arrow.lineTo(cx + 10, 102)
        arrow.lineTo(cx + 4, 102)
        arrow.lineTo(cx + 4, 113)
        arrow.lineTo(cx - 4, 113)
        arrow.lineTo(cx - 4, 102)
        arrow.lineTo(cx - 10, 102)
        arrow.closeSubpath()
        painter.setPen(QPen(QColor("#4ea8de"), 1.2))
        painter.setBrush(QBrush(QColor("#1e2f42")))
        painter.drawPath(arrow)

        c_circle = QRectF(cx - 14, 116, 28, 28)
        painter.setPen(QPen(QColor("#4ea8de"), 1.2))
        painter.setBrush(QBrush(QColor("#182433")))
        painter.drawEllipse(c_circle)
        painter.setPen(QColor("#ff5252"))
        painter.setFont(QFont("Segoe UI", 11, QFont.Bold))
        painter.drawText(c_circle, Qt.AlignCenter, "C")

        box_w = 166.0
        box_h = 104.0
        port_box = QRectF(12, 14, box_w, box_h)
        stbd_box = QRectF(w - box_w - 12, 14, box_w, box_h)

        self._draw_door_telemetry_box(
            painter, port_box,
            title="PORT DOOR", badge_code="DP", accent_color="#c43b3b",
            brg=self.port_brg, rel_brg=self.port_rel_brg,
            slant_rng=self.port_slant_rng, horiz_rng=self.port_horiz_rng,
            door_pt=port_door
        )

        self._draw_door_telemetry_box(
            painter, stbd_box,
            title="STBD DOOR", badge_code="DS", accent_color="#228b47",
            brg=self.stbd_brg, rel_brg=self.stbd_rel_brg,
            slant_rng=self.stbd_slant_rng, horiz_rng=self.stbd_horiz_rng,
            door_pt=stbd_door
        )

        # Telemetri Tengah Mulut Jaring
        hud_cx = cx + skew_x * 0.45
        hud_top = wing_mid_y - 38

        f1_box = QRectF(hud_cx - 68, hud_top, 136, 32)
        self._draw_badge_box(
            painter, "F1", f1_box, f"{self.flow_speed:.1f}", "kn",
            prefix_zero="0", badge_on_right=False
        )

        h_box = QRectF(hud_cx - 68, hud_top + 36, 136, 32)
        self._draw_badge_box(
            painter, "H", h_box, f"{self.vertical_opening:.1f}", "m",
            prefix_zero="1" if self.vertical_opening >= 10 else "0",
            badge_on_right=False, trend=self.opening_trend
        )

        g_box = QRectF(hud_cx - 68, hud_top + 72, 136, 74)
        g_badge = QRectF(g_box.left() - 27, g_box.top(), 24, 24)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor("#2c6ba3")))
        painter.drawRoundedRect(g_badge, 2, 2)
        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Segoe UI", 12, QFont.Bold))
        painter.drawText(g_badge, Qt.AlignCenter, "G")

        painter.setPen(QPen(QColor("#3c648c"), 1.2))
        painter.setBrush(QBrush(QColor(22, 33, 48, 200)))
        painter.drawRect(g_box)

        wedge_left = g_box.left() + 26
        wedge_right = g_box.right() - 14
        wedge_bot = g_box.top() + 42
        wedge_path = QPainterPath()
        wedge_path.moveTo(wedge_left, wedge_bot)
        wedge_path.lineTo(wedge_right - 8, wedge_bot - 11)
        wedge_path.lineTo(wedge_right - 8, wedge_bot)
        wedge_path.closeSubpath()

        grad_wedge = QLinearGradient(wedge_left, 0, wedge_right, 0)
        grad_wedge.setColorAt(0.0, QColor("#2c3e50"))
        grad_wedge.setColorAt(1.0, QColor("#64748b"))
        painter.setPen(QPen(QColor("#94a3b8"), 1.0))
        painter.setBrush(QBrush(grad_wedge))
        painter.drawPath(wedge_path)

        bar_rect = QRectF(wedge_right - 8, wedge_bot - 11, 7, 11)
        painter.setPen(QPen(QColor("#4ade80"), 1.0))
        painter.setBrush(QBrush(QColor("#16a34a")))
        painter.drawRect(bar_rect)

        painter.setPen(QColor("#f2f7fc"))
        painter.setFont(QFont("Segoe UI", 16))
        painter.drawText(
            QRectF(g_box.left(), g_box.top() + 44, g_box.width() - 12, 26),
            Qt.AlignCenter, f"{self.clearance:.1f}"
        )
        painter.setPen(QColor("#8cb3d9"))
        painter.setFont(QFont("Segoe UI", 11))
        painter.drawText(
            QRectF(g_box.left() + 34, g_box.top() + 47, g_box.width() - 12, 24),
            Qt.AlignCenter, "m"
        )

        # Kotak Catch Sensor di kanan bawah di samping cod-end
        catch_box = QRectF(cod_cx + cod_tip_half_w + 48, cod_end_y - 58, 134, 60)
        self._draw_catch_box(
            painter, catch_box,
            pct=self.catch_percent,
            tons=self.catch_tonnage,
            target_pt=QPointF(cod_cx + cod_tip_half_w, cod_end_y - 24)
        )

        # Status Bar NMEA 0183
        status_rect = QRectF(0, h - 22, w, 22)
        painter.fillRect(status_rect, QColor("#0c121a"))
        painter.setPen(QPen(QColor("#233245"), 1.0))
        painter.drawLine(0, h - 22, w, h - 22)

        dot_color = QColor("#22c55e") if self.is_connected else QColor("#f59e0b")
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(dot_color))
        painter.drawEllipse(QPointF(14, h - 11), 4.5, 4.5)

        painter.setPen(QColor("#cbd5e1"))
        painter.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
        info_txt = f"{self.conn_status}  |  RX OK: {self.valid_packets}  |  Err: {self.bad_checksums}"
        painter.drawText(QRectF(24, h - 22, w - 30, 22), Qt.AlignVCenter | Qt.AlignLeft, info_txt)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = QWidget()
    win.setWindowTitle("Simrad TV80 - Dual View Trawl Display (Top View & Front Depths)")
    win.setStyleSheet("background-color: #111822;")

    main_layout = QVBoxLayout(win)
    main_layout.setContentsMargins(0, 0, 0, 0)
    main_layout.setSpacing(0)

    # 1. Title Bar di bagian paling atas
    title_bar = SimradTitleBarWidget()
    main_layout.addWidget(title_bar)

    # 2. Area konten utama (Dual View Top & Front)
    content_layout = QHBoxLayout()
    content_layout.setContentsMargins(0, 0, 0, 0)
    content_layout.setSpacing(0)

    front_view = TrawlFrontViewWidget()
    top_view = TrawlNmeaClientWidget(
        host="127.0.0.1",
        port=5050,
        front_view=front_view,
        title_bar=title_bar
    )

    content_layout.addWidget(top_view, stretch=5)
    content_layout.addWidget(front_view, stretch=4)
    main_layout.addLayout(content_layout, stretch=1)

    # layout = QHBoxLayout(win)
    # layout.setContentsMargins(0, 0, 0, 0)
    # layout.setSpacing(0)

    # front_view = TrawlFrontViewWidget()
    # top_view = TrawlNmeaClientWidget(host="127.0.0.1", port=5050, front_view=front_view)

    # layout.addWidget(top_view, stretch=5)
    # layout.addWidget(front_view, stretch=4)

    win.resize(1120, 780)
    win.show()
    sys.exit(app.exec())