import sys
import math
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtNetwork import QTcpServer, QHostAddress
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QTextEdit,
    QLabel, QSlider, QDoubleSpinBox, QGroupBox, QGridLayout, QCheckBox, QPushButton
)
from single_code.nmea_codec import build_nmea_sentence


class TrawlNmeaServer(QWidget):
    def __init__(self, host="127.0.0.1", port=5050):
        super().__init__()
        self.setWindowTitle(f"Simrad NMEA 0183 Trawl Server - TCP ({host}:{port})")
        self.setStyleSheet("background-color: #f4f6f8; color: #1c446e;")

        self.host = host
        self.port = port
        self.clients = []
        self.phase = 0.0

        self.server = QTcpServer(self)
        self.server.newConnection.connect(self._on_new_connection)

        self._setup_ui()
        self._start_server()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._broadcast_tick)
        self.timer.start(100)  # 10 Hz

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        # Status Jaringan
        net_group = QGroupBox("Status Jaringan TCP (NMEA 0183 Stream)")
        net_layout = QHBoxLayout(net_group)
        self.lbl_status = QLabel("Menyiapkan server...")
        self.lbl_status.setStyleSheet("font-weight: bold;")
        self.lbl_clients = QLabel("Client terhubung: 0")
        net_layout.addWidget(self.lbl_status)
        net_layout.addStretch()
        net_layout.addWidget(self.lbl_clients)
        layout.addWidget(net_group)

        # Panel Kontrol Geometri & Kapal
        ctrl_group = QGroupBox("Kontrol Simulasi Kapal & Sensor Trawl")
        grid = QGridLayout(ctrl_group)

        self.hdg_slider, self.hdg_spin = self._create_pair(0.0, 359.9, 45.0, " °")
        grid.addWidget(QLabel("Vessel Heading (HDG):"), 0, 0)
        grid.addWidget(self.hdg_slider, 0, 1)
        grid.addWidget(self.hdg_spin, 0, 2)

        self.depth_slider, self.depth_spin = self._create_pair(10.0, 300.0, 85.0, " m")
        grid.addWidget(QLabel("Trawl Depth (Z):"), 1, 0)
        grid.addWidget(self.depth_slider, 1, 1)
        grid.addWidget(self.depth_spin, 1, 2)

        self.spread_slider, self.spread_spin = self._create_pair(10.0, 50.0, 24.9, " m")
        grid.addWidget(QLabel("Door Spread (S):"), 2, 0)
        grid.addWidget(self.spread_slider, 2, 1)
        grid.addWidget(self.spread_spin, 2, 2)

        self.port_slider, self.port_spin = self._create_pair(20.0, 60.0, 34.3, " m")
        grid.addWidget(QLabel("Port Warp (Kiri):"), 3, 0)
        grid.addWidget(self.port_slider, 3, 1)
        grid.addWidget(self.port_spin, 3, 2)

        self.stbd_slider, self.stbd_spin = self._create_pair(20.0, 60.0, 34.0, " m")
        grid.addWidget(QLabel("Stbd Warp (Kanan):"), 4, 0)
        grid.addWidget(self.stbd_slider, 4, 1)
        grid.addWidget(self.stbd_spin, 4, 2)

        self.flow_slider, self.flow_spin = self._create_pair(0.0, 5.0, 1.5, " kn")
        grid.addWidget(QLabel("Flow Speed (F1):"), 5, 0)
        grid.addWidget(self.flow_slider, 5, 1)
        grid.addWidget(self.flow_spin, 5, 2)

        self.open_slider, self.open_spin = self._create_pair(2.0, 25.0, 14.8, " m")
        grid.addWidget(QLabel("Vertical Opening (H):"), 6, 0)
        grid.addWidget(self.open_slider, 6, 1)
        grid.addWidget(self.open_spin, 6, 2)

        self.clear_slider, self.clear_spin = self._create_pair(0.0, 15.0, 0.4, " m")
        grid.addWidget(QLabel("Ground Clearance (G):"), 7, 0)
        grid.addWidget(self.clear_slider, 7, 1)
        grid.addWidget(self.clear_spin, 7, 2)

        bottom_bar = QHBoxLayout()
        self.lbl_diff = QLabel("Selisih Warp: -0.3 m (Seimbang)")
        self.lbl_diff.setStyleSheet("font-weight: bold; color: #2c5e3b;")
        self.chk_anim = QCheckBox("Gelombang Arus")
        self.chk_anim.setChecked(True)
        btn_reset = QPushButton("Reset")
        btn_reset.clicked.connect(self._reset_defaults)

        bottom_bar.addWidget(self.lbl_diff)
        bottom_bar.addStretch()
        bottom_bar.addWidget(self.chk_anim)
        bottom_bar.addWidget(btn_reset)
        grid.addLayout(bottom_bar, 8, 0, 1, 3)

        layout.addWidget(ctrl_group)

        # Monitor Live NMEA Output
        nmea_group = QGroupBox("Transmitted NMEA 0183 Sentences")
        nmea_layout = QVBoxLayout(nmea_group)
        self.txt_nmea = QTextEdit()
        self.txt_nmea.setReadOnly(True)
        self.txt_nmea.setFixedHeight(105)
        self.txt_nmea.setFont(QFont("Consolas", 9.5))
        self.txt_nmea.setStyleSheet("background-color: #16222f; color: #5ce68a; border-radius: 4px;")
        nmea_layout.addWidget(self.txt_nmea)
        layout.addWidget(nmea_group)

        for spin in (self.hdg_spin, self.depth_spin, self.spread_spin,
                     self.port_spin, self.stbd_spin, self.flow_spin,
                     self.open_spin, self.clear_spin):
            spin.valueChanged.connect(self._on_param_changed)

    def _create_pair(self, min_val, max_val, init_val, suffix):
        slider = QSlider(Qt.Horizontal)
        slider.setRange(int(min_val * 10), int(max_val * 10))
        slider.setValue(int(init_val * 10))

        spin = QDoubleSpinBox()
        spin.setRange(min_val, max_val)
        spin.setSingleStep(0.1)
        spin.setDecimals(1)
        spin.setSuffix(suffix)
        spin.setValue(init_val)
        spin.setFixedWidth(85)

        slider.valueChanged.connect(lambda v: spin.setValue(v / 10.0))
        spin.valueChanged.connect(lambda v: slider.setValue(int(round(v * 10))))
        return slider, spin

    def _reset_defaults(self):
        self.hdg_spin.setValue(45.0)
        self.depth_spin.setValue(85.0)
        self.spread_spin.setValue(24.9)
        self.port_spin.setValue(34.3)
        self.stbd_spin.setValue(34.0)
        self.flow_spin.setValue(1.5)
        self.open_spin.setValue(14.8)
        self.clear_spin.setValue(0.4)

    def _start_server(self):
        if self.server.listen(QHostAddress(self.host), self.port):
            self.lbl_status.setText(f"AKTIF - {self.host}:{self.port}")
            self.lbl_status.setStyleSheet("font-weight: bold; color: #149e49;")
        else:
            self.lbl_status.setText(f"GAGAL: {self.server.errorString()}")
            self.lbl_status.setStyleSheet("font-weight: bold; color: #d92626;")

    def _on_new_connection(self):
        while self.server.hasPendingConnections():
            client_socket = self.server.nextPendingConnection()
            client_socket.disconnected.connect(lambda s=client_socket: self._on_client_disconnected(s))
            self.clients.append(client_socket)
            self._update_client_count()
            self._send_nmea_telemetry()

    def _on_client_disconnected(self, socket):
        if socket in self.clients:
            self.clients.remove(socket)
        socket.deleteLater()
        self._update_client_count()

    def _update_client_count(self):
        self.lbl_clients.setText(f"Client terhubung: {len(self.clients)}")

    def _on_param_changed(self):
        diff = self.stbd_spin.value() - self.port_spin.value()
        if abs(diff) <= 0.5:
            status, color = "Seimbang", "#2c5e3b"
        elif diff > 0:
            status, color = "Miring Kanan", "#b35900"
        else:
            status, color = "Miring Kiri", "#b35900"

        self.lbl_diff.setText(f"Selisih Warp: {diff:+.1f} m ({status})")
        self.lbl_diff.setStyleSheet(f"font-weight: bold; color: {color};")
        self._send_nmea_telemetry()

    def _broadcast_tick(self):
        if self.chk_anim.isChecked():
            self.phase += 0.08
        self._send_nmea_telemetry()

    def _compute_door_acoustics(self, hdg: float, depth: float, spread: float,
                                port_warp: float, stbd_warp: float, wobble: float):
        """
        Menghitung Bearing (True), Relative Bearing, Slant Range, dan Horizontal Range
        untuk Port Door dan Starboard Door berdasarkan posisi relatif terhadap buritan kapal.
        """
        half_spread = spread * 0.5
        # Asumsi panjang warp total dari kapal ke pintu = faktor pengali warp/sweep (~6.5x)
        port_aft_dist = port_warp * 6.5 + math.sin(self.phase * 0.4) * 0.4 * wobble
        stbd_aft_dist = stbd_warp * 6.5 + math.cos(self.phase * 0.4) * 0.4 * wobble

        # Port Door (sisi kiri belakang kapal: x negatif, y negatif terhadap haluan)
        port_x = -half_spread
        port_y = -port_aft_dist
        port_hr = math.hypot(port_x, port_y)
        port_sr = math.hypot(port_hr, depth)
        # Relative bearing: 0° = haluan depan, 180° = buritan, >180° = sisi kiri (Port)
        port_rb = (math.degrees(math.atan2(port_x, port_y)) + 360.0) % 360.0
        port_brg = (hdg + port_rb) % 360.0

        # Starboard Door (sisi kanan belakang kapal: x positif, y negatif terhadap haluan)
        stbd_x = half_spread
        stbd_y = -stbd_aft_dist
        stbd_hr = math.hypot(stbd_x, stbd_y)
        stbd_sr = math.hypot(stbd_hr, depth)
        # Relative bearing: <180° = sisi kanan (Starboard)
        stbd_rb = (math.degrees(math.atan2(stbd_x, stbd_y)) + 360.0) % 360.0
        stbd_brg = (hdg + stbd_rb) % 360.0

        return {
            "port": (port_brg, port_rb, port_sr, port_hr),
            "stbd": (stbd_brg, stbd_rb, stbd_sr, stbd_hr),
        }

    def _send_nmea_telemetry(self):
        wobble = 1.0 if self.chk_anim.isChecked() else 0.0

        hdg = (self.hdg_spin.value() + math.sin(self.phase * 0.3) * 0.5 * wobble) % 360.0
        depth = self.depth_spin.value()
        spread = self.spread_spin.value() + math.sin(self.phase * 0.5) * 0.25 * wobble
        port_w = self.port_spin.value()
        stbd_w = self.stbd_spin.value()
        flow = max(0.0, self.flow_spin.value() + math.sin(self.phase * 0.7) * 0.1 * wobble)
        opening = max(0.5, self.open_spin.value() + math.cos(self.phase * 0.6) * 0.2 * wobble)
        clearance = max(0.0, self.clear_spin.value() + math.sin(self.phase * 0.4) * 0.15 * wobble)

        acoustics = self._compute_door_acoustics(hdg, depth, spread, port_w, stbd_w, wobble)
        p_brg, p_rb, p_sr, p_hr = acoustics["port"]
        s_brg, s_rb, s_sr, s_hr = acoustics["stbd"]

        # 1. $HEHDT: Vessel True Heading
        nmea_hdg = build_nmea_sentence(f"HEHDT,{hdg:.1f},T")

        # 2. $PSIMP,D: Door Spread & Warp Lengths
        nmea_door = build_nmea_sentence(
            f"PSIMP,D,{spread:.2f},M,{port_w:.1f},M,{stbd_w:.1f},M,{self.phase:.3f},A"
        )

        # 3. $PSIMP,P,P: Port Door Acoustic Position (True Brg, Rel Brg, Slant Rng, Horiz Rng)
        nmea_port_pos = build_nmea_sentence(
            f"PSIMP,P,P,{p_brg:.1f},T,{p_rb:.1f},R,{p_sr:.1f},M,{p_hr:.1f},M,A"
        )

        # 4. $PSIMP,P,S: Starboard Door Acoustic Position
        nmea_stbd_pos = build_nmea_sentence(
            f"PSIMP,P,S,{s_brg:.1f},T,{s_rb:.1f},R,{s_sr:.1f},M,{s_hr:.1f},M,A"
        )

        # 5. $PTSAL: Net Sensors (Flow, Vertical Opening, Clearance)
        nmea_net = build_nmea_sentence(
            f"PTSAL,{flow:.2f},N,{opening:.2f},M,{clearance:.2f},M,A"
        )

        packet = nmea_hdg + nmea_door + nmea_port_pos + nmea_stbd_pos + nmea_net
        self.txt_nmea.setPlainText(packet.strip())

        if not self.clients:
            return

        raw_bytes = packet.encode("ascii")
        for client in list(self.clients):
            if client.state() == client.SocketState.ConnectedState:
                client.write(raw_bytes)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = TrawlNmeaServer(host="127.0.0.1", port=5050)
    win.resize(520, 500)
    win.show()
    sys.exit(app.exec())