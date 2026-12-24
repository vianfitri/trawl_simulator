from state import SimState

def update_trawl_dynamics(state: SimState, dt: float):
    w = state.winch
    v = state.vessel
    t = state.trawl

    # 1. Update panjang tali warp berdasarkan perintah winch
    if not w.brake_engaged and abs(w.warp_speed_cmd) > 0.01:
        delta_len = w.warp_speed_cmd * 1.5 * dt  # kecepatan 1.5 m/s
        w.warp_port_len = max(10.0, min(600.0, w.warp_port_len + delta_len))
        w.warp_stbd_len = max(10.0, min(600.0, w.warp_stbd_len + delta_len))

    avg_warp = (w.warp_port_len + w.warp_stbd_len) / 2.0

    # 2. Estimasi kedalaman mulut jaring (headrope) & door spread
    speed_factor = max(0.5, v.speed_knots / 3.5)
    t.headrope_depth = min(state.env.water_depth - 5.0, avg_warp * 0.42 / speed_factor)
    t.door_spread = max(10.0, min(85.0, avg_warp * 0.28 * speed_factor))

    # 3. Hitung tegangan tali (tension) dipengaruhi kecepatan kapal & isi tangkapan (catch)
    drag_base = (v.speed_knots ** 2) * 120.0
    catch_drag = t.catch_percent * 18.0
    asymmetry_port = 1.0 + max(0.0, (w.warp_stbd_len - w.warp_port_len) * 0.02)
    asymmetry_stbd = 1.0 + max(0.0, (w.warp_port_len - w.warp_stbd_len) * 0.02)

    w.tension_port_kg = round((drag_base + catch_drag) * asymmetry_port, 1)
    w.tension_stbd_kg = round((drag_base + catch_drag) * asymmetry_stbd, 1)

    # 4. Simulasi akumulasi tangkapan saat jaring ditarik pada kecepatan ideal
    if 2.0 <= v.speed_knots <= 4.5 and t.catch_percent < 100.0:
        t.catch_percent = min(100.0, t.catch_percent + 0.05 * dt)