import click

import math
import os
import sys

import shapefile
from skylines.database import db
from skylines.model import MountainWaveProject
from skylines.lib.string import isnumeric
from geoalchemy2.elements import WKTElement
from geoalchemy2.shape import from_shape
from shapely.geometry import LineString


def _shapefile_encoding(path):
    """Return the DBF text encoding GDAL would use for this shapefile.

    GDAL reads a .cpg file when present, otherwise the language driver byte
    in the DBF header. ArcGIS and GDAL write 0x57 by default, which GDAL
    treats as Latin-1. pyshp ignores both and assumes UTF-8.
    """
    base, ext = os.path.splitext(path)
    if ext.lower() not in (".shp", ".shx", ".dbf", ".cpg"):
        base = path

    for cpg_path in (base + ".cpg", base + ".CPG"):
        if os.path.isfile(cpg_path):
            with open(cpg_path, "rb") as cpg_file:
                label = cpg_file.read().strip()
            if label:
                if sys.version_info[0] >= 3:
                    label = label.decode("ascii", "replace")
                return label

    return "latin-1"


def _as_text(value):
    if value is None:
        return ""
    if sys.version_info[0] == 2 and isinstance(value, str):
        value = value.decode("utf-8")
    return value.strip()


# MountainWaveProject.country_code holds two characters. The MWP shapefile
# stores ISO 3166-1 alpha-3 codes such as DEU, FRA, ITA and ROU.
_ALPHA3_TO_ALPHA2 = {
    "ABW": "AW",
    "AFG": "AF",
    "AGO": "AO",
    "AIA": "AI",
    "ALA": "AX",
    "ALB": "AL",
    "AND": "AD",
    "ARE": "AE",
    "ARG": "AR",
    "ARM": "AM",
    "ASM": "AS",
    "ATA": "AQ",
    "ATF": "TF",
    "ATG": "AG",
    "AUS": "AU",
    "AUT": "AT",
    "AZE": "AZ",
    "BDI": "BI",
    "BEL": "BE",
    "BEN": "BJ",
    "BES": "BQ",
    "BFA": "BF",
    "BGD": "BD",
    "BGR": "BG",
    "BHR": "BH",
    "BHS": "BS",
    "BIH": "BA",
    "BLM": "BL",
    "BLR": "BY",
    "BLZ": "BZ",
    "BMU": "BM",
    "BOL": "BO",
    "BRA": "BR",
    "BRB": "BB",
    "BRN": "BN",
    "BTN": "BT",
    "BVT": "BV",
    "BWA": "BW",
    "CAF": "CF",
    "CAN": "CA",
    "CCK": "CC",
    "CHE": "CH",
    "CHL": "CL",
    "CHN": "CN",
    "CIV": "CI",
    "CMR": "CM",
    "COD": "CD",
    "COG": "CG",
    "COK": "CK",
    "COL": "CO",
    "COM": "KM",
    "CPV": "CV",
    "CRI": "CR",
    "CUB": "CU",
    "CUW": "CW",
    "CXR": "CX",
    "CYM": "KY",
    "CYP": "CY",
    "CZE": "CZ",
    "DEU": "DE",
    "DJI": "DJ",
    "DMA": "DM",
    "DNK": "DK",
    "DOM": "DO",
    "DZA": "DZ",
    "ECU": "EC",
    "EGY": "EG",
    "ERI": "ER",
    "ESH": "EH",
    "ESP": "ES",
    "EST": "EE",
    "ETH": "ET",
    "FIN": "FI",
    "FJI": "FJ",
    "FLK": "FK",
    "FRA": "FR",
    "FRO": "FO",
    "FSM": "FM",
    "GAB": "GA",
    "GBR": "GB",
    "GEO": "GE",
    "GGY": "GG",
    "GHA": "GH",
    "GIB": "GI",
    "GIN": "GN",
    "GLP": "GP",
    "GMB": "GM",
    "GNB": "GW",
    "GNQ": "GQ",
    "GRC": "GR",
    "GRD": "GD",
    "GRL": "GL",
    "GTM": "GT",
    "GUF": "GF",
    "GUM": "GU",
    "GUY": "GY",
    "HKG": "HK",
    "HMD": "HM",
    "HND": "HN",
    "HRV": "HR",
    "HTI": "HT",
    "HUN": "HU",
    "IDN": "ID",
    "IMN": "IM",
    "IND": "IN",
    "IOT": "IO",
    "IRL": "IE",
    "IRN": "IR",
    "IRQ": "IQ",
    "ISL": "IS",
    "ISR": "IL",
    "ITA": "IT",
    "JAM": "JM",
    "JEY": "JE",
    "JOR": "JO",
    "JPN": "JP",
    "KAZ": "KZ",
    "KEN": "KE",
    "KGZ": "KG",
    "KHM": "KH",
    "KIR": "KI",
    "KNA": "KN",
    "KOR": "KR",
    "KWT": "KW",
    "LAO": "LA",
    "LBN": "LB",
    "LBR": "LR",
    "LBY": "LY",
    "LCA": "LC",
    "LIE": "LI",
    "LKA": "LK",
    "LSO": "LS",
    "LTU": "LT",
    "LUX": "LU",
    "LVA": "LV",
    "MAC": "MO",
    "MAF": "MF",
    "MAR": "MA",
    "MCO": "MC",
    "MDA": "MD",
    "MDG": "MG",
    "MDV": "MV",
    "MEX": "MX",
    "MHL": "MH",
    "MKD": "MK",
    "MLI": "ML",
    "MLT": "MT",
    "MMR": "MM",
    "MNE": "ME",
    "MNG": "MN",
    "MNP": "MP",
    "MOZ": "MZ",
    "MRT": "MR",
    "MSR": "MS",
    "MTQ": "MQ",
    "MUS": "MU",
    "MWI": "MW",
    "MYS": "MY",
    "MYT": "YT",
    "NAM": "NA",
    "NCL": "NC",
    "NER": "NE",
    "NFK": "NF",
    "NGA": "NG",
    "NIC": "NI",
    "NIU": "NU",
    "NLD": "NL",
    "NOR": "NO",
    "NPL": "NP",
    "NRU": "NR",
    "NZL": "NZ",
    "OMN": "OM",
    "PAK": "PK",
    "PAN": "PA",
    "PCN": "PN",
    "PER": "PE",
    "PHL": "PH",
    "PLW": "PW",
    "PNG": "PG",
    "POL": "PL",
    "PRI": "PR",
    "PRK": "KP",
    "PRT": "PT",
    "PRY": "PY",
    "PSE": "PS",
    "PYF": "PF",
    "QAT": "QA",
    "REU": "RE",
    "ROU": "RO",
    "RUS": "RU",
    "RWA": "RW",
    "SAU": "SA",
    "SDN": "SD",
    "SEN": "SN",
    "SGP": "SG",
    "SGS": "GS",
    "SHN": "SH",
    "SJM": "SJ",
    "SLB": "SB",
    "SLE": "SL",
    "SLV": "SV",
    "SMR": "SM",
    "SOM": "SO",
    "SPM": "PM",
    "SRB": "RS",
    "SSD": "SS",
    "STP": "ST",
    "SUR": "SR",
    "SVK": "SK",
    "SVN": "SI",
    "SWE": "SE",
    "SWZ": "SZ",
    "SXM": "SX",
    "SYC": "SC",
    "SYR": "SY",
    "TCA": "TC",
    "TCD": "TD",
    "TGO": "TG",
    "THA": "TH",
    "TJK": "TJ",
    "TKL": "TK",
    "TKM": "TM",
    "TLS": "TL",
    "TON": "TO",
    "TTO": "TT",
    "TUN": "TN",
    "TUR": "TR",
    "TUV": "TV",
    "TWN": "TW",
    "TZA": "TZ",
    "UGA": "UG",
    "UKR": "UA",
    "UMI": "UM",
    "URY": "UY",
    "USA": "US",
    "UZB": "UZ",
    "VAT": "VA",
    "VCT": "VC",
    "VEN": "VE",
    "VGB": "VG",
    "VIR": "VI",
    "VNM": "VN",
    "VUT": "VU",
    "WLF": "WF",
    "WSM": "WS",
    "YEM": "YE",
    "ZAF": "ZA",
    "ZMB": "ZM",
    "ZWE": "ZW",
}


