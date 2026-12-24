def add_checksum(sentence_body: str) -> str:
    csum = 0
    for ch in sentence_body:
        csum ^= ord(ch)
    return f"${sentence_body}*{csum:02X}\r\n"

def _deg_to_nmea_lat(lat: float) -> tuple[str, str]:
    hemi = "N" if lat >= 0 else "S"
    lat = abs(lat)
    d = int(lat)
    m = (lat - d) * 60.0
    return f"{d:02d}{m:07.4f}", hemi

def _deg_to_nmea_lon(lon: float) -> tuple[str, str]:
    hemi = "E" if lon >= 0 else "W"
    lon = abs(lon)
    d = int(lon)
    m = (lon - d) * 60.0
    return f"{d:03d}{m:07.4f}", hemi

def build_nmea_batch(state) -> str:
    lat_str, lat_h = _deg_to_nmea_lat(state.vessel.lat)
    lon_str, lon_h = _deg_to_nmea_lon(state.vessel.lon)

    # 1. Posisi & Kecepatan (GPRMC - disederhanakan)
    rmc = add_checksum(
        f"GPRMC,120000,A,{lat_str},{lat_h},{lon_str},{lon_h},{state.vessel.speed_knots:.1f},{state.vessel.heading:.1f},231226,,,A"
    )
    # 2. Heading (HEHDT)
    hdt = add_checksum(f"HEHDT,{state.vessel.heading:.1f},T")
    # 3. Kedalaman Laut (SDDPT)
    dpt = add_checksum(f"SDDPT,{state.env.water_depth:.1f},0.0")
    # 4. Suhu Air (YXMTW)
    mtw = add_checksum(f"YXMTW,{state.env.water_temp:.1f},C")
    # 5. Geometri Jaring (PSIMP)
    psimp = add_checksum(
        f"PSIMP,TRL,{state.trawl.door_spread:.1f},{state.trawl.headrope_depth:.1f},"
        f"{state.trawl.wing_opening:.1f},{state.trawl.catch_percent:.1f}"
    )
    # 6. Warp Kiri/Kanan & Tension (PTSAL custom untuk panel)
    ptsal = add_checksum(
        f"PTSAL,{state.winch.warp_port_len:.1f},{state.winch.warp_stbd_len:.1f},"
        f"{state.winch.tension_port_kg:.0f},{state.winch.tension_stbd_kg:.0f}"
    )
    return rmc + hdt + dpt + mtw + psimp + ptsal