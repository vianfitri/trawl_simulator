def calc_nmea_checksum(sentence_body: str) -> str:
    """Menghitung checksum XOR 8-bit standar NMEA 0183 (tanpa '$' dan '*')."""
    csum = 0
    for ch in sentence_body:
        csum ^= ord(ch)
    return f"{csum:02X}"


def build_nmea_sentence(sentence_body: str) -> str:
    """Membungkus isi kalimat dengan '$', '*CSUM', dan CRLF."""
    csum = calc_nmea_checksum(sentence_body)
    return f"${sentence_body}*{csum}\r\n"


def parse_nmea_sentence(raw_line: str):
    """
    Memvalidasi checksum dan memecah kalimat NMEA 0183.
    Mengembalikan tuple (talker_formatter, list_fields) atau None jika rusak.
    """
    line = raw_line.strip()
    if not line.startswith("$") or "*" not in line:
        return None

    body, recv_csum = line[1:].rsplit("*", 1)
    if len(recv_csum) != 2:
        return None

    expected_csum = calc_nmea_checksum(body)
    if recv_csum.upper() != expected_csum:
        return None  # Paket korup di jaringan, abaikan

    parts = body.split(",")
    return parts[0], parts[1:]

def format_nmea_coord(raw_val: str, hemi: str, is_lon: bool = False) -> str:
    """Konversi format NMEA (DDMM.MMMM / DDDMM.MMMM) ke tampilan 'DD° MM.MMM'."""
    if not raw_val or not hemi:
        return "000° 0.000" if is_lon else "00° 0.000"
    try:
        deg_len = 3 if is_lon else 2
        deg = raw_val[:deg_len]
        minutes = float(raw_val[deg_len:])
        return f"{deg}° {minutes:06.3f}"
    except ValueError:
        return "000° 0.000" if is_lon else "00° 0.000"