def _country_code(country):
    """Return a two-letter country code, or None when it cannot be stored."""
    code = _as_text(country).upper()
    if len(code) == 2 and code.isalpha():
        return code
    return _ALPHA3_TO_ALPHA2.get(code)


def _as_float(value):
    # GDAL GetFieldAsDouble returns 0.0 for empty numeric fields.
    if value is None or value == "":
        return 0.0
    return float(value)


def _field_map(record):
    fields = {}
    for key, value in record.as_dict().items():
        fields[key.lower()] = value
    return fields


def _read_features(path):
    encoding = _shapefile_encoding(path)
    try:
        reader = shapefile.Reader(path, encoding=encoding)
    except Exception as exc:
        raise click.ClickException(
            "Could not read shapefile '{}': {}".format(path, exc)
        )

    try:
        features = []
        for index in range(len(reader)):
            record = reader.record(index)
            if record is None:
                # Deleted DBF rows are skipped, matching the GDAL shapefile driver.
                continue
            features.append((record, reader.shape(index)))
        return features
    except click.ClickException:
        raise
    except Exception as exc:
        raise click.ClickException(
            "Could not read shapefile '{}': {}".format(path, exc)
        )
    finally:
        reader.close()


class MWP(object):
    """Import data from the Mountain Wave Project"""

    def run(self, center_shapefile, extend_shapefile):
        center_features = _read_features(center_shapefile)
        extend_features = _read_features(extend_shapefile)

        # it seems we have some data in the files. clear mwp table first
        db.session.query(MountainWaveProject).delete()

        j = 0
        for i, (center_record, location_shape) in enumerate(center_features):
            fields = _field_map(center_record)

            name = _as_text(fields.get("name"))
            country = _as_text(fields.get("country"))
            vertical_value = _as_float(fields.get("verticalve"))
            synoptical = _as_text(fields.get("synoptical"))

            if _as_text(fields.get("mainwinddi")) != "None":
                main_wind_direction = _as_text(fields.get("mainwinddi"))
            else:
                main_wind_direction = None

            additional = _as_text(fields.get("additional"))
            source = _as_text(fields.get("source"))
            remark1 = _as_text(fields.get("remark1"))
            remark2 = _as_text(fields.get("remark2"))
            orientation = _as_float(fields.get("orientatio"))
            rotor_height = _as_text(fields.get("rotorheigh"))
            weather_dir = self.parse_wind_direction(main_wind_direction)
            location_x, location_y = location_shape.points[0]

            if i < len(extend_features):
                extend_record, axis_shape = extend_features[i]
                axis_fields = _field_map(extend_record)
                axis_length = _as_float(axis_fields.get("shape_leng"))
                axis = LineString(axis_shape.points).wkt
            else:
                axis_length = None
                axis = None

            wave = MountainWaveProject()
            wave.name = name
            wave.country_code = _country_code(country)
            wave.vertical = vertical_value
            wave.synoptical = synoptical
            wave.main_wind_direction = main_wind_direction
            wave.additional = additional
            wave.source = source
            wave.remark1 = remark1
            wave.remark2 = remark2
            wave.orientation = orientation
            wave.rotor_height = rotor_height
            wave.weather_dir = weather_dir
            wave.axis = WKTElement(axis, srid=4326)
            wave.axis_length = axis_length
            wave.location = WKTElement(
                "POINT ({} {})".format(location_x, location_y), srid=4326
            )
            wave.ellipse = self.ellipse(
                axis_length / 2,
                axis_length / 8,
                -orientation,
                location_x,
                location_y,
            )

            db.session.add(wave)

            if (i + 1) % 100 == 0:
                print("inserting geometry " + str(i + 1))

            j += 1

        db.session.commit()

        print("added " + str(j) + " waves")

    def ellipse(self, ra, rb, ang, x0, y0, Nb=50):
        """
        ra - major axis length
        rb - minor axis length
        ang - angle
        x0,y0 - position of centre of ellipse
        Nb - No. of points that make an ellipse

        based on matlab code ellipse.m written by D.G. Long,
        Brigham Young University, based on the
        CIRCLES.m original
        written by Peter Blattner, Institute of Microtechnology,
        University of
        Neuchatel, Switzerland, blattner@imt.unine.ch
        """

        def xfrange(start, stop, steps):
            step = (stop - start) / steps
            while start < stop:
                yield start
                start += step

        xpos, ypos = x0, y0
        radm, radn = ra, rb
        an = math.radians(ang)

        co, si = math.cos(an), math.sin(an)

        X = []
        Y = []

        for the in xfrange(0, 2 * math.pi, Nb):
            X.append(radm * math.cos(the) * co - si * radn * math.sin(the) + xpos)
            Y.append(radm * math.cos(the) * si + co * radn * math.sin(the) + ypos)

        # Convert the coordinate into a list of tuples
        coordinates = zip(X, Y)

        # Create a shapely LineString object from the coordinates
        linestring = LineString(coordinates)

        # Save the new path as WKB
        ellipse = from_shape(linestring, srid=4326)

        return ellipse

    def parse_wind_direction(self, direction):
        if not direction:
            return None

        if isnumeric(direction):
            return float(direction)

        direction = direction.upper().replace("O", "E")

        if direction == "N":
            return 0
        elif direction == "NNE":
            return 22.5
        elif direction == "NE":
            return 45
        elif direction == "ENE":
            return 67.5
        elif direction == "E":
            return 90
        elif direction == "ESE":
            return 112.5
        elif direction == "SE":
            return 135
        elif direction == "SSE":
            return 157.5
        elif direction == "S":
            return 180
        elif direction == "SSW":
            return 202.5
        elif direction == "SW":
            return 225
        elif direction == "WSW":
            return 247.5
        elif direction == "W":
            return 270
        elif direction == "WNW":
            return 292.5
        elif direction == "NW":
            return 315
        elif direction == "NNW":
            return 337.5
        else:
            return None


mwp_command = click.Command(
    "mwp",
    callback=MWP().run,
    help=MWP.__doc__,
    params=[
        click.Argument(["center_shapefile"], metavar="MountainWaveCenterP.shp"),
        click.Argument(["extend_shapefile"], metavar="MountainWaveExtend.shp"),
    ],
)
