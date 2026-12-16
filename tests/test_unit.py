"""Test SenML unit labels, enum value lookup, and JSON serialization."""

import json

import pytest

import senml as fixture_senml


class TestSenmlUnits:
    """Check preserved unit labels and public value lookup."""

    def test_senmlunits_enums(self):  # pylint: disable=too-many-statements
        """Preserve the predefined SenML unit labels."""
        assert fixture_senml.SenmlUnits.SENML_UNIT_METER == "m"
        assert fixture_senml.SenmlUnits.SENML_UNIT_KILOGRAM == "kg"
        assert fixture_senml.SenmlUnits.SENML_UNIT_GRAM == "g"
        assert fixture_senml.SenmlUnits.SENML_UNIT_SECOND == "s"
        assert fixture_senml.SenmlUnits.SENML_UNIT_AMPERE == "A"
        assert fixture_senml.SenmlUnits.SENML_UNIT_KELVIN == "K"
        assert fixture_senml.SenmlUnits.SENML_UNIT_CANDELA == "cd"
        assert fixture_senml.SenmlUnits.SENML_UNIT_MOLE == "mol"
        assert fixture_senml.SenmlUnits.SENML_UNIT_HERTZ == "Hz"
        assert fixture_senml.SenmlUnits.SENML_UNIT_RADIAN == "rad"
        assert fixture_senml.SenmlUnits.SENML_UNIT_STERADIAN == "sr"
        assert fixture_senml.SenmlUnits.SENML_UNIT_NEWTON == "N"
        assert fixture_senml.SenmlUnits.SENML_UNIT_PASCAL == "Pa"
        assert fixture_senml.SenmlUnits.SENML_UNIT_JOULE == "J"
        assert fixture_senml.SenmlUnits.SENML_UNIT_WATT == "W"
        assert fixture_senml.SenmlUnits.SENML_UNIT_COULOMB == "C"
        assert fixture_senml.SenmlUnits.SENML_UNIT_VOLT == "V"
        assert fixture_senml.SenmlUnits.SENML_UNIT_VOLT_AMPERE == "VA"
        assert fixture_senml.SenmlUnits.SENML_UNIT_VOLT_AMPERE_REACTIVE == "var"
        assert fixture_senml.SenmlUnits.SENML_UNIT_FARAD == "F"
        assert fixture_senml.SenmlUnits.SENML_UNIT_OHM == "Ohm"
        assert fixture_senml.SenmlUnits.SENML_UNIT_SIEMENS == "S"
        assert fixture_senml.SenmlUnits.SENML_UNIT_WEBER == "Wb"
        assert fixture_senml.SenmlUnits.SENML_UNIT_TESLA == "T"
        assert fixture_senml.SenmlUnits.SENML_UNIT_HENRY == "H"
        assert fixture_senml.SenmlUnits.SENML_UNIT_DEGREES_CELSIUS == "Cel"
        assert fixture_senml.SenmlUnits.SENML_UNIT_LUMEN == "lm"
        assert fixture_senml.SenmlUnits.SENML_UNIT_LUX == "lx"
        assert fixture_senml.SenmlUnits.SENML_UNIT_BECQUEREL == "Bq"
        assert fixture_senml.SenmlUnits.SENML_UNIT_GRAY == "Gy"
        assert fixture_senml.SenmlUnits.SENML_UNIT_SIEVERT == "Sv"
        assert fixture_senml.SenmlUnits.SENML_UNIT_KATAL == "kat"
        assert fixture_senml.SenmlUnits.SENML_UNIT_SQUARE_METER == "m2"
        assert fixture_senml.SenmlUnits.SENML_UNIT_CUBIC_METER == "m3"
        assert fixture_senml.SenmlUnits.SENML_UNIT_LITER == "l"
        assert fixture_senml.SenmlUnits.SENML_UNIT_VELOCITY == "m/s"
        assert fixture_senml.SenmlUnits.SENML_UNIT_ACCELERATION == "m/s2"
        assert fixture_senml.SenmlUnits.SENML_UNIT_CUBIC_METER_PER_SECOND == "m3/s"
        assert fixture_senml.SenmlUnits.SENML_UNIT_LITER_PER_SECOND == "l/s"
        assert fixture_senml.SenmlUnits.SENML_UNIT_WATT_PER_SQUARE_METER == "W/m2"
        assert fixture_senml.SenmlUnits.SENML_UNIT_CANDELA_PER_SQUARE_METER == "cd/m2"
        assert fixture_senml.SenmlUnits.SENML_UNIT_BIT == "bit"
        assert fixture_senml.SenmlUnits.SENML_UNIT_BIT_PER_SECOND == "bit/s"
        assert fixture_senml.SenmlUnits.SENML_UNIT_DEGREES_LATITUDE == "lat"
        assert fixture_senml.SenmlUnits.SENML_UNIT_DEGREES_LONGITUDE == "lon"
        assert fixture_senml.SenmlUnits.SENML_UNIT_PH == "pH"
        assert fixture_senml.SenmlUnits.SENML_UNIT_DECIBEL == "dB"
        assert fixture_senml.SenmlUnits.SENML_UNIT_DECIBEL_RELATIVE_TO_1_W == "dBW"
        assert fixture_senml.SenmlUnits.SENML_UNIT_BEL == "Bspl"
        assert fixture_senml.SenmlUnits.SENML_UNIT_COUNTER == "count"
        assert fixture_senml.SenmlUnits.SENML_UNIT_RATIO == "//"
        assert fixture_senml.SenmlUnits.SENML_UNIT_RELATIVE_HUMIDITY == "%RH"
        assert fixture_senml.SenmlUnits.SENML_UNIT_PERCENTAGE_REMAINING_BATTERY_LEVEL == "%EL"
        assert fixture_senml.SenmlUnits.SENML_UNIT_SECONDS_REMAINING_BATTERY_LEVEL == "EL"
        assert fixture_senml.SenmlUnits.SENML_UNIT_EVENT_RATE_PER_SECOND == "1/s"
        assert fixture_senml.SenmlUnits.SENML_UNIT_EVENT_RATE_PER_MINUTE == "1/min"
        assert fixture_senml.SenmlUnits.SENML_UNIT_BPM == "beat/min"
        assert fixture_senml.SenmlUnits.SENML_UNIT_BEATS == "beats"
        assert fixture_senml.SenmlUnits.SENML_UNIT_SIEMENS_PER_METER == "S/m"

    @pytest.mark.parametrize(
        ("label", "member"),
        [
            ("mm", "SENML_UNIT_MILLIMETER"),
            ("kW", "SENML_UNIT_KILOWATT"),
            ("SLPM", "SENML_UNIT_STANDARD_LITERS_PER_MINUTE"),
            ("%", "SENML_UNIT_PERCENTAGE"),
        ],
    )
    def test_additional_unit_lookup(self, label, member):
        """Look up additional unit labels by their enum values."""
        assert fixture_senml.SenmlUnits(label) is fixture_senml.SenmlUnits[member]

    def test_unit_lookup_and_json_serialization(self):
        """Look up units by value and serialize them as JSON strings."""
        unit = fixture_senml.SenmlUnits("Cel")
        assert unit is fixture_senml.SenmlUnits.SENML_UNIT_DEGREES_CELSIUS
        assert str(unit) == "Cel"
        assert json.loads(json.dumps({"u": unit})) == {"u": "Cel"}
        with pytest.raises(ValueError):
            fixture_senml.SenmlUnits("not-a-predefined-unit")
