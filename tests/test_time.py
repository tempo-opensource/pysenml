"""Test the Unix reference clock and the threshold between relative and absolute SenML times."""

import pytest

from senml import senml_isabstime, senml_mktime


class TestSenmlTime:
    """Use Unix time directly, independent of local-time and DST conversion."""

    def test_reference_time_comes_from_unix_clock(self, monkeypatch):
        """Read the Unix clock directly without losing fractional seconds."""
        monkeypatch.setattr("senml.senml_time.time.time", lambda: 1_700_000_000.25)

        assert senml_mktime() == 1_700_000_000.25

    @pytest.mark.parametrize(
        ("timestamp", "expected"),
        [(-5, False), (0, False), (2**28 - 1, False), (2**28, True)],
    )
    def test_absolute_time_threshold(self, timestamp, expected):
        """Classify timestamps at the relative-to-absolute boundary."""
        assert senml_isabstime(timestamp) is expected
