"""Test raw and resolved record encodings, field validation, mappings, metadata, and version preservation."""

import base64
import json
import pickle

import cbor2
import pytest

from senml import SenmlPack, SenmlRecord, SenmlResolved, senml_pb2


class TestSenmlBaseFieldDeletion:
    """Check cache invalidation when mutable record attributes are deleted."""

    def test_deleted_value_base_does_not_affect_next_measurement(self):
        """Reproduce base deletion followed by an unpacked numeric append."""
        pack = SenmlPack()
        pack.append(SenmlRecord(base_value=10, value=12))
        del pack[0].base_value
        pack.append(SenmlRecord(value=23))
        assert pack.to_list() == [{"v": 2}, {"v": 23}]
        assert [record["v"] for record in pack.resolve_list()] == [2, 23]

    @pytest.mark.parametrize(
        "field",
        [
            "base_name",
            "base_time",
            "base_unit",
            "base_value",
            "base_sum",
            "base_version",
            "base_content_type",
        ],
    )
    def test_deleting_each_base_field_rebuilds_active_bases(self, field):
        """Invalidate cached bases for every deleted base-field attribute."""
        pack = SenmlPack()
        pack.append_dict(
            {
                "bn": "site/",
                "bt": 1_700_000_000,
                "bu": "V",
                "bv": 10,
                "bs": 100,
                "bver": 5,
                "bct": "application/json",
                "n": "first",
                "v": 2,
            }
        )
        delattr(pack[0], field)
        assert getattr(pack[0], field) is None
        assert pack._bases_dirty  # pylint: disable=protected-access
        pack.append(SenmlRecord(name="next", value=23, time=1_700_000_003))
        assert not pack._bases_dirty  # pylint: disable=protected-access
        # pylint: disable-next=protected-access
        assert getattr(pack._records_basefields, field) is None

    @pytest.mark.parametrize("field", ["base_value", "base_time", "base_unit", "value"])
    def test_deleting_default_or_regular_fields_does_not_rebuild_bases(self, field):
        """Avoid invalidating bases when deletion changes no inherited field."""
        pack = SenmlPack()
        pack.append(SenmlRecord(value=1))
        delattr(pack[0], field)
        assert not pack._bases_dirty  # pylint: disable=protected-access
        pack.append(SenmlRecord(value=2))
        assert not pack._bases_dirty  # pylint: disable=protected-access

    def test_repeated_deletion_raises_without_corrupting_cache(self):
        """Keep the first deletion effective when a repeated deletion fails."""
        pack = SenmlPack()
        pack.append(SenmlRecord(base_value=10, value=12))
        del pack[0].base_value
        with pytest.raises(AttributeError):
            del pack[0].base_value
        pack.append(SenmlRecord(value=23))
        assert pack.resolve_list()[-1]["v"] == 23

    def test_deleting_shared_record_base_notifies_every_owner(self):
        """Invalidate each owning pack when a shared record loses its base."""
        source = SenmlPack()
        source.append(SenmlRecord(base_value=10, value=12))
        destination = SenmlPack()
        destination.append(SenmlRecord(value=1))
        destination[0] = source[0]
        del source[0].base_value
        for pack in (source, destination):
            pack.append(SenmlRecord(value=23))
            assert pack[-1].value == 23
            assert pack.resolve_list()[-1]["v"] == 23


