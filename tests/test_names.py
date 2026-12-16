"""Test predefined measurement names, legacy aliases, value lookup, and JSON serialization."""

import json

import pytest

import senml as fixture_senml


class TestSenmlNames:
    """Check public name labels and string-enum behavior."""

    def test_senmlnames_enums(self):
        """Preserve the predefined measurement-name labels."""
        assert fixture_senml.SenmlNames.FIXTURE_SENML_PRESSURE == "pressure"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ANGLE == "angle"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_LENGHT == "length"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_BREADTH == "breadth"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_HEIGHT == "height"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_WEIGHT == "weight"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_THICKNESS == "thickness"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_DISTANCE == "distance"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_AREA == "area"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_VOLUME == "volume"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_VELOCITY == "velocity"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ELECTRIC_CURRENT == "electricCurrent"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ELECTRIC_POTENTIAL == "electricPotential"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ELECTRIC_RESISTANCE == "electricResistance"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_TEMPERATURE == "temperature"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ILLUMINANCE == "illuminance"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ALTITUDE == "altitude"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ACCELERATIONX == "accelerationX"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ACCELERATIONY == "accelerationY"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_ACCELERATIONZ == "accelerationZ"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_HEADING == "heading"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_LONGITUDE == "longitude"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_LATTITUDE == "latitude"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_CARBONMONOXIDE == "carbonMonoxide"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_CARBONDIOXIDE == "carbonDioxide"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_SOUND == "sound"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_FREQUENCY == "frequency"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_BATTERYLEVEL == "batteryLevel"
        assert fixture_senml.SenmlNames.FIXTURE_SENML_HUMIDITY == "humidity"

    @pytest.mark.parametrize(
        ("legacy", "canonical"),
        [
            ("FIXTURE_SENML_LENGHT", "FIXTURE_SENML_LENGTH"),
            ("FIXTURE_SENML_LATTITUDE", "FIXTURE_SENML_LATITUDE"),
            ("FIXTURE_SENML_ACCELERATIONX", "FIXTURE_SENML_ACCELERATION_X"),
            ("FIXTURE_SENML_ACCELERATIONY", "FIXTURE_SENML_ACCELERATION_Y"),
            ("FIXTURE_SENML_ACCELERATIONZ", "FIXTURE_SENML_ACCELERATION_Z"),
            ("FIXTURE_SENML_BATTERYLEVEL", "FIXTURE_SENML_BATTERY_LEVEL"),
        ],
    )
    def test_legacy_names_remain_aliases(self, legacy, canonical):
        """Keep legacy spellings as aliases of their canonical measurement names."""
        assert fixture_senml.SenmlNames[legacy] is fixture_senml.SenmlNames[canonical]

    def test_name_lookup_and_json_serialization(self):
        """Look up measurement names by value and serialize them as JSON strings."""
        name = fixture_senml.SenmlNames("temperature")
        assert name is fixture_senml.SenmlNames.FIXTURE_SENML_TEMPERATURE
        assert str(name) == "temperature"
        assert json.loads(json.dumps({"n": name})) == {"n": "temperature"}
        with pytest.raises(ValueError):
            fixture_senml.SenmlNames("not-a-predefined-name")
