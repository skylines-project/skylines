def is_int(number):
    return isinstance(number, int)


def is_string(value):
    return isinstance(value, (bytes, str))


def is_unicode(value):
    return isinstance(value, str)


def is_bytes(value):
    return isinstance(value, bytes)
