"""Test pack ingestion, base compression, independent extension, mutation, and resolution."""

# pylint: disable=too-many-lines

import json
from unittest.mock import patch

import cbor2
import pytest
from pydantic_core import ValidationError

from senml import SenmlNames, SenmlPack, SenmlRecord, SenmlResolved, SenmlUnits, senml_pb2


class TestSenmlPack:  # pylint: disable=too-many-public-methods
    """Check packed ingestion, base resolution, extension, and mutation."""

    @pytest.mark.parametrize("empty", [False, True])
    def test_failed_packing_does_not_commit_bases_or_records(self, empty):
        """Leave stored records, active bases, and the reference clock unchanged after packing fails."""
        pack = SenmlPack(base_value=10, base_name="site/")
        if not empty:
            pack.append(SenmlRecord(name="site/first", value=11))
        before = pack.to_list()
        record = SenmlRecord(name="site/invalid", base_value=20.0, value=10**400)
        with pytest.raises(OverflowError):
            pack.append(record)
        assert pack.to_list() == before
        if empty:
            assert pack._nowish is None  # pylint: disable=protected-access
        pack.append(SenmlRecord(name="site/next", value=23))
        assert pack[-1].value == 13
        assert pack.resolve_list()[-1]["v"] == 23

    @pytest.mark.parametrize(
        "field", ["name", "unit", "base_name", "base_unit", "content_type", "base_content_type"]
    )
    def test_invalid_metadata_append_leaves_pack_unchanged(self, field):
        """Reject mutated metadata without affecting the next valid append."""
        pack = SenmlPack(base_name="site/", base_value=10)
        pack.append(SenmlRecord(name="site/first", value=11))
        before = pack.to_list()
        record = SenmlRecord(name="site/invalid", base_value=20, value=22)
        setattr(record, field, float("nan"))
        with pytest.raises(TypeError, match="SenML field"):
            pack.append(record)
        assert pack.to_list() == before
        pack.append(SenmlRecord(name="site/next", value=23))
        assert pack.resolve_list()[-1]["v"] == 23

    @pytest.mark.parametrize("version", [5, 10, None])
    def test_resolved_pack_versions_survive_record_parsing(self, version):
        """Preserve non-default versions when resolved pack records are parsed again."""
        pack = SenmlPack(base_version=version)
        pack.append(SenmlRecord(name="first", value=1))
        pack.append(SenmlRecord(name="second", value=2))
        for data in pack.resolve_list():
            resolved = SenmlResolved.from_dict(data)
            assert resolved.to_dict() == data
            assert ("bver" in data) is (version == 5)

    @pytest.mark.parametrize("measurement", [True, "text", b"binary"])
    @pytest.mark.parametrize("base", [float("nan"), float("inf"), float("-inf")])
    def test_resolve_rejects_unused_nonfinite_base(self, measurement, base):
        """Reject non-finite bases even when a nonnumeric measurement does not use them."""
        pack = SenmlPack(base_value=base)
        pack.append(SenmlRecord(value=measurement))
        with pytest.raises(ValueError, match="must be finite"):
            pack.resolve_json()

    @pytest.mark.parametrize(
        "serializer",
        [
            "to_list",
            "to_json",
            "to_cbor",
            "to_protobuf",
            "to_protobuf_binary",
            "resolve_list",
            "resolve_json",
        ],
    )
    def test_all_serializers_reject_mutated_conflicting_versions(self, serializer):
        """Reject mixed versions introduced by mutation in every pack output path."""
        pack = SenmlPack()
        pack.append(SenmlRecord(value=1))
        pack.append(SenmlRecord(value=2))
        pack[1].base_version = 5
        with pytest.raises(ValueError, match="same base version"):
            getattr(pack, serializer)()

    @pytest.mark.parametrize(
        "field", ["base_value", "base_sum", "base_time", "sum", "time", "update_time"]
    )
    @pytest.mark.parametrize("value", [True, "invalid"])
    def test_resolve_rejects_original_invalid_numeric_fields(self, field, value):
        """Validate original numeric fields before resolution can discard or reinterpret them."""
        pack = SenmlPack()
        pack.append(SenmlRecord(value=1))
        setattr(pack[0], field, value)
        with pytest.raises(TypeError, match="must be numeric"):
            pack.resolve_json()

    def test_extend_uses_rfc_default_version(self):
        """Use RFC 8428 version 10 when an independent source omits its version."""
        source = SenmlPack()
        source.append(SenmlRecord(name="sensor", value=1))
        destination = SenmlPack(base_version=10)
        destination.extend(source)
        assert destination.to_list()[0]["bver"] == 10
        assert source.to_list() == [{"n": "sensor", "v": 1}]
        assert destination.resolve_list()[0]["v"] == 1

    @pytest.mark.parametrize("operation", ["append", "append_dict", "extend"])
    def test_mixed_pack_versions_are_rejected(self, operation):
        """Reject appends and extensions that mix SenML versions."""
        pack = SenmlPack(base_version=5)
        pack.append(SenmlRecord(value=1))
        with pytest.raises(ValueError, match="same base version"):
            if operation == "append":
                pack.append(SenmlRecord(base_version=10, value=2))
            elif operation == "append_dict":
                pack.append_dict({"bver": 10, "v": 2})
            else:
                source = SenmlPack()
                source.append(SenmlRecord(value=2))
                pack.extend(source)
        assert len(pack) == 1

    def test_resolve_rejects_mutated_unsupported_version(self):
        """Reject unsupported versions introduced through stored-record mutation."""
        pack = SenmlPack()
        pack.append(SenmlRecord(value=1))
        pack[0].base_version = 99
        with pytest.raises(ValueError, match="Unsupported SenML base version"):
            pack.resolve_list()

    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
    @pytest.mark.parametrize("field", ["value", "sum", "base_value", "base_sum"])
    def test_pack_serialization_rejects_nonfinite_measurements(self, value, field):
        """Reject non-finite measurements and bases in raw and resolved JSON."""
        pack = SenmlPack()
        pack.append(SenmlRecord(**{field: value}))
        with pytest.raises(ValueError, match="must be finite"):
            pack.to_json()
        with pytest.raises(ValueError, match="must be finite"):
            pack.resolve_json()

    @pytest.mark.parametrize("mapping", [SenmlPack.cbor_mappings, SenmlPack.protobuf_mappings])
    def test_resolve_list_uses_selected_mapping(self, mapping):
        """Apply the requested field-name mapping to resolved records."""
        pack = SenmlPack()
        pack.extend_list([{"n": "sensor", "bt": 1_700_000_000, "v": 2}])

        assert pack.resolve_list(name_mappings=mapping) == [
            {mapping["n"]: "sensor", mapping["v"]: 2, mapping["t"]: 1_700_000_000}
        ]

    @pytest.mark.parametrize(
        ("record", "expected"),
        [
            ({"bv": 10}, {"v": 10}),
            ({"bs": 100}, {"s": 100}),
            ({"bv": 10, "bs": 100}, {"v": 10, "s": 100}),
            ({"bv": 0, "bs": 0}, {"v": 0, "s": 0}),
            ({"bv": 10, "vb": False}, {"vb": False}),
        ],
    )
    def test_resolve_base_only_measurements(self, record, expected):
        """Resolve numeric bases when the corresponding local measurements are absent."""
        pack = SenmlPack()
        pack.extend_list([{"n": "sensor", "bt": 1_700_000_000, **record}])

        assert pack.resolve_list() == [{"n": "sensor", "t": 1_700_000_000, **expected}]

    @pytest.mark.parametrize(
        "loader",
        ["dict", "json-record", "list", "json-pack", "cbor", "protobuf", "broker", "extend"],
    )
    def test_loaders_preserve_packed_offsets(self, loader):
        """Ingest packed offsets without subtracting their numeric or time bases again."""
        records = [
            {
                "bn": "site/",
                "bt": 1_700_000_000,
                "bv": 10,
                "bs": 100,
                "n": "site/sensor",
                "v": 2,
                "s": 5,
                "t": 3,
            },
            {"n": "next", "v": 0, "s": 0, "t": 4},
        ]
        pack = SenmlPack()
        if loader == "dict":
            for record in records:
                pack.append_dict(record)
        elif loader == "json-record":
            for record in records:
                pack.append_json(json.dumps(record))
        elif loader == "list":
            pack.extend_list(records)
        elif loader == "json-pack":
            pack.extend_json(json.dumps(records))
        elif loader == "cbor":
            mapped = [
                SenmlRecord.from_dict(record).to_dict(SenmlPack.cbor_mappings) for record in records
            ]
            pack.from_cbor(cbor2.dumps(mapped))
        elif loader in ("protobuf", "broker"):
            message = senml_pb2.Message()  # pylint: disable=no-member
            for record in records:
                message.pack.add().CopyFrom(SenmlRecord.from_dict(record).to_protobuf())
            data = message.SerializeToString()
            if loader == "protobuf":
                pack = SenmlPack.from_protobuf_binary(data)
            else:
                pack = SenmlPack.from_broker_message(
                    "application/protobuf; encoding=binary; message-type=senml-pack", data
                )
        else:
            source = SenmlPack()
            source.extend_list(records)
            pack.extend(source)
            assert pack[0] is not source[0]

        assert pack.to_list() == records
        assert pack.resolve_list() == [
            {"n": "site/site/sensor", "v": 12, "s": 105, "t": 1_700_000_003},
            {"n": "site/next", "v": 10, "s": 100, "t": 1_700_000_004},
        ]

    def test_broker_single_record_preserves_packed_offsets(self):
        """Wrap a broker record in a pack without recompressing its offsets."""
        record = SenmlRecord(name="sensor", base_value=10, value=2)
        pack = SenmlPack.from_broker_message(
            "application/protobuf; encoding=binary; message-type=senml-record",
            record.to_protobuf_binary(),
        )

        assert pack.resolve_list()[0]["v"] == 12

    @pytest.mark.parametrize("value", [True, False])
    def test_boolean_measurements_ignore_numeric_base(self, value):
        """Keep Boolean measurements unchanged when a numeric base is active."""
        pack = SenmlPack(base_value=10)
        pack.append(SenmlRecord(name="sensor", value=value))

        assert pack.to_list()[0] == {"bv": 10, "n": "sensor", "vb": value}
        assert pack.resolve_list()[0]["vb"] is value

    @pytest.mark.parametrize(
        ("field", "base_field", "label"), [("value", "base_value", "v"), ("sum", "base_sum", "s")]
    )
    @pytest.mark.parametrize(
        ("base", "measurement"), [(1e20, 1), (-1e20, 1), (1e20, 2**53 + 1), (1e308, -1e308)]
    )
    @pytest.mark.parametrize("placement", ["first", "inherited", "explicit"])
    def test_lossy_numeric_compression_resets_base(
        self, field, base_field, label, base, measurement, placement
    ):  # pylint: disable=too-many-arguments,too-many-positional-arguments
        """Reset lossy numeric bases while preserving current and subsequent measurements."""
        pack = SenmlPack(**{base_field: base})
        if placement == "inherited":
            pack.append(SenmlRecord(name="previous", **{field: base}))
        record = SenmlRecord(name="sensor", **{field: measurement})
        if placement == "explicit":
            setattr(record, base_field, base)

        pack.append(record)
        assert getattr(pack[-1], base_field) == 0
        assert getattr(pack[-1], field) == measurement
        assert getattr(pack, base_field) == base
        assert getattr(record, field) == measurement
        assert getattr(record, base_field) == (base if placement == "explicit" else None)

        pack.append(SenmlRecord(name="next", **{field: 3}))
        assert getattr(pack[-1], base_field) is None
        assert getattr(pack[-1], field) == 3
        assert [item[label] for item in pack.resolve_list()][-2:] == [measurement, 3]
        if placement == "inherited":
            assert pack.resolve_list()[0][label] == base

        json_pack = SenmlPack()
        json_pack.extend_json(pack.to_json())
        cbor_pack = SenmlPack()
        cbor_pack.from_cbor(pack.to_cbor())
        for decoded in (json_pack, cbor_pack):
            assert [item[label] for item in decoded.resolve_list()][-2:] == [measurement, 3]

    def test_lossy_value_and_sum_reset_independently(self):
        """Reset a lossy value base without discarding a lossless sum base."""
        pack = SenmlPack(base_value=1e20, base_sum=100)
        pack.append(SenmlRecord(name="sensor", value=1, sum=105))
        assert pack.to_list() == [{"bv": 0, "bs": 100, "n": "sensor", "v": 1, "s": 5}]
        assert pack.resolve_list()[0]["v"] == 1
        assert pack.resolve_list()[0]["s"] == 105

    def test_exact_numeric_offsets_remain_compressed(self):
        """Retain numeric compression when offsets reconstruct the original measurements."""
        pack = SenmlPack(base_value=10, base_sum=100)
        pack.append(SenmlRecord(name="sensor", value=12, sum=105))
        assert pack.to_list() == [{"bv": 10, "bs": 100, "n": "sensor", "v": 2, "s": 5}]

    @pytest.mark.parametrize("value", [None, 0, 1, 1.5])
    def test_base_value_setter_accepts_numbers_or_none(self, value):
        """Accept numeric values and None as configured value bases."""
        pack = SenmlPack()
        pack.base_value = value
        assert pack.base_value == value

    def test_base_value_setter_rejects_invalid_type(self):
        """Reject invalid value-base types without changing the configured base."""
        pack = SenmlPack(base_value=10)
        with pytest.raises(ValueError, match="not a number"):
            pack.base_value = "invalid"
        assert pack.base_value == 10

    def test_clear_restores_configured_bases(self):
        """Restore constructor defaults after clearing records that changed the active bases."""
        pack = SenmlPack(base_name="original/", base_value=10, base_sum=100)
        pack.append(SenmlRecord(base_name="other/", base_value=20, name="other/a", value=22))
        assert pack.base_name == "original/"
        assert pack.base_value == 10

        pack.clear()
        pack.append(SenmlRecord(name="original/b", value=12, sum=105))

        assert pack.to_list() == [
            {"bn": "original/", "bv": 10, "bs": 100, "n": "b", "v": 2, "s": 5}
        ]

    def test_subsequent_records_compare_against_active_bases(self):
        """Suppress repeated bases using the active state rather than constructor defaults."""
        pack = SenmlPack(base_name="original/", base_value=10)
        pack.append(SenmlRecord(name="original/a", value=12))
        pack.append(SenmlRecord(base_name="other/", base_value=20, name="other/b", value=22))
        pack.append(SenmlRecord(base_name="original/", base_value=10, name="original/c", value=12))
        pack.append(SenmlRecord(base_name="original/", base_value=10, name="original/d", value=13))

        assert pack.to_list() == [
            {"bn": "original/", "bv": 10, "n": "a", "v": 2},
            {"bn": "other/", "bv": 20, "n": "b", "v": 2},
            {"bn": "original/", "bv": 10, "n": "c", "v": 2},
            {"n": "d", "v": 3},
        ]

    def test_append_after_ingestion_uses_active_bases(self):
        """Use bases established by packed ingestion when appending unpacked measurements."""
        pack = SenmlPack(base_name="original/", base_value=10)
        pack.append_dict({"bn": "other/", "bv": 20, "n": "a", "v": 2})
        pack.append(SenmlRecord(base_name="other/", base_value=20, name="other/b", value=23))

        assert pack.to_list() == [
            {"bn": "other/", "bv": 20, "n": "a", "v": 2},
            {"n": "b", "v": 3},
        ]
        assert pack.base_name == "original/"
        assert pack.base_value == 10

    @pytest.mark.parametrize("destination_empty", [False, True])
    def test_extend_does_not_inherit_destination_bases(self, destination_empty):
        """Preserve independent source measurements instead of inheriting destination bases."""
        destination = SenmlPack(base_name="a/", base_value=10, base_time=1_700_000_000)
        if not destination_empty:
            destination.append(SenmlRecord(name="a/first", value=11, time=1_700_000_001))
        source = SenmlPack()
        source.append(SenmlRecord(name="sensor", value=2, time=1_700_000_003))
        original = source.to_list()
        expected = source.resolve_list()[0]

        destination.extend(source)

        assert destination.resolve_list()[-1] == expected
        assert source.to_list() == original

    def test_extend_preserves_source_relative_time_reference(self, monkeypatch):
        """Preserve source-relative timestamps when the destination uses another reference clock."""
        times = iter([1_700_000_000, 1_700_000_100])
        monkeypatch.setattr("senml.senml_pack.senml_mktime", lambda: next(times))
        source = SenmlPack(base_time=-5)
        source.append_dict({"n": "source", "t": -5, "v": 2})
        source.append_dict({"bt": -10, "n": "later", "t": -2, "v": 3})
        destination = SenmlPack(base_time=1_700_000_000)
        destination.append(SenmlRecord(name="destination", value=1))
        expected = source.resolve_list()

        destination.extend(source)

        assert [r for r in destination.resolve_list() if r["n"] != "destination"] == expected

    @pytest.mark.parametrize("base_time", [-5, 0, 5])
    def test_equal_relative_time_and_base_are_both_applied(self, monkeypatch, base_time):
        """Add equal relative timestamps and bases instead of suppressing the offset."""
        monkeypatch.setattr("senml.senml_pack.senml_mktime", lambda: 1_700_000_000)
        pack = SenmlPack(base_time=base_time)
        pack.append(SenmlRecord(name="sensor", time=base_time, value=1))

        assert pack.to_list()[0]["t"] == base_time
        assert pack.resolve_list()[0]["t"] == 1_700_000_000 + 2 * base_time

    def test_equal_absolute_time_and_base_are_compressed(self):
        """Omit an absolute timestamp offset when it equals its active base."""
        pack = SenmlPack(base_time=1_700_000_000)
        pack.append(SenmlRecord(name="sensor", time=1_700_000_000, value=1))

        assert "t" not in pack.to_list()[0]
        assert pack.resolve_list()[0]["t"] == 1_700_000_000

    @pytest.mark.parametrize(
        "operation",
        ["replace", "replace-slice", "replace-step", "delete", "delete-slice", "delete-step"],
    )
    def test_mutation_rebuilds_active_bases_before_append(self, operation):
        """Rebuild active bases after index, slice, or deletion mutations."""
        pack = SenmlPack()
        pack.extend_list([{"bv": 10, "n": "first", "v": 2}, {"bv": 20, "n": "second", "v": 2}])
        replacement = SenmlRecord(base_value=30, name="replacement", value=4)
        if operation == "replace":
            pack[1] = replacement
        elif operation == "replace-slice":
            pack[1:] = [replacement]
        elif operation == "replace-step":
            pack[1::2] = [replacement]
        elif operation == "delete":
            del pack[1]
        elif operation == "delete-step":
            del pack[1::2]
        else:
            del pack[1:]
        base = 30 if operation.startswith("replace") else 10
        pack.append(SenmlRecord(name="last", value=base + 3))

        assert pack.to_list()[-1]["v"] == 3
        assert pack.resolve_list()[-1]["v"] == base + 3

    def test_deleting_first_record_removes_its_active_bases(self):
        """Stop inheriting numeric bases from a deleted first record."""
        pack = SenmlPack(base_value=10)
        pack.extend_list([{"bv": 20, "n": "first", "v": 2}, {"n": "second", "v": 4}])
        del pack[0]
        pack.append(SenmlRecord(name="last", value=3))

        assert pack.to_list()[-1]["v"] == 3
        assert pack.resolve_list()[-1]["v"] == 3

    @pytest.mark.parametrize("operation", ["replace", "delete"])
    def test_empty_slice_mutations_restore_defaults(self, operation):
        """Restore configured defaults when slice mutation empties the pack."""
        pack = SenmlPack(base_value=10)
        pack.append(SenmlRecord(base_value=20, name="old", value=22))
        if operation == "replace":
            pack[:] = []
        else:
            del pack[:]
        pack.append(SenmlRecord(name="new", value=12))

        assert pack.to_list() == [{"bv": 10, "n": "new", "v": 2}]

    def test_extend_preserves_mixed_absolute_and_relative_timestamps(self, monkeypatch):
        """Preserve mixed timestamp meanings across independent reference clocks."""
        times = iter([1_700_000_000, 1_700_000_100])
        monkeypatch.setattr("senml.senml_pack.senml_mktime", lambda: next(times))
        source = SenmlPack()
        source.extend_list(
            [
                {"n": "absolute", "v": 1, "t": 1_700_000_003},
                {"n": "relative", "v": 2, "t": -5},
                {"bt": 1_700_000_000, "n": "based", "v": 3, "t": 4},
                {"bt": -10, "n": "relative-again", "v": 4, "t": -2},
            ]
        )
        destination = SenmlPack(base_time=1_700_000_000)
        destination.append(SenmlRecord(name="destination", value=1))
        expected = source.resolve_list()

        destination.extend(source)

        assert [r for r in destination.resolve_list() if r["n"] != "destination"] == expected

    @pytest.mark.parametrize("clock_difference", [-100, 100])
    @pytest.mark.parametrize("base_time", [2**28 - 1, 2**28, 2**28 + 1])
    def test_extend_preserves_effective_timestamp_threshold(
        self, monkeypatch, clock_difference, base_time
    ):
        """Preserve effective timestamps on either side of the absolute-time threshold."""
        times = iter([1_700_000_000, 1_700_000_000 + clock_difference])
        monkeypatch.setattr("senml.senml_pack.senml_mktime", lambda: next(times))
        records = [
            {"bt": base_time, "n": "before", "t": 2**28 - 1 - base_time, "v": 1},
            {"n": "threshold", "t": 2**28 - base_time, "v": 2},
            {"n": "after", "t": 2**28 + 1 - base_time, "v": 3},
            {"bt": 2**28, "n": "reset-relative", "t": -1, "v": 4},
            {"n": "inherited-relative", "t": -2, "v": 5},
            {"n": "absent-offset", "v": 6},
        ]
        source = SenmlPack()
        source.extend_list(records)
        destination = SenmlPack(base_time=1_700_000_000)
        destination.append(SenmlRecord(name="destination", value=0))
        expected = source.resolve_list()

        destination.extend(source)

        assert [r for r in destination.resolve_list() if r["n"] != "destination"] == expected
        assert source.to_list() == records

    def test_extend_into_empty_pack_does_not_inherit_changed_defaults(self):
        """Keep source measurements independent of changed destination defaults."""
        destination = SenmlPack()
        destination.base_name = "destination/"
        destination.base_value = 10
        source = SenmlPack()
        source.append(SenmlRecord(name="sensor", value=2))

        destination.extend(source)

        assert destination.resolve_list() == source.resolve_list()

    def test_extending_pack_with_itself_copies_only_original_records(self):
        """Snapshot source records so self-extension duplicates the original pack only once."""
        pack = SenmlPack()
        pack.extend_list([{"bn": "a/", "bv": 10, "n": "sensor", "v": 2}])
        expected = pack.resolve_list()

        pack.extend(pack)

        assert pack.resolve_list() == expected * 2

    @pytest.mark.parametrize("destination_empty", [True, False])
    @pytest.mark.parametrize(
        ("bases", "source_record", "message"),
        [
            ({"base_content_type": "application/json"}, {"vd": "_w"}, "content type"),
            ({"base_sum": 100}, {"v": 2}, "sum"),
            ({"base_value": 10}, {"s": 2}, "value"),
        ],
    )
    def test_extend_rejects_unrepresentable_presence(
        self, destination_empty, bases, source_record, message
    ):
        """Reject inherited bases that would invent source measurements or content types."""
        destination = SenmlPack(**bases)
        if not destination_empty:
            destination.append(SenmlRecord(name="existing", value=1))
        source = SenmlPack()
        source.append_dict({"n": "sensor", **source_record})
        destination_before = destination.to_list()
        source_before = source.to_list()

        with pytest.raises(ValueError, match=message):
            destination.extend(source)

        assert destination.to_list() == destination_before
        assert source.to_list() == source_before

    def test_extend_checks_all_records_before_modifying_destination(self):
        """Validate every source record before committing an extension."""
        destination = SenmlPack(base_sum=100)
        destination.append(SenmlRecord(name="existing", value=1))
        original = destination.to_list()
        source = SenmlPack()
        source.extend_list([{"n": "both", "v": 2, "s": 3}, {"n": "value-only", "v": 4}])

        with pytest.raises(ValueError, match="sum"):
            destination.extend(source)

        assert destination.to_list() == original

    def test_extend_preserves_present_numeric_fields_with_resets(self):
        """Reset unrelated destination bases without changing existing source measurements."""
        destination = SenmlPack(base_value=10, base_sum=100)
        destination.append(SenmlRecord(name="existing", value=11, sum=101))
        source = SenmlPack()
        source.append_dict({"n": "sensor", "v": 2, "s": 3, "t": 1_700_000_000})

        destination.extend(source)

        assert [
            r for r in destination.resolve_list() if r["n"] == "sensor"
        ] == source.resolve_list()

    def test_extend_allows_explicit_source_content_types(self):
        """Preserve explicit source content types despite different destination defaults."""
        destination = SenmlPack(base_content_type="application/json")
        source = SenmlPack()
        source.extend_list(
            [
                {"n": "first", "vd": "_w", "ct": "application/octet-stream", "t": 1_700_000_000},
                {"n": "second", "vd": "_w", "bct": "application/cbor", "t": 1_700_000_001},
            ]
        )

        destination.extend(source)

        assert destination.resolve_list() == source.resolve_list()

    def test_first_packed_record_does_not_keep_cleared_defaults(self):
        """Discard stale constructor bases before ingesting the first packed record."""
        pack = SenmlPack(base_value=10)
        pack.base_value = None
        pack.append_dict({"n": "first", "v": 2})
        pack.append(SenmlRecord(name="second", value=3))

        assert pack.to_list() == [{"n": "first", "v": 2}, {"n": "second", "v": 3}]
        assert pack.resolve_list()[-1]["v"] == 3

    @pytest.mark.parametrize("access", ["index", "iteration", "slice"])
    def test_in_place_base_edit_is_respected_by_append(self, access):
        """Rebuild active bases after edits through indexing, iteration, or slices."""
        pack = SenmlPack()
        pack.append_dict({"bv": 10, "n": "first", "v": 2})
        if access == "index":
            record = pack[0]
        elif access == "iteration":
            record = next(iter(pack))
        else:
            record = pack[:][0]
        record.base_value = 20
        pack.append(SenmlRecord(name="second", value=23))

        assert pack.to_list()[-1]["v"] == 3
        assert pack.resolve_list()[-1]["v"] == 23

    def test_extend_checks_edited_destination_bases(self):
        """Honor in-place destination base edits when validating an extension."""
        destination = SenmlPack()
        destination.append_dict({"n": "first", "v": 2})
        destination[0].base_content_type = "application/json"
        source = SenmlPack()
        source.append_dict({"n": "binary", "vd": "_w"})

        with pytest.raises(ValueError, match="content type"):
            destination.extend(source)

    @pytest.mark.parametrize("base_time", [-5, 0, 5, 1_700_000_010])
    def test_absolute_input_time_is_preserved_with_any_base(self, base_time):
        """Preserve absolute input timestamps under relative and absolute time bases."""
        pack = SenmlPack(base_time=base_time)
        pack.append(SenmlRecord(name="sensor", time=1_700_000_000, value=1))

        assert pack.resolve_list()[0]["t"] == 1_700_000_000

    @pytest.mark.parametrize("base_time", [1e20, -1e20])
    @pytest.mark.parametrize("inherited", [False, True])
    def test_lossy_timestamp_compression_resets_active_base(self, base_time, inherited):
        """Reset lossy time bases without shifting current or subsequent timestamps."""
        pack = SenmlPack(base_time=base_time)
        if inherited:
            pack.append(SenmlRecord(name="previous", time=base_time, value=0))
        record = SenmlRecord(name="sensor", time=1_700_000_001, value=1)
        pack.append(record)

        assert pack[-1].base_time == 0
        assert pack[-1].time == record.time
        assert record.base_time is None
        assert pack.base_time == base_time

        pack.append(SenmlRecord(name="next", time=1_700_000_002, value=2))
        assert pack[-1].base_time is None
        assert pack[-1].time == 1_700_000_002
        assert [item["t"] for item in pack.resolve_list() if item["n"] != "previous"] == [
            1_700_000_001,
            1_700_000_002,
        ]

    @pytest.mark.parametrize("base", [float("nan"), float("inf"), float("-inf")])
    @pytest.mark.parametrize("field", ["base_value", "base_sum", "base_time"])
    def test_numeric_compression_does_not_hide_nonfinite_bases(self, base, field):
        """Keep non-finite bases visible to serialization validation during compression."""
        pack = SenmlPack(**{field: base})
        pack.append(SenmlRecord(name="sensor", value=1, sum=2, time=1_700_000_000))

        with pytest.raises(ValueError, match="must be finite"):
            pack.to_json()

    @pytest.mark.parametrize("operation", ["index", "slice", "insert", "extended-slice"])
    @pytest.mark.parametrize("version", [5, 99])
    def test_invalid_version_replacement_is_atomic(self, operation, version):
        """Reject invalid version replacements without partially modifying the pack."""
        pack = SenmlPack(base_version=10)
        pack.append(SenmlRecord(name="first", value=1))
        pack.append(SenmlRecord(name="second", value=2))
        replacement = SenmlRecord(name="replacement", value=3)
        replacement.base_version = version
        original = pack.to_list()

        with pytest.raises(ValueError, match="[Vv]ersion"):
            if operation == "index":
                pack[1] = replacement
            elif operation == "slice":
                pack[1:] = [replacement]
            elif operation == "insert":
                pack[1:1] = [replacement]
            else:
                pack[1::2] = [replacement]

        assert pack.to_list() == original
        pack.append(SenmlRecord(name="next", value=4))
        assert pack.resolve_list()[-1]["v"] == 4

    @pytest.mark.parametrize(
        ("field", "measurement", "label"), [("base_value", "value", "v"), ("base_sum", "sum", "s")]
    )
    def test_type_only_base_edits_rebuild_active_bases(self, field, measurement, label):
        """Invalidate cached bases when an edit changes only the numeric type."""
        pack = SenmlPack(**{field: 10})
        pack.append(SenmlRecord(name="first", **{measurement: 11}))
        with patch.object(
            pack,
            "_rebuild_active_bases",
            wraps=pack._rebuild_active_bases,  # pylint: disable=protected-access
        ) as rebuild:
            setattr(pack[0], field, 10.0)
            pack.append(SenmlRecord(name="next", **{measurement: 12}))
            rebuild.assert_called_once()

        assert isinstance(getattr(pack[-1], measurement), float)
        assert pack.resolve_list()[-1][label] == 12

    def test_ordinary_appends_do_not_rescan_existing_records(self):
        """Keep ordinary pack construction from rescanning previously stored records."""
        pack = SenmlPack(base_value=10)
        with patch.object(
            pack,
            "_rebuild_active_bases",
            wraps=pack._rebuild_active_bases,  # pylint: disable=protected-access
        ) as rebuild:
            for value in range(10_000):
                pack.append(SenmlRecord(name="sensor", value=value + 10))
            rebuild.assert_not_called()

        assert len(pack) == 10_000
        assert pack.resolve_list()[-1]["v"] == 10_009

    def test_only_base_edits_invalidate_active_bases(self):
        """Rebuild cached bases only after an effective base-field edit."""
        pack = SenmlPack()
        pack.append_dict({"bv": 10, "n": "first", "v": 2})
        with patch.object(
            pack,
            "_rebuild_active_bases",
            wraps=pack._rebuild_active_bases,  # pylint: disable=protected-access
        ) as rebuild:
            pack[0].value = 4
            pack[0].base_value = 10
            pack.append(SenmlRecord(name="second", value=13))
            rebuild.assert_not_called()
            pack[0].base_value = 20
            pack.append(SenmlRecord(name="third", value=23))
            rebuild.assert_called_once()
            pack.append(SenmlRecord(name="fourth", value=24))
            rebuild.assert_called_once()

        assert pack.resolve_list()[-1]["v"] == 24

    def test_removed_record_no_longer_invalidates_pack(self):
        """Detach base-change listeners when records leave the pack."""
        pack = SenmlPack()
        pack.extend_list([{"bv": 10, "n": "first", "v": 1}, {"bv": 20, "n": "second", "v": 2}])
        removed = pack[1]
        del pack[1]
        with patch.object(
            pack,
            "_rebuild_active_bases",
            wraps=pack._rebuild_active_bases,  # pylint: disable=protected-access
        ) as rebuild:
            removed.base_value = 30
            pack.append(SenmlRecord(name="third", value=13))
            rebuild.assert_not_called()

    def test_copied_records_do_not_invalidate_source_pack(self):
        """Keep copied record listeners independent of their source pack."""
        source = SenmlPack()
        source.append_dict({"bv": 10, "n": "first", "v": 2})
        destination = SenmlPack()
        destination.extend(source)
        with patch.object(
            source,
            "_rebuild_active_bases",
            wraps=source._rebuild_active_bases,  # pylint: disable=protected-access
        ) as rebuild:
            destination[0].base_value = 20
            source.append(SenmlRecord(name="second", value=13))
            rebuild.assert_not_called()

        assert source.resolve_list()[-1]["v"] == 13

    def test_shared_record_notifies_each_pack(self):
        """Notify every owning pack when a shared record changes its base fields."""
        record = SenmlRecord(base_value=10, name="shared", value=2)
        first = SenmlPack()
        second = SenmlPack()
        first[:] = [record]
        second[:] = [record]
        record.base_value = 20

        for pack in (first, second):
            pack.append(SenmlRecord(name="next", value=23))
            assert pack.to_list()[-1]["v"] == 3
            assert pack.resolve_list()[-1]["v"] == 23

    def test_record_listener_survives_removal_of_duplicate_reference(self):
        """Retain listeners while another reference to the same record remains stored."""
        record = SenmlRecord(base_value=10, name="shared", value=2)
        pack = SenmlPack()
        pack[:] = [record, record]
        del pack[0]
        record.base_value = 20
        pack.append(SenmlRecord(name="next", value=23))

        assert pack.to_list()[-1]["v"] == 3
        assert pack.resolve_list()[-1]["v"] == 23

    def test_senml_pack(self):
        """Round-trip a mixed-value pack assembled from independent source packs."""
        gateway_pack = SenmlPack(base_name="gateway")

        temp = SenmlRecord(
            name=SenmlNames.FIXTURE_SENML_TEMPERATURE,
            unit=SenmlUnits.SENML_UNIT_DEGREES_CELSIUS,
            value=23.5,
        )
        door_pos = SenmlRecord(name="doorPos", update_time=20, value=True)
        str_val = SenmlRecord(name="str val")
        str_val.value = "test"

        gateway_pack.append(temp)

        dev1_pack = SenmlPack("dev1")
        dev1_pack.append(door_pos)
        gateway_pack.extend(dev1_pack)

        dev2_pack = SenmlPack("dev2")
        dev2_pack.append(str_val)
        gateway_pack.extend(dev2_pack)

        assert len(gateway_pack) == 3

        json_data = json.loads(gateway_pack.to_json())
        assert json_data[0]["bn"] == "gateway"

        pbuf_pack = gateway_pack.to_protobuf()
        assert len(pbuf_pack.pack) == 3
        assert pbuf_pack.pack[0].baseName == "gateway"
        assert pbuf_pack.pack[1].baseName == "dev1"
        assert pbuf_pack.pack[2].baseName == "dev2"
        assert pbuf_pack.pack[1].boolValue is True
        assert pbuf_pack.pack[2].stringValue == "test"

        pbuf_bin = gateway_pack.to_protobuf_binary()
        f_pack = SenmlPack.from_protobuf_binary(pbuf_bin)
        assert len(f_pack) == 3
        assert f_pack[0].base_name == "gateway"

    def test_senml_rfc8424_examples(self):
        # Section 5.1.1
        """Parse the retained SenML specification examples and track their active bases."""
        senml_511 = """[
            {"n":"urn:dev:ow:10e2073a01080063","u":"Cel","v":23.1}
        ]"""
        pack = SenmlPack()
        pack.extend_json(senml_511)
        assert pack._records_basefields.base_name is None  # pylint: disable=protected-access
        assert pack.to_list() == json.loads(senml_511)

        # Section 5.1.2
        senml_512_1 = """[
            {"bn":"urn:dev:ow:10e2073a01080063:","n":"voltage","u":"V","v":120.1},
            {"n":"current","u":"A","v":1.2}
        ]"""
        pack = SenmlPack()
        pack.extend_json(senml_512_1)
        assert (
            pack._records_basefields.base_name  # pylint: disable=protected-access
            == "urn:dev:ow:10e2073a01080063:"
        )
        assert pack.to_list() == json.loads(senml_512_1)

        senml_512_2 = """[
            {"bn":"urn:dev:ow:10e2073a0108006:","bt":1.276020076001e+09,
             "bu":"A","bver":5,
             "n":"voltage","u":"V","v":120.1},
            {"n":"current","t":-5,"v":1.2},
            {"n":"current","t":-4,"v":1.3},
            {"n":"current","t":-3,"v":1.4},
            {"n":"current","t":-2,"v":1.5},
            {"n":"current","t":-1,"v":1.6},
            {"n":"current","v":1.7}
        ]"""
        pack = SenmlPack()
        pack.extend_json(senml_512_2)
        assert (
            pack._records_basefields.base_name  # pylint: disable=protected-access
            == "urn:dev:ow:10e2073a0108006:"
        )
        assert pack.to_list() == json.loads(senml_512_2)

        # Section 5.1.3
        senml_513 = """[
           {"bn":"urn:dev:ow:10e2073a01080063","bt":1.320067464e+09,
            "bu":"%RH","v":20},
           {"u":"lon","v":24.30621},
           {"u":"lat","v":60.07965},
           {"t":60,"v":20.3},
           {"u":"lon","t":60,"v":24.30622},
           {"u":"lat","t":60,"v":60.07965},
           {"t":120,"v":20.7},
           {"u":"lon","t":120,"v":24.30623},
           {"u":"lat","t":120,"v":60.07966},
           {"u":"%EL","t":150,"v":98},
           {"t":180,"v":21.2},
           {"u":"lon","t":180,"v":24.30628},
           {"u":"lat","t":180,"v":60.07967}
        ]"""
        pack = SenmlPack()
        pack.extend_json(senml_513)
        assert (
            pack._records_basefields.base_name  # pylint: disable=protected-access
            == "urn:dev:ow:10e2073a01080063"
        )

    def test_senml_rfc8424_resolve(self):
        """Resolve specification examples and repack their absolute measurements."""
        senml = """[
            {"bn":"urn:dev:ow:10e2073a01080063","bt":1.320067464e+09,
             "bu":"%RH","v":20},
            {"u":"lon","v":24.30621},
            {"u":"lat","v":60.07965},
            {"t":60,"v":20.3},
            {"u":"lon","t":60,"v":24.30622},
            {"u":"lat","t":60,"v":60.07965},
            {"t":120,"v":20.7},
            {"u":"lon","t":120,"v":24.30623},
            {"u":"lat","t":120,"v":60.07966},
            {"u":"%EL","t":150,"v":98},
            {"t":180,"v":21.2},
            {"u":"lon","t":180,"v":24.30628},
            {"u":"lat","t":180,"v":60.07967}
        ]"""
        expected = [
            {"n": "urn:dev:ow:10e2073a01080063", "u": "%RH", "t": 1.320067464e09, "v": 20},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lon", "t": 1.320067464e09, "v": 24.30621},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lat", "t": 1.320067464e09, "v": 60.07965},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "%RH", "t": 1.320067524e09, "v": 20.3},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lon", "t": 1.320067524e09, "v": 24.30622},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lat", "t": 1.320067524e09, "v": 60.07965},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "%RH", "t": 1.320067584e09, "v": 20.7},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lon", "t": 1.320067584e09, "v": 24.30623},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lat", "t": 1.320067584e09, "v": 60.07966},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "%EL", "t": 1.320067614e09, "v": 98},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "%RH", "t": 1.320067644e09, "v": 21.2},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lon", "t": 1.320067644e09, "v": 24.30628},
            {"n": "urn:dev:ow:10e2073a01080063", "u": "lat", "t": 1.320067644e09, "v": 60.07967},
        ]

        pack = SenmlPack()
        pack.extend_json(senml)
        resolved = pack.resolve_list()
        assert resolved == expected

        with SenmlPack(
            base_name="urn:dev:ow:10e2073a01080063", base_time=1.320067464e09, base_unit="%RH"
        ) as flip:
            for item in expected:
                record = SenmlRecord.from_dict(item)
                flip.append(record)
            # Use the senml from the rfc but force time as a float for comparing
            senml_data = json.loads(senml)
            for x in senml_data:
                if "t" in x:
                    x["t"] = float(x["t"])
            flip_data = flip.to_list()
            assert senml_data == flip_data

    def test_senmml_type_output(self):
        # Test the type output of SenmlPack
        """Serialize each supported value type and reject unsupported measurement objects."""
        pack = SenmlPack()
        record = SenmlRecord(name="test", value=42)
        pack.append(record)
        data = pack.to_list()
        assert data == [
            {
                "n": "test",
                "v": 42,
            }
        ]

        record = SenmlRecord(name="test2", value=True)
        pack.append(record)
        record = SenmlRecord(name="test3", value="string value")
        pack.append(record)
        record = SenmlRecord(name="test4", value=3.14)
        pack.append(record)
        record = SenmlRecord(name="test5", value=b"hello world")
        pack.append(record)
        data = pack.to_list()
        assert data == [
            {
                "n": "test",
                "v": 42,
            },
            {
                "n": "test2",
                "vb": True,
            },
            {
                "n": "test3",
                "vs": "string value",
            },
            {
                "n": "test4",
                "v": 3.14,
            },
            {
                "n": "test5",
                "vd": "aGVsbG8gd29ybGQ",
            },
        ]
        assert (
            '[{"n": "test", "v": 42}, {"n": "test2", "vb": true}, '
            '{"n": "test3", "vs": "string value"}, {"n": "test4", "v": 3.14}, '
            '{"n": "test5", "vd": "aGVsbG8gd29ybGQ"}]' == pack.to_json()
        )

        # unknown type should raise ValidationError
        with pytest.raises(ValidationError):
            SenmlRecord(name="test", value=object())  # pyright: ignore[reportArgumentType]; fmt: skip

    def test_senml_pack_base_sum(self):
        """Read and update the configured sum base."""
        pack = SenmlPack()
        assert pack.base_sum is None
        pack.base_sum = 5
        assert pack.base_sum == 5

    def test_senml_pack_from_cbor_round_trip(self):
        """Preserve packed records through a CBOR round trip."""
        pack = SenmlPack(base_name="dev1/")
        pack.append(SenmlRecord(name="temp", unit="Cel", value=23.5))
        pack.append(SenmlRecord(name="door", value=True))

        parsed = SenmlPack()
        parsed.from_cbor(pack.to_cbor())

        assert parsed.to_list() == pack.to_list()

    def test_senml_pack_resolve_json(self):
        """Match resolved JSON to resolved records with inherited names."""
        pack = SenmlPack()
        pack.extend_json(
            '[{"bn": "dev1/", "bt": 1.32e09, "n": "temp", "v": 20}, {"n": "hum", "v": 40}]'
        )

        assert json.loads(pack.resolve_json()) == pack.resolve_list()
        assert [r["n"] for r in json.loads(pack.resolve_json())] == ["dev1/temp", "dev1/hum"]
