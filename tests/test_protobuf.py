"""Test Protobuf round trips, broker MIME formats, field presence, and pickling."""

import base64
import pickle

import pytest

from senml import SenmlPack, SenmlRecord, SenmlResolved, senml_pb2


class TestSenmlProtobuf:
    """Check binary values, wire presence, and generated message portability."""

    def test_empty_base_name_reset_preserves_resolved_names(self):
        """Expand names when the MCU schema cannot represent a base-name reset."""
        pack = SenmlPack(base_time=1700000000)
        pack.extend_list(
            [
                {"bn": "temperature:", "bt": 1700000000, "n": "heater1", "v": 23.5},
                {"bn": "", "n": "inlet", "v": 101325},
                {"bn": "pressure:", "n": "outlet", "v": 101300},
            ]
        )
        original = pack.to_list()
        decoded = SenmlPack.from_protobuf_binary(pack.to_protobuf_binary())

        assert decoded.resolve_list() == pack.resolve_list()
        assert [record["n"] for record in decoded.resolve_list()] == [
            "temperature:heater1",
            "inlet",
            "pressure:outlet",
        ]
        assert pack.to_list() == original

    @pytest.mark.parametrize(
        "mimetype",
        [
            "application/senml+protobuf;encoding=binary",
            "application/senml+protobuf; encoding=binary; message-type=senml-pack",
            "application/protobuf; encoding=binary; message-type=senml-pack",
        ],
    )
    def test_broker_decodes_supported_pack_formats(self, mimetype):
        """Decode supported broker MIME formats into equivalent packs."""
        pack = SenmlPack()
        pack.append(SenmlRecord(name="temperature", unit="Cel", value=23.5))
        pack.append(SenmlRecord(name="enabled", value=False))
        decoded = SenmlPack.from_broker_message(mimetype, pack.to_protobuf_binary())
        assert decoded.to_list() == pack.to_list()

    @pytest.mark.parametrize(
        "mimetype",
        [
            "application/senml+protobuf; encoding=binary; message-type=senml-record",
            "application/senml+protobuf; encoding=json",
            "application/protobuf; encoding=binary",
            "application/json; encoding=binary",
        ],
    )
    def test_broker_rejects_ambiguous_or_unsupported_formats(self, mimetype):
        """Reject unsupported encodings and ambiguous broker message types."""
        with pytest.raises(ValueError):
            SenmlPack.from_broker_message(mimetype, b"")

    @pytest.mark.parametrize("value", [b"", b"\xff", b"\xfb\xff", b"hello world"])
    @pytest.mark.parametrize("record_type", [SenmlRecord, SenmlResolved])
    def test_binary_protobuf_uses_standard_base64(self, record_type, value):
        """Encode Protobuf binary values as standard Base64 and recover the original bytes."""
        record = record_type(name="binary", value=value)
        message = record.to_protobuf()

        assert message.dataValue == base64.b64encode(value).decode("ascii")
        assert record_type.from_protobuf(message).value == value
        if record_type is SenmlRecord:
            assert SenmlRecord.from_protobuf_binary(record.to_protobuf_binary()).value == value

    def test_pack_binary_protobuf_round_trip(self):
        """Preserve binary measurements through a Protobuf pack round trip."""
        pack = SenmlPack()
        pack.append(SenmlRecord(name="binary", value=b"\xff"))

        assert pack.to_protobuf().pack[0].dataValue == "/w=="
        decoded = SenmlPack.from_protobuf_binary(pack.to_protobuf_binary())
        assert decoded[0].value == b"\xff"
        assert decoded.to_list() == [{"n": "binary", "vd": "_w"}]

    @pytest.mark.parametrize("field", ["baseName", "baseTime", "baseUnit", "unit"])
    def test_protobuf_scalar_fields_have_no_presence(self, field):
        """Document scalar fields that cannot distinguish absent and default values."""
        message = senml_pb2.Record()  # pylint: disable=no-member
        assert not message.DESCRIPTOR.fields_by_name[field].has_presence

    @pytest.mark.xfail(
        strict=True,
        raises=AssertionError,
        reason="Protobuf schema has no presence for baseName, baseTime, or baseUnit resets",
    )
    def test_protobuf_base_resets_survive_pack_round_trip(self):
        """Describe Protobuf field presence for empty and zero base resets."""
        records = [
            {"bn": "a/", "bt": 1_700_000_000, "bu": "V", "n": "first", "v": 1, "t": 1},
            {"bn": "", "bt": 0, "bu": "", "n": "reset", "v": 2, "t": 1},
            {"n": "next", "v": 3, "t": 1},
        ]
        pack = SenmlPack()
        pack.extend_list(records)

        decoded = SenmlPack.from_protobuf_binary(pack.to_protobuf_binary())

        assert decoded.to_list() == records
        assert [record["n"] for record in decoded.resolve_list()] == ["a/first", "reset", "next"]
        assert [record["u"] for record in decoded.resolve_list()] == ["V", "", ""]

    @pytest.mark.xfail(
        strict=True,
        raises=AssertionError,
        reason="Protobuf schema has no presence for an explicit empty unit override",
    )
    def test_empty_unit_override_survives_protobuf_round_trip(self):
        """Describe Protobuf field presence for explicit empty unit overrides."""
        pack = SenmlPack(base_unit="V")
        pack.append(SenmlRecord(name="sensor", unit="", value=1))

        decoded = SenmlPack.from_protobuf_binary(pack.to_protobuf_binary())

        assert decoded.to_list() == pack.to_list()
        assert decoded.resolve_list()[0]["u"] == ""

    def test_protobuf_records_and_packs_are_picklable(self):
        """Keep generated record and pack messages importable through pickle."""
        record = SenmlRecord(name="sensor", value=1)
        message = record.to_protobuf()
        assert type(message).__module__ == "senml.senml_pb2"
        assert pickle.loads(pickle.dumps(message)) == message
        pack = SenmlPack()
        pack.append(record)
        message = pack.to_protobuf()
        assert type(message).__module__ == "senml.senml_pb2"
        assert pickle.loads(pickle.dumps(message)) == message

    @pytest.mark.parametrize(
        ("value", "field"),
        [
            (0, "value"),
            (2.5, "value"),
            (False, "boolValue"),
            ("", "stringValue"),
            (b"", "dataValue"),
        ],
    )
    def test_value_oneof_preserves_type_and_explicit_defaults(self, value, field):
        """Preserve value types and explicit defaults through the Protobuf value oneof."""
        record = SenmlRecord(name="sensor", value=value)
        message = record.to_protobuf()
        assert message.WhichOneof("valueOneof") == field
        decoded = SenmlRecord.from_protobuf_binary(message.SerializeToString())
        assert decoded.value == value
        # Exact types distinguish Boolean values from numeric measurements.
        expected_type = float if field == "value" else type(value)
        assert type(decoded.value) is expected_type  # pylint: disable=unidiomatic-typecheck

    def test_zero_numeric_bases_and_sum_have_presence(self):
        """Preserve explicit zero bases and sums through Protobuf presence tracking."""
        record = SenmlRecord(base_value=0, base_sum=0, sum=0)
        message = record.to_protobuf()
        assert message.HasField("baseValue")
        assert message.HasField("baseSum")
        assert message.HasField("sum")
        decoded = SenmlRecord.from_protobuf_binary(message.SerializeToString())
        assert decoded.base_value == 0
        assert decoded.base_sum == 0
        assert decoded.sum == 0

    def test_empty_pack_round_trip(self):
        """Preserve an empty pack through binary Protobuf serialization."""
        pack = SenmlPack()
        assert not SenmlPack.from_protobuf_binary(pack.to_protobuf_binary()).to_list()
