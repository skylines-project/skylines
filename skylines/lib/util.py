def pressure_alt_to_qnh_alt(altitude, qnh):
    if qnh is None:
        qnh = 1013.25

    k1 = 0.190263
    inv_k1 = 1.0 / 0.190263
    k2 = 8.417286e-5
    inv_k2 = 1.0 / 8.417286e-5

    static_pressure = ((1013.25 ** k1) - k2 * altitude) ** inv_k1

    return int(round((qnh ** k1 - static_pressure ** k1) * inv_k2))
