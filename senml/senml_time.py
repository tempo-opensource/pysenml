"""SenML absolute and relative timestamp utilities."""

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
# Utility functions to help in adding timestamps and processing
# time in senml

import time


def senml_mktime() -> float:
    """Return Unix time without an ambiguous local-time conversion."""
    return time.time()


def senml_isabstime(senml_time: float) -> bool:
    """check if according to the rfc8428 is a time  is absolute or not

    Values less than 268,435,456 (2**28) represent time relative to the
    current time
    """
    return senml_time >= 268435456
