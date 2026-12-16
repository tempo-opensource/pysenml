"""Test resolved measurement absence, version preservation after deletion, and stable chronological ordering."""

import json

import cbor2
import pytest

from senml import SenmlPack, SenmlRecord


class TestSenmlResolution:
    """Keep metadata separate from real measurements across loaders."""

    @pytest.mark.parametrize("version", [None, 5, 10])
    @pytest.mark.parametrize("operation", ["first", "slice", "stepped-slice", "last"])
    def test_deletion_preserves_remaining_pack_version(self, version, operation):
        """Preserve the effective pack version after index or slice deletion."""
        pack = SenmlPack(base_version=version)
        for index in range(4):
            pack.append(
                SenmlRecord(name=f"sensor/{index}", value=index, time=1_700_000_000 + index)
            )
        if operation == "first":
            del pack[0]
        elif operation == "slice":
            del pack[:2]
        elif operation == "stepped-slice":
            del pack[::2]
        else:
            del pack[-1]

        assert pack[0].base_version == version
        for record in pack.resolve_list():
            assert record.get("bver") == (5 if version == 5 else None)
        serialized = json.loads(pack.to_json())
        assert serialized[0].get("bver") == version
        pack.append(SenmlRecord(name="next", value=4, time=1_700_000_005))
        assert pack.resolve_list()[-1].get("bver") == (5 if version == 5 else None)

    def test_deleting_all_records_still_restores_constructor_defaults(self):
        """Restore default version behavior when deletion empties the pack."""
        pack = SenmlPack()
        pack.append(SenmlRecord(base_version=5, value=1))
        del pack[:]
        pack.append(SenmlRecord(value=2))
        assert pack.to_list() == [{"v": 2}]

    def test_resolution_is_chronological_stable_and_does_not_reorder_packed_data(self):
        """Sort resolved timestamps stably without changing packed order or base inheritance."""
        records = [
            {"bn": "site/", "bt": 1_700_000_000, "n": "late", "t": 10, "v": 1},
            {"n": "early", "t": -1, "v": 2},
            {"bn": "other/", "n": "equal-first", "t": 0, "v": 3},
            {"n": "equal-second", "t": 0, "v": 4},
        ]
        pack = SenmlPack()
        pack.extend_list(records)
        resolved = pack.resolve_list()
        assert [record["n"] for record in resolved] == [
            "site/early",
            "other/equal-first",
            "other/equal-second",
            "site/late",
        ]
        assert [record["t"] for record in resolved] == [
            1_699_999_999,
            1_700_000_000,
            1_700_000_000,
            1_700_000_010,
        ]
        assert json.loads(pack.resolve_json()) == resolved
        assert pack.to_list() == records

    def test_chronological_resolution_uses_selected_field_mapping(self):
        """Sort resolved records using the selected mapping's timestamp label."""
        pack = SenmlPack()
        pack.extend_list(
            [
                {"n": "later", "t": 1_700_000_002, "v": 1},
                {"n": "earlier", "t": 1_700_000_001, "v": 2},
            ]
        )
        for mapping in (SenmlRecord.cbor_mappings, SenmlRecord.protobuf_mappings):
            resolved = pack.resolve_list(name_mappings=mapping)
            assert [record[mapping["n"]] for record in resolved] == ["earlier", "later"]

    @pytest.mark.parametrize("loader", ["dict", "json", "cbor", "protobuf"])
    def test_metadata_only_records_do_not_invent_measurements(self, loader):
        """Preserve measurement absence while retaining real zero and Boolean readings."""
        records = [
            {"bn": "site/", "bt": 1_700_000_000},
            {"n": "zero", "v": 0},
            {"n": "disabled", "vb": False},
        ]
        pack = SenmlPack()
        if loader == "dict":
            for data in records:
                pack.append_dict(data)
        elif loader == "json":
            pack.extend_json(json.dumps(records))
        elif loader == "cbor":
            pack.from_cbor(
                cbor2.dumps(
                    [
                        SenmlRecord.from_dict(data).to_dict(SenmlRecord.cbor_mappings)
                        for data in records
                    ]
                )
            )
        else:
            pack.extend_list(records)
            pack = SenmlPack.from_protobuf_binary(pack.to_protobuf_binary())

        assert pack.resolve_list() == [
            {"n": "site/", "t": 1_700_000_000},
            {"n": "site/zero", "t": 1_700_000_000, "v": 0},
            {"n": "site/disabled", "t": 1_700_000_000, "vb": False},
        ]
        assert json.loads(pack.resolve_json()) == pack.resolve_list()

    @pytest.mark.parametrize("empty", [False, True])
    @pytest.mark.parametrize("field", ["base_value", "base_sum"])
    def test_extend_cannot_add_measurements_to_metadata_only_records(self, empty, field):
        """Reject extensions that would turn source metadata into numeric measurements."""
        source = SenmlPack()
        source.append_dict({"bn": "site/", "bt": 1_700_000_000})
        destination = SenmlPack(**{field: 10})
        if not empty:
            destination.append(SenmlRecord(name="existing", value=11, sum=12))
        before = destination.to_list()
        with pytest.raises(ValueError, match="without adding"):
            destination.extend(source)
        assert destination.to_list() == before

    def test_empty_metadata_pack_extension_preserves_measurement_absence(self):
        """Extend an empty pack without inventing values for source metadata."""
        source = SenmlPack()
        source.append_dict({"bn": "site/", "bt": 1_700_000_000})
        destination = SenmlPack()
        destination.extend(source)
        assert destination.resolve_list() == source.resolve_list()
        assert "v" not in destination.resolve_list()[0]
