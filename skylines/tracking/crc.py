import struct
from binascii import crc_hqx


def calc_crc(data):
    assert len(data) >= 16

    crc = crc_hqx(data[:4], 0)
    crc = crc_hqx(b"\0\0", crc)
    crc = crc_hqx(data[6:], crc)
    return crc


def check_crc(data):
    assert len(data) >= 16

    crc1 = calc_crc(data)
    crc2 = struct.unpack_from("!H", data, 4)[0]
    return crc1 == crc2


def set_crc(data):
    assert len(data) >= 16

    crc = calc_crc(data)
    return data[:4] + struct.pack("!H", crc) + data[6:]
