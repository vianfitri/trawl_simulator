from state import SimState

def update_trawl_dynamics(state: SimState, dt: float):
    w = state.winch
    v = state.vessel
    t = state.trawl

    winch_speed_mps = 1.5  # kecepatan gulung winch 1.5 m/s

    # 1. Update panjang tali warp secara independen
    if not w.brake_port and abs(w.warp_port_cmd) > 0.01:
        w.warp_port_len = max(10.0, min(600.0, w.warp_port_len + w.warp_port_cmd * winch_speed_mps * dt))

    if not w.brake_stbd and abs(w.warp_stbd_cmd) > 0.01:
        w.warp_stbd_len = max(10.0, min(600.0, w.warp_stbd_len + w.warp_stbd_cmd * winch_speed_mps * dt))

    avg_warp = (w.warp_port_len + w.warp_stbd_len) / 2.0
    warp_diff = abs(w.warp_port_len - w.warp_stbd_len)

    # 2. Estimasi kedalaman mulut jaring & door spread (sedikit menyempit jika terlalu asimetris)
    speed_factor = max(0.5, v.speed_knots / 3.5)
    t.headrope_depth = min(state.env.water_depth - 5.0, avg_warp * 0.42 / speed_factor)
    asymmetry_penalty = max(0.65, 1.0 - (warp_diff * 0.008))
    t.door_spread = max(10.0, min(85.0, avg_warp * 0.28 * speed_factor * asymmetry_penalty))

    # 3. Tegangan tali (tension): sisi dengan tali lebih pendek menanggung beban lebih berat
    drag_base = (v.speed_knots ** 2) * 120.0
    catch_drag = t.catch_percent * 18.0
    asymmetry_port = 1.0 + max(0.0, (w.warp_stbd_len - w.warp_port_len) * 0.025)
    asymmetry_stbd = 1.0 + max(0.0, (w.warp_port_len - w.warp_stbd_len) * 0.025)

    w.tension_port_kg = round((drag_base + catch_drag) * asymmetry_port, 1)
    w.tension_stbd_kg = round((drag_base + catch_drag) * asymmetry_stbd, 1)

    # 4. Simulasi akumulasi tangkapan saat kecepatan ideal
    if 2.0 <= v.speed_knots <= 4.5 and t.catch_percent < 100.0:
        t.catch_percent = min(100.0, t.catch_percent + 0.05 * dt)