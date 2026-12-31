from collections import namedtuple

Unit = namedtuple("Unit", ["name", "factor", "format", "decimal_places"])

DISTANCE_UNITS = (
    Unit("m", 1, "{0:.{1}f}", 0),
    Unit("km", 1 / 1000.0, "{0:.{1}f}", 0),
    Unit("NM", 1 / 1852.0, "{0:.{1}f}", 0),
    Unit("mi", 1 / 1609.34, "{0:.{1}f}", 0),
)

SPEED_UNITS = (
    Unit("m/s", 1, "{0:.{1}f}", 1),
    Unit("km/h", 3.6, "{0:.{1}f}", 1),
    Unit("kt", 1.94384449, "{0:.{1}f}", 1),
    Unit("mph", 2.23693629, "{0:.{1}f}", 1),
)

LIFT_UNITS = (
    Unit("m/s", 1, "{0:.{1}f}", 1),
    Unit("kt", 1.94384449, "{0:.{1}f}", 1),
    Unit("ft/min", 1 * 196.850394, "{0:.{1}f}", 0),
)

ALTITUDE_UNITS = (
    Unit("m", 1, "{0:.{1}f}", 0),
    Unit("ft", 3.280839895, "{0:.{1}f}", 0),
)
