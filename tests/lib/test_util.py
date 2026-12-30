from skylines.lib.util import pressure_alt_to_qnh_alt


def test_pressure_alt_to_qnh_alt_rounds_near_integer():
    assert pressure_alt_to_qnh_alt(142, None) == 142
