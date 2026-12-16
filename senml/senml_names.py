"""SenML sensor and measurement names."""

# _  __  ____    _   _
# | |/ / |  _ \  | \ | |
# | ' /  | |_) | |  \| |
# | . \  |  __/  | |\  |
# |_|\_\ |_|     |_| \_|
#
# (c) 2018 KPN
# License: MIT license.
# Author: Jan Bogaerts
#
# sensor names

from enum import StrEnum


class SenmlNames(StrEnum):
    """Known sensor and measurement names used by fixtures."""

    FIXTURE_SENML_PRESSURE = "pressure"
    FIXTURE_SENML_ANGLE = "angle"
    FIXTURE_SENML_LENGHT = "length"
    FIXTURE_SENML_LENGTH = "length"
    FIXTURE_SENML_BREADTH = "breadth"
    FIXTURE_SENML_HEIGHT = "height"
    FIXTURE_SENML_WEIGHT = "weight"
    FIXTURE_SENML_THICKNESS = "thickness"
    FIXTURE_SENML_DISTANCE = "distance"
    FIXTURE_SENML_AREA = "area"
    FIXTURE_SENML_VOLUME = "volume"
    FIXTURE_SENML_VELOCITY = "velocity"
    FIXTURE_SENML_ELECTRIC_CURRENT = "electricCurrent"
    FIXTURE_SENML_ELECTRIC_POTENTIAL = "electricPotential"
    FIXTURE_SENML_ELECTRIC_RESISTANCE = "electricResistance"
    FIXTURE_SENML_TEMPERATURE = "temperature"
    FIXTURE_SENML_ILLUMINANCE = "illuminance"
    FIXTURE_SENML_ALTITUDE = "altitude"
    FIXTURE_SENML_ACCELERATIONX = "accelerationX"
    FIXTURE_SENML_ACCELERATION_X = "accelerationX"
    FIXTURE_SENML_ACCELERATIONY = "accelerationY"
    FIXTURE_SENML_ACCELERATION_Y = "accelerationY"
    FIXTURE_SENML_ACCELERATIONZ = "accelerationZ"
    FIXTURE_SENML_ACCELERATION_Z = "accelerationZ"
    FIXTURE_SENML_HEADING = "heading"
    FIXTURE_SENML_LONGITUDE = "longitude"
    FIXTURE_SENML_LATTITUDE = "latitude"
    FIXTURE_SENML_LATITUDE = "latitude"
    FIXTURE_SENML_CARBONMONOXIDE = "carbonMonoxide"
    FIXTURE_SENML_CARBONDIOXIDE = "carbonDioxide"
    FIXTURE_SENML_SOUND = "sound"
    FIXTURE_SENML_FREQUENCY = "frequency"
    FIXTURE_SENML_BATTERYLEVEL = "batteryLevel"
    FIXTURE_SENML_BATTERY_LEVEL = "batteryLevel"
    FIXTURE_SENML_BATTERY_VOLTAGE = "batteryVoltage"
    FIXTURE_SENML_BATTERY_LEVEL_LOW = "batteryLevelLow"
    FIXTURE_SENML_HUMIDITY = "humidity"
    FIXTURE_SENML_POWER_REAL = "powerReal"
    FIXTURE_SENML_POWER_APPARENT = "powerApparent"
    FIXTURE_SENML_POWER_REACTIVE = "powerReactive"
    FIXTURE_SENML_POWER_FACTOR = "powerFactor"
    FIXTURE_SENML_CO_CONCENTRATION = "COConcentration"
    FIXTURE_SENML_CO2_CONCENTRATION = "CO2Concentration"
    FIXTURE_SENML_RADIUS = "radius"
    FIXTURE_SENML_COMPASS_X = "compassX"
    FIXTURE_SENML_COMPASS_Y = "compassY"
    FIXTURE_SENML_COMPASS_Z = "compassZ"
    FIXTURE_SENML_READ_SWITCH = "readSwitch"
    FIXTURE_SENML_PRESENCE = "presence"
    FIXTURE_SENML_COUNTER = "counter"
    FIXTURE_SENML_URL = "url"
    FIXTURE_SENML_TOKEN = "token"
    FIXTURE_SENML_FIRMWARE = "firmware"
    FIXTURE_SENML_FLOW = "flow"
    FIXTURE_SENML_O2_CONCENTRATION = "O2Concentration"
    FIXTURE_SENML_STATE = "state"
