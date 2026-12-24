from dataclasses import dataclass, field
import time

@dataclass
class VesselState:
    # Posisi & Navigasi
    lat: float = -6.1256
    lon: float = 106.8295
    heading: float = 90.0       # Derajat
    speed_knots: float = 3.5    # Kecepatan kapal (knot)
    
    # Stabilitas (dipengaruhi ombak & tarikan jaring)
    roll: float = 0.0           # Derajat (+ kanan, - kiri)
    pitch: float = 0.0          # Derajat (+ naik, - turun)
    heave: float = 0.0          # Meter (naik/turun vertikal)

@dataclass
class EnvironmentState:
    water_depth: float = 120.0  # Meter
    wave_height: float = 1.5    # Meter
    wave_period: float = 6.0    # Detik
    current_speed: float = 0.5  # Knot
    water_temp: float = 28.4    # Celcius

@dataclass
class WinchState:
    warp_port_len: float = 150.0   # Panjang tali kiri (m)
    warp_stbd_len: float = 150.0   # Panjang tali kanan (m)
    warp_port_cmd: float = 0.0     # -1.0 (Haul), 0.0 (Stop), +1.0 (Shoot)
    warp_stbd_cmd: float = 0.0     # -1.0 (Haul), 0.0 (Stop), +1.0 (Shoot)
    brake_port: bool = False
    brake_stbd: bool = False
    tension_port_kg: float = 1200.0
    tension_stbd_kg: float = 1200.0

@dataclass
class TrawlGearState:
    door_spread: float = 45.0      # Jarak bentang otterboard (m)
    headrope_depth: float = 65.0   # Kedalaman mulut jaring atas (m)
    wing_opening: float = 12.0     # Tinggi bukaan jaring (m)
    catch_percent: float = 15.0    # Estimasi isi cod-end (%)

@dataclass
class SimState:
    vessel: VesselState = field(default_factory=VesselState)
    env: EnvironmentState = field(default_factory=EnvironmentState)
    winch: WinchState = field(default_factory=WinchState)
    trawl: TrawlGearState = field(default_factory=TrawlGearState)
    fish_schools: list = field(default_factory=lambda: [
        {"id": 1, "bearing": 45.0, "range": 180.0, "depth": 60.0, "density": 0.8}
    ])
    timestamp: float = field(default_factory=time.time)