class TestSenmlResolved:
    """Check resolved-record version preservation and validation."""

    @pytest.mark.parametrize("version", [1, 5, 10, None])
    @pytest.mark.parametrize("encoding", ["dict", "json", "cbor", "protobuf"])
    def test_resolved_version_round_trip(self, version, encoding):
        """Retain non-default resolved versions across encodings and omit version 10."""
        expected = {"v": 1}
        if version is not None and version != 10:
            expected["bver"] = version
        record = SenmlResolved(base_version=version, value=1)
        if encoding == "dict":
            decoded = SenmlResolved.from_dict(record.to_dict())
        elif encoding == "json":
            decoded = SenmlResolved.from_json(record.to_json())
        elif encoding == "cbor":
            decoded = SenmlResolved.from_cbor(record.to_cbor())
        else:
            decoded = SenmlResolved.from_protobuf(record.to_protobuf())
        assert decoded.to_dict() == expected
        assert decoded.base_version == (version if version != 10 else None)

    @pytest.mark.parametrize(
        "mapping",
        [SenmlRecord.json_mappings, SenmlRecord.cbor_mappings, SenmlRecord.protobuf_mappings],
    )
    def test_resolved_loader_preserves_explicit_nondefault_version(self, mapping):
        """Preserve explicit non-default versions with each supported field mapping."""
        record = SenmlResolved.from_dict(
            {mapping["bver"]: 5, mapping["v"]: 1}, name_mappings=mapping
        )
        assert record.base_version == 5
        assert record.to_dict(mapping) == {mapping["bver"]: 5, mapping["v"]: 1}

    @pytest.mark.parametrize("version", [99, 0, -1, True, 1.5, "5"])
    def test_resolved_constructor_and_mutation_validate_version(self, version):
        """Reject invalid resolved versions during construction and after mutation."""
        with pytest.raises(ValueError, match="[Vv]ersion"):
            SenmlResolved(base_version=version, value=1)
        record = SenmlResolved(value=1)
        record.base_version = version
        with pytest.raises(ValueError, match="[Vv]ersion"):
            record.to_json()


class TestSenmlMetadata:
    """Check metadata types after direct record mutation."""

    @pytest.mark.parametrize(
        ("record_type", "field", "label"),
        [
            (SenmlRecord, "base_content_type", "bct"),
            (SenmlRecord, "content_type", "ct"),
            (SenmlResolved, "content_type", "ct"),
        ],
    )
    @pytest.mark.parametrize("value", [True, False, 1.0, 1.5, float("nan"), float("inf"), [], {}])
    @pytest.mark.parametrize("loader", ["construct", "dict", "json"])
    def test_invalid_content_type_inputs_are_not_coerced(
        self, record_type, field, label, value, loader
    ):  # pylint: disable=too-many-arguments,too-many-positional-arguments
        """Reject invalid content types before construction or parsing can coerce them."""
        with pytest.raises(ValueError, match="content type must be a string or integer"):
            if loader == "construct":
                record_type(value=1, **{field: value})
            elif loader == "dict":
                record_type.from_dict({label: value, "v": 1})
            else:
                record_type.from_json(json.dumps({label: value, "v": 1}))

    @pytest.mark.parametrize("value", [None, 0, 1, "1", "", "application/json"])
    def test_valid_content_type_inputs_retain_types(self, value):
        """Preserve valid integer, string, and absent content types without coercion."""
        record = SenmlRecord.from_dict({"bct": value, "ct": value, "v": 1})
        resolved = SenmlResolved.from_dict({"ct": value, "v": 1})
        assert record.base_content_type == value
        assert record.content_type == value
        assert resolved.content_type == value
        assert type(record.base_content_type) is type(value)
        assert type(record.content_type) is type(value)
        assert type(resolved.content_type) is type(value)

    @pytest.mark.parametrize("field", ["name", "unit", "base_name", "base_unit"])
    @pytest.mark.parametrize("value", [7, True, b"invalid", float("nan")])
    @pytest.mark.parametrize("serializer", ["to_dict", "to_json", "to_cbor", "to_protobuf"])
    def test_mutated_text_metadata_is_rejected(self, field, value, serializer):
        """Reject non-string metadata introduced by direct record mutation."""
        record = SenmlRecord(value=1)
        setattr(record, field, value)
        with pytest.raises(TypeError, match="must be a string"):
            getattr(record, serializer)()

    @pytest.mark.parametrize("field", ["content_type", "base_content_type"])
    @pytest.mark.parametrize("value", [True, 1.5, float("nan"), float("inf"), b"invalid"])
    def test_mutated_content_type_is_rejected(self, field, value):
        """Reject invalid content types introduced by direct record mutation."""
        record = SenmlRecord(value=1)
        setattr(record, field, value)
        with pytest.raises(TypeError, match="must be a string or integer"):
            record.to_json()

    @pytest.mark.parametrize("value", [0, "", "application/json"])
    def test_valid_content_type_metadata_is_preserved(self, value):
        """Preserve explicit zero, empty, and textual content-type metadata."""
        record = SenmlRecord(value=1, content_type=value, base_content_type=value)
        assert record.to_dict() == {"bct": value, "v": 1, "ct": value}


