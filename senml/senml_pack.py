"""SenML pack collection, base-field handling, and serialization."""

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
# pack object

import copy
import json
from dataclasses import fields
from email.message import Message
from typing import Self

import cbor2

from . import senml_pb2
from .senml_record import (
    SENML_VERSION,
    SenmlBaseFields,
    SenmlRecord,
    SenmlResolved,
    cbor_mappings,
    json_mappings,
    protobuf_mappings,
    validate_base_version,
    validate_metadata_fields,
)
from .senml_time import senml_isabstime, senml_mktime


class SenmlPackIterator:
    """an iterator to walk over all records in a pack"""

    def __init__(self, records):
        self._list = records
        self._index = 0

    def __iter__(self):
        return self

    def __next__(self):
        if self._index < len(self._list):
            res = self._list[self._index]
            self._index += 1
            return res
        raise StopIteration()


class SenmlPack:  # pylint: disable=too-many-public-methods
    """
    Represents a senml pack.

    A pack represents a list of records and the methods to add to that
    list and resolve the records after packing. Records in the list are
    considered partial since they can rely on data in previous records
    of metadata in the pack itself.
    """

    json_mappings = json_mappings
    cbor_mappings = cbor_mappings
    protobuf_mappings = protobuf_mappings

    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        base_name=None,
        base_time=None,
        base_unit=None,
        base_value=None,
        base_sum=None,
        base_version=None,
        base_content_type=None,
    ):
        """
        initialize the object
        :param name: {string} the name of the pack
        """
        self._nowish = None
        self._basefields: SenmlBaseFields = SenmlBaseFields(
            base_name=base_name,
            base_time=base_time,
            base_unit=base_unit,
            base_value=base_value,
            base_sum=base_sum,
            base_version=base_version,
            base_content_type=base_content_type,
        )

        # Active bases can change without changing the defaults restored by clear().
        self._records_basefields: SenmlBaseFields = copy.copy(self._basefields)
        self._records: list[SenmlRecord] = []
        self._bases_dirty = False

    def __setstate__(self, state):
        self.__dict__.update(state)
        for record in self._records:
            record._add_base_change_listener(
                self._mark_bases_dirty
            )  # pylint: disable=protected-access
        self._bases_dirty = True

    def __iter__(self):
        return SenmlPackIterator(self._records)

    def __len__(self):
        return len(self._records)

    def __getitem__(self, item):
        return self._records[item]

    def __setitem__(self, key, value):
        records = list(value) if isinstance(key, slice) else [value]
        if any(not isinstance(record, SenmlRecord) for record in records):
            raise TypeError("invalid type of param, SenmlRecord expected")
        if isinstance(key, slice):
            value = records
        removed = self._records[key]
        removed = removed if isinstance(key, slice) else [removed]
        version = self._records[0].base_version if self._records else None
        proposed = self._records.copy()
        proposed[key] = value
        if proposed:
            if proposed[0].base_version is not None:
                version = proposed[0].base_version
            validate_base_version(version)
            effective_version = SENML_VERSION if version is None else version
            for record in proposed:
                validate_base_version(record.base_version)
                if record.base_version is not None and record.base_version != effective_version:
                    raise ValueError("All records in a SenML pack must use the same base version")
        self._records[key] = value
        if self._records and self._records[0].base_version is None and version is not None:
            self._records[0].base_version = version
        for record in records:
            record._add_base_change_listener(
                self._mark_bases_dirty
            )  # pylint: disable=protected-access
        self._untrack_removed_records(removed)
        self._rebuild_active_bases()

    def __delitem__(self, key):
        removed = self._records[key]
        removed = removed if isinstance(key, slice) else [removed]
        version = self._records[0].base_version if self._records else None
        del self._records[key]
        if self._records and self._records[0].base_version is None and version is not None:
            self._records[0].base_version = version
        self._untrack_removed_records(removed)
        self._rebuild_active_bases()

    def _mark_bases_dirty(self) -> None:
        self._bases_dirty = True

    def _untrack_removed_records(self, records: list[SenmlRecord]) -> None:
        remaining = {id(record) for record in self._records}
        for record in records:
            if id(record) not in remaining:
                # pylint: disable-next=protected-access
                record._remove_base_change_listener(self._mark_bases_dirty)

    def _rebuild_active_bases(self) -> None:
        """Recompute inherited bases after structural or in-place record edits."""
        if not self._records:
            self.clear()
            return
        self._records_basefields = SenmlBaseFields()
        if self._nowish is None:
            self._nowish = senml_mktime()
        for record in self._records:
            for field in fields(self._records_basefields):
                value = getattr(record, field.name)
                if value is not None:
                    setattr(self._records_basefields, field.name, value)
        self._bases_dirty = False

    def __enter__(self):
        """
        for supporting the 'with' statement
        :return: self
        """
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """
        :return: None
        """

    def __repr__(self):
        return f"<SenmlPack base_name={self.base_name} records={len(self._records)}>"

    @property
    def base_name(self):
        """Get the base name of the pack

        This is the default to be used if an individual record
        does not have a name.
        :return: a string
        """
        return self._basefields.base_name

    @base_name.setter
    def base_name(self, name: str):
        if name is not None and not isinstance(name, str):
            raise ValueError(f"base name {type(name)} is not a string")
        self._basefields.base_name = name

    @property
    def base_value(self):
        """Get the base value of the pack.

        The value of the records will be subtracted by this value during
        rendering.  While parsing, this value is added to the value of
        the records.
        :return: a number
        """
        return self._basefields.base_value

    @base_value.setter
    def base_value(self, value: float):
        if value is not None and not isinstance(value, (int, float)):
            raise ValueError(f"base value {type(value)} is not a number")
        self._basefields.base_value = value

    @property
    def base_sum(self):
        """Get the base sum for the pack instance

        :return: a number
        """
        return self._basefields.base_sum

    @base_sum.setter
    def base_sum(self, value: float):
        if value is not None and not isinstance(value, (int, float)):
            raise ValueError(f"base sum {type(value)} is not a number")
        self._basefields.base_sum = value

    @property
    def base_time(self):
        """Get the base time assigned to this pack object.

        While packing, this value will be subtracted from the value of the
        records when they are also in absolute time
        :return: unix time stamp representing the base time
        """
        return self._basefields.base_time

    @base_time.setter
    def base_time(self, value: float):
        if value is not None and not isinstance(value, (int, float)):
            raise ValueError(f"base time {type(value)} is not a number")
        self._basefields.base_time = value

    @property
    def base_content_type(self):
        """
        Get the base content type assigned to this pack object.
        :return: number or string representing the base content type
        """
        return self._basefields.base_content_type

    @base_content_type.setter
    def base_content_type(self, value: int | str):
        if value is not None and not isinstance(value, (int, str)):
            raise ValueError(f"base content type {type(value)} is not a number or string")
        self._basefields.base_content_type = value

    def _check_version(self, version: int | None) -> None:
        """Keep a pack within one supported SenML version."""
        validate_base_version(version)
        if self._records and version is not None:
            current = self._records[0].base_version
            if version != (current if current is not None else SENML_VERSION):
                raise ValueError("All records in a SenML pack must use the same base version")

    # Packing applies each independent base field before storing the record.
    # pylint: disable-next=too-many-branches,too-many-statements
    def append(self, item: SenmlRecord) -> None:
        """Adds a record item to the end of the list of packed records

        The algorithm adjusts the record before adding to the list according
        to RFC 8428 so the "compressed" form of the record is in the list
        :param item: {SenmlRecord} the item that needs to be added to the pack
        :return: None
        """
        if not isinstance(item, SenmlRecord):
            raise TypeError("invalid type of param, SenmlRecord expected")
        self._check_version(item.base_version)
        validate_metadata_fields(item)
        for name in ("base_value", "base_sum", "base_time", "sum", "time", "update_time"):
            value = getattr(item, name)
            if value is not None and (
                not isinstance(value, (int, float)) or isinstance(value, bool)
            ):
                raise TypeError(f"SenML field must be numeric: {name}")
        if self._bases_dirty:
            self._rebuild_active_bases()

        #
        # Create a pack record based upon the current state the list and
        # a shallow copy of the data to support the modifications
        #
        packitem = copy.copy(item)
        bases = copy.copy(self._records_basefields)
        nowish = self._nowish
        if not self._records:
            nowish = senml_mktime()
            for field in fields(self._basefields):
                ourvalue = getattr(self._basefields, field.name)
                theirvalue = getattr(packitem, field.name)
                if ourvalue is not None and theirvalue is None:
                    theirvalue = ourvalue
                    setattr(packitem, field.name, theirvalue)

                # set the records basefields from the first packitem
                setattr(bases, field.name, theirvalue)
        else:
            # pack a subsequent record and adjust with the base fields
            for field in fields(bases):
                ourvalue = getattr(bases, field.name)
                theirvalue = getattr(packitem, field.name)
                if theirvalue is not None:
                    if ourvalue == theirvalue:
                        setattr(packitem, field.name, None)
                    elif ourvalue != theirvalue:
                        setattr(bases, field.name, theirvalue)

        # Translate the packitems based upon the base fields
        if packitem.name is not None and bases.base_name is not None:
            packitem.name = packitem.name.removeprefix(bases.base_name)
            if not packitem.name:
                packitem.name = None
        if packitem.time is not None and bases.base_time is not None:
            if packitem.time == bases.base_time and senml_isabstime(packitem.time):
                packitem.time = None
            elif senml_isabstime(packitem.time):
                offset = packitem.time - bases.base_time
                if offset + bases.base_time == packitem.time:
                    packitem.time = offset
                elif abs(bases.base_time) < float("inf"):
                    packitem.base_time = 0
                    bases.base_time = 0
        if (
            packitem.unit is not None
            and bases.base_unit is not None
            and packitem.unit == bases.base_unit
        ):
            packitem.unit = None
        if (
            isinstance(packitem.value, (int, float))
            and not isinstance(packitem.value, bool)
            and isinstance(bases.base_value, (int, float))
        ):
            offset = packitem.value - bases.base_value
            if offset + bases.base_value == packitem.value:
                packitem.value = offset
            elif abs(bases.base_value) < float("inf"):
                # A zero base preserves measurements lost to floating-point cancellation.
                packitem.base_value = 0
                bases.base_value = 0
        if isinstance(packitem.sum, (int, float)) and isinstance(bases.base_sum, (int, float)):
            offset = packitem.sum - bases.base_sum
            if offset + bases.base_sum == packitem.sum:
                packitem.sum = offset
            elif abs(bases.base_sum) < float("inf"):
                packitem.base_sum = 0
                bases.base_sum = 0

        # pylint: disable-next=protected-access
        packitem._add_base_change_listener(self._mark_bases_dirty)
        self._records.append(packitem)
        self._records_basefields = bases
        self._nowish = nowish

    def _append_packed(self, item: SenmlRecord) -> None:
        """Ingest encoded offsets without applying packing arithmetic again."""
        self._check_version(item.base_version)
        packitem = copy.copy(item)
        if not self._records:
            self._records_basefields = SenmlBaseFields()
            if self._nowish is None:
                self._nowish = senml_mktime()
            for field in fields(self._basefields):
                if getattr(packitem, field.name) is None:
                    setattr(packitem, field.name, getattr(self._basefields, field.name))
        for field in fields(self._records_basefields):
            value = getattr(packitem, field.name)
            if value is not None:
                setattr(self._records_basefields, field.name, value)
        # pylint: disable-next=protected-access
        packitem._add_base_change_listener(self._mark_bases_dirty)
        self._records.append(packitem)

    def append_dict(self, data: dict) -> None:
        """Append an already-packed record using JSON field names."""
        senml_record = SenmlRecord.from_dict(data, name_mappings=json_mappings)
        self._append_packed(senml_record)

    def append_json(self, json_data: str | bytes) -> None:
        """Append one already-packed JSON-encoded record."""
        self.append_dict(json.loads(json_data))

    @staticmethod
    def _validate_extension(records: list[SenmlRecord], destination_bases: SenmlBaseFields) -> None:
        """Reject inherited bases that cannot be reset without changing source fields."""
        source_bases = SenmlBaseFields()
        for record in records:
            for field in fields(source_bases):
                value = getattr(record, field.name)
                if value is not None:
                    setattr(source_bases, field.name, value)
            if (
                destination_bases.base_content_type is not None
                and source_bases.base_content_type is None
                and record.content_type is None
            ):
                raise ValueError("Cannot extend without inheriting the destination content type")
            if (
                destination_bases.base_sum is not None
                and source_bases.base_sum is None
                and record.sum is None
            ):
                raise ValueError("Cannot extend without adding a sum measurement")
            if (
                destination_bases.base_value is not None
                and source_bases.base_value is None
                and record.value is None
            ):
                raise ValueError("Cannot extend without adding a value measurement")

    def extend(self, other: Self) -> None:  # pylint: disable=too-many-branches
        """
        Extend with already-packed records without recompressing their offsets.
        Raise ValueError if inherited bases would introduce fields absent in the source.
        :param other: {SenmlPack} the other pack that needs to be added to the list
        :return: None
        """
        if not isinstance(other, SenmlPack):
            raise TypeError("invalid type of param, SenmlPack expected")

        records = [copy.copy(item) for item in other]
        if not records:
            return
        source_version = records[0].base_version
        source_version = source_version if source_version is not None else SENML_VERSION
        self._check_version(source_version)
        for record in records:
            record.to_dict()
            if record.base_version is not None and record.base_version != source_version:
                raise ValueError("All records in a SenML pack must use the same base version")
        if self._bases_dirty:
            self._rebuild_active_bases()
        destination_bases = self._records_basefields if self._records else self._basefields
        self._validate_extension(records, destination_bases)
        source_now = other._nowish  # pylint: disable=protected-access
        assert source_now is not None
        if not self._records:
            self._nowish = source_now
        assert self._nowish is not None
        clock_offset = source_now - self._nowish

        # An independent pack starts with neutral bases, not the destination's last bases.
        resets = {
            "base_name": "",
            "base_time": 0,
            "base_unit": "",
            "base_value": 0,
            "base_sum": 0,
            "base_version": SENML_VERSION,
        }
        for field, neutral in resets.items():
            if getattr(records[0], field) is None and getattr(destination_bases, field) is not None:
                setattr(records[0], field, neutral)

        source_base_time = 0
        for index, item in enumerate(records):
            if item.base_time is not None:
                source_base_time = item.base_time
            if clock_offset:
                # Classify the effective timestamp exactly as resolve_list() does.
                timestamp = source_base_time + (item.time or 0)
                if not senml_isabstime(timestamp):
                    timestamp += source_now
                    if not senml_isabstime(timestamp):
                        timestamp -= self._nowish
                # Zero bases avoid reclassifying offsets at the absolute-time threshold.
                if index == 0 or item.base_time is not None:
                    item.base_time = 0
                item.time = timestamp
            self._append_packed(item)

    def extend_list(self, data: list) -> None:
        """Append packed records from a list of JSON-style dictionaries."""
        records = data
        if isinstance(records, dict):
            records = [records]
        for record in records:
            senml_record = SenmlRecord.from_dict(record, name_mappings=json_mappings)
            self._append_packed(senml_record)

    def extend_json(self, json_data: str | bytes) -> None:
        """Append records from a JSON object or array."""
        self.extend_list(json.loads(json_data))

    def clear(self):
        """
        clear the list of the pack and reset bases to defaults
        :return: None
        """
        self._records_basefields = copy.copy(self._basefields)
        removed = self._records
        self._records = []
        self._untrack_removed_records(removed)
        self._nowish = None
        self._bases_dirty = False

    def to_list(self, name_mappings=None):
        """
        render the content of this object to a list
        :return: a list representing the senml pack object
        """
        converted = []
        if not name_mappings:
            name_mappings = json_mappings
        for record in self._records:
            self._check_version(record.base_version)
            converted.append(record.to_dict(name_mappings=name_mappings))
        return converted

    def to_json(self):
        """
        render the content of this object to a string.
        :return: a string representing the senml pack object
        """
        return json.dumps(self.to_list())

    def to_protobuf(self) -> senml_pb2.Message:  # pylint: disable=no-member
        """
        render the content of this object to a protobuf message.
        :return: a protobuf message representing the senml pack object
        """
        converted = self.to_list(name_mappings=protobuf_mappings)
        # The Protobuf schema lacks presence tracking for baseName, so empty resets are lost.
        # Expand names across the pack when needed to preserve resolved signal names.
        if any(record.get("baseName") == "" for record in converted):
            base_name = ""
            for record in converted:
                base_name = record.pop("baseName", base_name)
                record["name"] = f"{base_name}{record.get('name', '')}"
        pack = senml_pb2.Message()  # pylint: disable=no-member
        for record in converted:
            r = pack.pack.add()
            for key, value in record.items():
                setattr(r, key, value)
        return pack

    def to_protobuf_binary(self) -> bytes:
        """
        render the content of this object to a protobuf binary array.
        :return: a byte array representing the senml pack object
        """
        message = self.to_protobuf()
        return message.SerializeToString()

    @classmethod
    def from_protobuf_binary(cls, data: bytes) -> Self:
        """
        parse a protobuf binary array to a senml pack structure.
        :param data: a byte array.
        :return: SenmlPack object
        """
        message = senml_pb2.Message()  # pylint: disable=no-member
        message.ParseFromString(data)
        pack = cls()
        for record in message.pack:
            pack._append_packed(SenmlRecord.from_protobuf(record))
        return pack

    @classmethod
    def from_broker_message(cls, mimetype: str, data: bytes) -> Self:
        """
        Parse a mimetype and data byte array to a senml pack structure.

        Note that data could be a single record or a pack of records and either
        will be handled accordingly.

        :param mimetype: the mimetype of the data
        :param data: a byte array
        :return: SenmlPack object
        """
        em = Message()
        em["content-type"] = mimetype
        content_type = em.get_content_type()
        if content_type not in ("application/protobuf", "application/senml+protobuf"):
            raise ValueError(f"unsupported mimetype {em.get_content_type()}")
        # check for encoding key:
        if em.get_param("encoding") != "binary":
            raise ValueError(f"unsupported encoding {em.get_param('encoding')}")

        # check for message-type
        mt = em.get_param("message-type")
        if content_type == "application/senml+protobuf":
            if mt is not None and mt != "senml-pack":
                raise ValueError("application/senml+protobuf requires a SenML pack")
            mt = "senml-pack"
        if mt not in ("senml-pack", "senml-record"):
            raise ValueError(f"unsupported message-type {em.get_param('message-type')}")

        if mt == "senml-record":
            # single record - wrap into a pack
            record = SenmlRecord.from_protobuf_binary(data)
            pack = cls()
            pack._append_packed(record)
            return pack

        return cls.from_protobuf_binary(data)

    def from_cbor(self, data):
        """
        parse a cbor data byte array to a senml pack structure.
        :param data: a byte array.
        :return: None
        """
        records = cbor2.loads(data)  # load the raw senml data
        if isinstance(records, dict):
            records = [records]
        for record in records:
            senml_record = SenmlRecord.from_dict(record, name_mappings=cbor_mappings)
            self._append_packed(senml_record)

    def to_cbor(self):
        """
        render the content of this object to a cbor byte array
        :return: a byte array
        """
        return cbor2.dumps(self.to_list(name_mappings=cbor_mappings))

    def resolve_list(self, name_mappings=None):  # pylint: disable=too-many-branches
        """
        From RFC8428 Section 4.6

        A SenML Record is referred to as "resolved" if it does not contain
        any base values, i.e., labels starting with the character "b", except
        for Base Version fields (see below), and has no relative times.  To
        resolve the Records, the applicable base values of the SenML Pack (if
        any) are applied to the Record.  That is, for the base values in the
        Record or before the Record in the Pack, Name and Base Name are
        concatenated, the Base Time is added to the time of the Record, the
        Base Unit is applied to the Record if it did not contain a Unit, etc.
        In addition, the Records need to be in chronological order in the
        Pack.
        """
        converted = []
        if not name_mappings:
            name_mappings = json_mappings

        basefields: SenmlBaseFields = SenmlBaseFields()
        for record in self._records:
            self._check_version(record.base_version)
            # Validate before resolution can discard unused bases or coerce fields.
            record.to_dict()
            # Appending or ingesting the first record establishes relative-time resolution.
            assert self._nowish is not None
            for field in fields(basefields):
                theirvalue = getattr(record, field.name)
                if theirvalue is not None:
                    setattr(basefields, field.name, theirvalue)

            resolved = SenmlResolved(base_version=basefields.base_version)

            # Resolve name
            resolved.name = (
                f"{basefields.base_name if basefields.base_name is not None else ''}"
                f"{record.name if record.name is not None else ''}"
            )

            # Resolve unit
            if record.unit is not None:
                resolved.unit = record.unit
            elif basefields.base_unit is not None:
                resolved.unit = basefields.base_unit

            # Resolve value and sum
            if record.value is not None:
                resolved.value = record.value
                if (
                    isinstance(resolved.value, (int, float))
                    and not isinstance(resolved.value, bool)
                    and isinstance(basefields.base_value, (int, float))
                ):
                    resolved.value += basefields.base_value
            elif basefields.base_value is not None:
                resolved.value = basefields.base_value
            if record.sum is not None:
                resolved.sum = record.sum
                if isinstance(resolved.sum, (int, float)) and isinstance(
                    basefields.base_sum, (int, float)
                ):
                    resolved.sum += basefields.base_sum
            elif basefields.base_sum is not None:
                resolved.sum = basefields.base_sum

            # Resolve time
            if not isinstance(record.time, (int, float)):
                resolved.time = 0
            else:
                resolved.time = record.time
            if isinstance(basefields.base_time, (int, float)):
                resolved.time += basefields.base_time
            if not senml_isabstime(resolved.time):
                resolved.time += self._nowish

            # Resolve update time
            if record.update_time is not None:
                resolved.update_time = record.update_time

            # Resolve content type
            if record.content_type is not None:
                resolved.content_type = record.content_type
            elif basefields.base_content_type is not None:
                resolved.content_type = basefields.base_content_type

            converted.append(resolved.to_dict(name_mappings=name_mappings))

        return sorted(converted, key=lambda record: record[name_mappings["t"]])

    def resolve_json(self):
        """
        render the content of this object to a string.
        :return: a string representing the senml pack object
        """
        return json.dumps(self.resolve_list())
