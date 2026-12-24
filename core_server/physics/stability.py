import math
import time
from state import SimState

def update_stability(state: SimState, dt: float):
    t = time.time()
    wave_h = state.env.wave_height
    omega = (2 * math.pi) / max(state.env.wave_period, 1.0)

    # 1. Efek dasar ombak laut
    base_roll = math.sin(t * omega * 0.8) * (wave_h * 2.5)
    base_pitch = math.cos(t * omega * 1.1) * (wave_h * 1.2)
    state.vessel.heave = math.sin(t * omega) * (wave_h * 0.5)

    # 2. Efek operasi penangkapan ikan (selisih tegangan tali warp menyebabkan kapal miring)
    tension_diff = state.winch.tension_stbd_kg - state.winch.tension_port_kg
    heeling_from_winch = (tension_diff / 1000.0) * 1.8  # 1 ton selisih = ~1.8 derajat miring

    # 3. Efek beban total pada buritan (pitch ke belakang saat hauling berat)
    total_tension = state.winch.tension_port_kg + state.winch.tension_stbd_kg
    trim_from_trawl = +(total_tension / 5000.0) * 2.0

    state.vessel.roll = round(base_roll + heeling_from_winch, 2)
    state.vessel.pitch = round(base_pitch + trim_from_trawl, 2)