class TestSenmlRecord:
    """Check record encodings, mappings, validation, and schema limitations."""

    @pytest.mark.parametrize("value", [True, False, "invalid", b"invalid"])
    @pytest.mark.parametrize(
        "field", ["base_value", "base_sum", "base_time", "sum", "time", "update_time"]
    )
    @pytest.mark.parametrize("serializer", ["to_dict", "to_json", "to_cbor", "to_protobuf"])
    def test_mutated_numeric_only_fields_are_rejected(self, value, field, serializer):
        """Reject nonnumeric mutations in fields reserved for numeric data."""
        record = SenmlRecord(value=1)
        setattr(record, field, value)
        with pytest.raises(TypeError, match="must be numeric"):
            getattr(record, serializer)()

    @pytest.mark.parametrize("value", [True, False, "valid", b"valid"])
    @pytest.mark.parametrize("record_type", [SenmlRecord, SenmlResolved])
    def test_nonnumeric_measurement_values_remain_valid(self, value, record_type):
        """Keep Boolean, string, and binary measurements valid after mutation."""
        record = record_type(value=1)
        record.value = value
        assert record_type.from_json(record.to_json()).value == value

    @pytest.mark.parametrize("field", ["sum", "time", "update_time"])
    @pytest.mark.parametrize("value", [True, "invalid"])
    def test_mutated_resolved_numeric_fields_are_rejected(self, field, value):
        """Reject invalid numeric fields in mutated resolved records."""
        record = SenmlResolved(value=1)
        setattr(record, field, value)
        with pytest.raises(TypeError, match="must be numeric"):
            record.to_json()

    @pytest.mark.parametrize("version", [11, 99, 0, -1, True, 1.5, "10"])
    @pytest.mark.parametrize("record_type", [SenmlRecord, SenmlResolved])
    @pytest.mark.parametrize(
        "mapping",
        [SenmlRecord.json_mappings, SenmlRecord.cbor_mappings, SenmlRecord.protobuf_mappings],
    )
    def test_invalid_base_versions_are_rejected_before_parsing(self, version, record_type, mapping):
        """Reject invalid versions before interpreting mapped record fields."""
        with pytest.raises(ValueError, match="[Vv]ersion"):
            record_type.from_dict(
                {mapping["bver"]: version, mapping["v"]: 1}, name_mappings=mapping
            )

    @pytest.mark.parametrize("version", [1, 5, 10, None])
    def test_supported_base_versions_are_accepted(self, version):
        """Accept supported explicit versions and omitted versions."""
        record = SenmlRecord(base_version=version, value=1)
        assert record.base_version == version
        assert SenmlRecord.from_dict(record.to_dict()).base_version == version

    def test_mutated_unsupported_version_cannot_be_serialized(self):
        """Reject an unsupported version assigned after record construction."""
        record = SenmlRecord(value=1)
        record.base_version = 99
        with pytest.raises(ValueError, match="Unsupported SenML base version"):
            record.to_json()

    @pytest.mark.parametrize("version", [99, 0, -1, True, 1.5, "10"])
    def test_direct_construction_validates_base_version(self, version):
        """Validate versions supplied directly to record and pack constructors."""
        with pytest.raises(ValueError, match="[Vv]ersion"):
            SenmlRecord(base_version=version, value=1)
        with pytest.raises(ValueError, match="[Vv]ersion"):
            SenmlPack(base_version=version)

    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
    @pytest.mark.parametrize("field", ["value", "sum", "time", "update_time"])
    @pytest.mark.parametrize("record_type", [SenmlRecord, SenmlResolved])
    @pytest.mark.parametrize("serializer", ["to_dict", "to_json", "to_cbor", "to_protobuf"])
    def test_nonfinite_numeric_fields_cannot_be_serialized(
        self, value, field, record_type, serializer
    ):
        """Reject non-finite raw and resolved numeric fields across output encodings."""
        record = record_type(**{field: value})
        with pytest.raises(ValueError, match="must be finite"):
            getattr(record, serializer)()

    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
    @pytest.mark.parametrize("field", ["base_value", "base_sum", "base_time"])
    def test_nonfinite_bases_cannot_be_serialized(self, value, field):
        """Reject non-finite numeric bases before emitting JSON."""
        record = SenmlRecord(value=1, **{field: value})
        with pytest.raises(ValueError, match="must be finite"):
            record.to_json()

    @pytest.mark.parametrize("value", [b"", b"\xff", b"\xfb\xff", b"hello world"])
    @pytest.mark.parametrize("record_type", [SenmlRecord, SenmlResolved])
    def test_binary_json_uses_unpadded_base64url(self, record_type, value):
        """Use unpadded Base64url for JSON binary measurements."""
        record = record_type(name="binary", value=value)
        expected = base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

        assert json.loads(record.to_json()) == {"n": "binary", "vd": expected}
        assert record_type.from_json(record.to_json()).value == value

    @pytest.mark.parametrize("value", [b"", b"\xff", b"hello world"])
    def test_binary_cbor_retains_raw_bytes(self, value):
        """Keep CBOR binary measurements as raw bytes rather than Base64 text."""
        record = SenmlRecord(name="binary", value=value)

        assert cbor2.loads(record.to_cbor()) == {0: "binary", 8: value}
        assert SenmlRecord.from_cbor(record.to_cbor()).value == value

    @pytest.mark.parametrize(
        "mapping",
        [SenmlRecord.json_mappings, SenmlRecord.cbor_mappings, SenmlRecord.protobuf_mappings],
    )
    @pytest.mark.parametrize("value", [1, True, "text", b"\xff"])
    def test_copied_mapping_round_trip(self, mapping, value):
        """Support copied mapping dictionaries without relying on object identity."""
        mapping = dict(mapping)
        record = SenmlRecord(name="sensor", value=value)

        decoded = SenmlRecord.from_dict(record.to_dict(mapping), name_mappings=mapping)

        assert decoded.name == record.name
        assert decoded.value == value
        assert type(decoded.value) is type(value)

    def test_custom_value_labels_and_multiple_value_detection(self):
        """Honor custom value labels and reject records declaring multiple value types."""
        mapping = {**SenmlRecord.json_mappings, "v": "numeric", "vd": "binary"}
        record = SenmlRecord(value=b"\xff")
        assert (
            SenmlRecord.from_dict(record.to_dict(mapping), name_mappings=mapping).value == b"\xff"
        )
        with pytest.raises(KeyError, match="Multiple value keys"):
            SenmlRecord.from_dict({"numeric": 1, "binary": "_w"}, name_mappings=mapping)

    @pytest.mark.parametrize("field", ["base_content_type", "content_type"])
    @pytest.mark.parametrize("mapping", [SenmlRecord.cbor_mappings, SenmlRecord.protobuf_mappings])
    @pytest.mark.parametrize("value", [0, "application/json"])
    def test_unsupported_content_type_extensions_are_rejected(self, field, mapping, value):
        """Reject content-type extensions unsupported by the selected output mapping."""
        record = SenmlRecord(name="sensor", value=1, **{field: value})

        with pytest.raises(ValueError, match="not supported"):
            record.to_dict(name_mappings=mapping)

        assert record.to_dict()["bct" if field == "base_content_type" else "ct"] == value

    @pytest.mark.parametrize("value", [True, False])
    @pytest.mark.parametrize(
        "mapping",
        [SenmlRecord.json_mappings, SenmlRecord.cbor_mappings, SenmlRecord.protobuf_mappings],
    )
    def test_numeric_value_field_rejects_booleans(self, value, mapping):
        """Reject Boolean values under numeric labels while retaining Boolean labels."""
        with pytest.raises(ValueError, match="not a number"):
            SenmlRecord.from_dict({mapping["v"]: value}, name_mappings=mapping)

        assert SenmlRecord.from_dict({mapping["vb"]: value}, name_mappings=mapping).value is value

    @pytest.mark.parametrize("record_type", [SenmlRecord, SenmlResolved])
    @pytest.mark.parametrize("loader", ["dict", "json", "cbor"])
    def test_unknown_mandatory_extensions_are_rejected(self, record_type, loader):
        """Reject unknown mandatory extension labels in every supported input path."""
        data = {"n": "sensor", "v": 1, "custom_": True}
        with pytest.raises(ValueError, match="Unknown mandatory SenML labels"):
            if loader == "dict":
                record_type.from_dict(data)
            elif loader == "json":
                record_type.from_json(json.dumps(data))
            else:
                record_type.from_cbor(cbor2.dumps({0: "sensor", 2: 1, "custom_": True}))

    def test_optional_unknown_extensions_can_be_ignored(self):
        """Ignore unknown optional labels without changing recognized measurements."""
        record = SenmlRecord.from_json('{"n":"sensor","v":1,"custom":true}')
        assert record.to_dict() == {"n": "sensor", "v": 1}

    def test_recognized_mandatory_mapping_labels_are_accepted(self):
        """Accept underscore-suffixed labels explicitly recognized by a custom mapping."""
        mapping = {**SenmlRecord.json_mappings, "v": "custom_"}
        record = SenmlRecord.from_dict({"n": "sensor", "custom_": 1}, name_mappings=mapping)
        assert record.value == 1

    def test_record_and_pack_pickling_does_not_serialize_base_listeners(self):
        """Reattach runtime observers after unpickling without serializing weak listeners."""
        pack = SenmlPack()
        pack.append_dict({"bv": 10, "n": "first", "v": 2})
        record = pickle.loads(pickle.dumps(pack[0]))
        assert record.to_dict() == pack[0].to_dict()
        restored = pickle.loads(pickle.dumps(pack))
        restored[0].base_value = 20
        restored.append(SenmlRecord(name="second", value=23))
        assert restored.resolve_list()[-1]["v"] == 23

    def test_senml_record(self):  # pylint: disable=too-many-statements,too-many-locals
        """Round-trip raw records and validate broker wrapping and MIME parameters."""
        record = SenmlRecord(base_name="foobar", name="qux", value=42)
        assert record.name == "qux"
        assert isinstance(record.value, (int, float))
        assert 1000 >= record.value >= 1

        json_data = json.loads(record.to_json())
        assert json_data["bn"] == "foobar"
        assert json_data["n"] == "qux"
        assert 1000 > json_data["v"] > 1

        dict_data = record.to_dict()
        assert dict_data == json_data

        cbor_data = cbor2.loads(record.to_cbor())
        assert cbor_data[-2] == "foobar"
        assert cbor_data[0] == "qux"
        assert 1000 > cbor_data[2] > 1

        dict_data = record.to_dict(name_mappings=SenmlRecord.cbor_mappings)
        assert dict_data == cbor_data

        resolved = SenmlResolved(name="qux", value=42)
        assert resolved.name == "qux"
        assert isinstance(resolved.value, (int, float))
        assert 1000 >= resolved.value >= 1

        pbuf = record.to_protobuf()
        assert pbuf.baseName == "foobar"
        assert pbuf.name == "qux"
        assert 1000 > pbuf.value > 1

        f_pb = SenmlRecord.from_protobuf(pbuf)
        assert f_pb.name == "qux"
        assert f_pb.base_name == "foobar"
        assert isinstance(f_pb.value, (int, float))
        assert 1000 >= f_pb.value >= 1

        pure_pb = senml_pb2.Record()  # pylint: disable=no-member
        pure_pb.baseName = "pure_foobar"
        pure_pb.name = "pure_qux"
        pure_pb.baseValue = 555
        pure_pb.value = 1

        f_pb2 = SenmlRecord.from_protobuf(pure_pb)
        assert f_pb2.name == "pure_qux"
        assert f_pb2.base_name == "pure_foobar"
        assert f_pb2.base_value == 555
        assert f_pb2.value == 1.0

        rcb = record.to_protobuf_binary()
        good_mimetype = "application/protobuf; encoding=binary; message-type=senml-record"
        missing_mt = "application/protobuf; encoding=binary"
        wrong_mt = "application/protobuf; encoding=binary; message-type=other-record"
        wrong_encoding = "application/protobuf; encoding=json; message-type=senml-record"

        pack = SenmlPack.from_broker_message(good_mimetype, rcb)
        assert len(pack) == 1
        assert pack[0].name == "qux"

        with pytest.raises(ValueError):
            SenmlPack.from_broker_message(missing_mt, rcb)

        with pytest.raises(ValueError):
            SenmlPack.from_broker_message(wrong_mt, rcb)

        with pytest.raises(ValueError):
            SenmlPack.from_broker_message(wrong_encoding, rcb)
