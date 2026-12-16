"""SenML record fields and JSON, CBOR, and Protobuf conversion."""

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
# Define the commond fields and typing for sennml to process
#
# RFC8428 Section 4.3
#
#     +---------------+-------+------------+------------+------------+
#     |          Name | Label | CBOR Label | JSON Type  | XML Type   |
#     +---------------+-------+------------+------------+------------+
#     |     Base Name | bn    |         -2 | String     | string     |
#     |     Base Time | bt    |         -3 | Number     | double     |
#     |     Base Unit | bu    |         -4 | String     | string     |
#     |    Base Value | bv    |         -5 | Number     | double     |
#     |      Base Sum | bs    |         -6 | Number     | double     |
#     |  Base Version | bver  |         -1 | Number     | int        |
#     |          Name | n     |          0 | String     | string     |
#     |          Unit | u     |          1 | String     | string     |
#     |         Value | v     |          2 | Number     | double     |
#     |  String Value | vs    |          3 | String     | string     |
#     | Boolean Value | vb    |          4 | Boolean    | boolean    |
#     |    Data Value | vd    |          8 | String (*) | string (*) |
#     |           Sum | s     |          5 | Number     | double     |
#     |          Time | t     |          6 | Number     | double     |
#     |   Update Time | ut    |          7 | Number     | double     |
#     +---------------+-------+------------+------------+------------+
#
#  See RFC9193 as well for some extensions (there is no CBOR)
#
#     +-------------------+-------+------------------+---------------+
#     |              Name | Label | JSON Type        | XML Type      |
#     +-------------------+-------+------------------+---------------+
#     | Base Content-Type | bct   | String / Number  | string / int  |
#     |      Content-Type | ct    | String / Number  | string / int  |
#     +-------------------+-------+------------------+---------------+
#

import base64
import json
import math
from dataclasses import fields
from types import MappingProxyType, MethodType
from typing import Any, ClassVar, Self
from weakref import WeakMethod

import cbor2
from google.protobuf import json_format
from pydantic import field_validator
from pydantic.dataclasses import dataclass as pydantic_dataclass

from . import senml_pb2

SENML_VERSION = 10


def _parse_content_type(value: Any) -> int | str | None:
    """Preserve valid content types without Boolean or bytes coercion."""
    if value is not None and (not isinstance(value, (str, int)) or isinstance(value, bool)):
        raise ValueError("SenML content type must be a string or integer")
    return value


def validate_metadata_fields(record: Any) -> None:
    """Validate metadata types even after direct field mutation."""
    for name in ("name", "unit", "base_name", "base_unit"):
        value = getattr(record, name, None)
        if value is not None and not isinstance(value, str):
            raise TypeError(f"SenML field must be a string: {name}")
    for name in ("content_type", "base_content_type"):
        value = getattr(record, name, None)
        if value is not None and (not isinstance(value, (str, int)) or isinstance(value, bool)):
            raise TypeError(f"SenML field must be a string or integer: {name}")


def _validate_numeric_fields(record: Any, names: tuple[str, ...]) -> None:
    """Check numeric-only fields, including mutations after construction."""
    for name in names:
        value = getattr(record, name)
        if value is None:
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise TypeError(f"SenML field must be numeric: {name}")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"SenML numeric fields must be finite: {name}")


def validate_base_version(version: Any) -> int | None:
    """Reject invalid versions and semantics newer than RFC 8428."""
    if version is None:
        return None
    if not isinstance(version, int) or isinstance(version, bool) or version <= 0:
        raise ValueError("SenML base version must be a positive integer")
    if version > SENML_VERSION:
        raise ValueError(f"Unsupported SenML base version: {version}")
    return version


json_mappings = MappingProxyType(
    {
        "bver": "bver",
        "bn": "bn",
        "bt": "bt",
        "bu": "bu",
        "bv": "bv",
        "bs": "bs",
        "n": "n",
        "u": "u",
        "v": "v",
        "vs": "vs",
        "vb": "vb",
        "vd": "vd",
        "s": "s",
        "t": "t",
        "ut": "ut",
        # extensions
        "bct": "bct",
        "ct": "ct",
    }
)

cbor_mappings = MappingProxyType(
    {
        "bver": -1,
        "bn": -2,
        "bt": -3,
        "bu": -4,
        "bv": -5,
        "bs": -6,
        "n": 0,
        "u": 1,
        "v": 2,
        "vs": 3,
        "vb": 4,
        "vd": 8,
        "s": 5,
        "t": 6,
        "ut": 7,
        # extensions (unsupported in cbor)
        "bct": None,
        "ct": None,
    }
)

# protobuf uses different json field names
protobuf_mappings = MappingProxyType(
    {
        "bver": "baseVersion",
        "bn": "baseName",
        "bt": "baseTime",
        "bu": "baseUnit",
        "bv": "baseValue",
        "bs": "baseSum",
        "n": "name",
        "u": "unit",
        "v": "value",
        "vs": "stringValue",
        "vb": "boolValue",
        "vd": "dataValue",
        "s": "sum",
        "t": "time",
        "ut": "updateTime",
        # extensions (unsupported in protobuf)
        "bct": None,
        "ct": None,
    }
)


@pydantic_dataclass
class SenmlBaseFields:  # pylint: disable=too-few-public-methods
    """Base fields inherited by subsequent SenML records."""

    base_name: str | None = None
    base_time: int | float | None = None
    base_unit: str | None = None
    base_value: int | float | None = None
    base_sum: int | float | None = None
    base_version: int | None = None

    # RFC 9193
    base_content_type: int | str | None = None

    @field_validator("base_content_type", mode="before")
    @classmethod
    def validate_base_content_type(cls, value: Any) -> int | str | None:
        """Reject invalid base content types before coercion."""
        return _parse_content_type(value)

    @field_validator("base_time", "base_value", "base_sum", mode="before")
    @classmethod
    def validate_numeric_bases(cls, value: Any) -> Any:
        """Reject nonnumeric bases before Pydantic can coerce them."""
        if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)):
            raise ValueError("SenML base fields must be numeric")
        return value

    @field_validator("base_version", mode="before")
    @classmethod
    def validate_version(cls, version: Any) -> int | None:
        """Validate explicitly configured record and pack versions."""
        return validate_base_version(version)

    @staticmethod
    def _fromdata_basefields(data: dict, name_mappings=None) -> dict:
        result = {}

        if not name_mappings:
            name_mappings = json_mappings

        # Base fields
        result["base_version"] = data.get(name_mappings["bver"], None)
        result["base_name"] = data.get(name_mappings["bn"], None)
        result["base_time"] = data.get(name_mappings["bt"], None)
        result["base_unit"] = data.get(name_mappings["bu"], None)
        result["base_value"] = data.get(name_mappings["bv"], None)
        result["base_sum"] = data.get(name_mappings["bs"], None)
        result["base_content_type"] = data.get(name_mappings["bct"], None)

        return result

    def _todata_basefields(self, name_mappings=None) -> dict:
        result = {}

        validate_metadata_fields(self)
        validate_base_version(self.base_version)
        _validate_numeric_fields(self, ("base_value", "base_sum", "base_time"))

        if not name_mappings:
            name_mappings = json_mappings

        # Base fields
        if self.base_version is not None:
            result[name_mappings["bver"]] = self.base_version
        if self.base_name is not None:
            result[name_mappings["bn"]] = self.base_name
        if self.base_time is not None:
            result[name_mappings["bt"]] = self.base_time
        if self.base_unit is not None:
            result[name_mappings["bu"]] = self.base_unit
        if self.base_value is not None:
            result[name_mappings["bv"]] = self.base_value
        if self.base_sum is not None:
            result[name_mappings["bs"]] = self.base_sum
        if self.base_content_type is not None:
            if name_mappings["bct"] is None:
                raise ValueError("Base content type is not supported by this field mapping")
            result[name_mappings["bct"]] = self.base_content_type

        return result


@pydantic_dataclass
class SenmlFields:  # pylint: disable=too-few-public-methods
    """Measurement fields shared by raw and resolved records."""

    name: str | None = None
    unit: str | None = None
    # in-core represents all of the available types
    value: bytes | str | bool | int | float | None = None
    sum: int | float | None = None
    time: int | float | None = None
    update_time: int | float | None = None

    # RFC 9193
    content_type: int | str | None = None

    @field_validator("content_type", mode="before")
    @classmethod
    def validate_content_type(cls, value: Any) -> int | str | None:
        """Reject invalid measurement content types before coercion."""
        return _parse_content_type(value)

    @field_validator("sum", "time", "update_time", mode="before")
    @classmethod
    def validate_numeric_fields(cls, value: Any) -> Any:
        """Reject nonnumeric fields before Pydantic can coerce them."""
        if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)):
            raise ValueError("SenML fields must be numeric")
        return value

    @staticmethod
    def _fromdata_fields(  # pylint: disable=too-many-branches
        data: dict, name_mappings=None
    ) -> dict:
        result = {}

        if not name_mappings:
            name_mappings = json_mappings

        version_key = name_mappings.get("bver")
        if version_key is not None:
            validate_base_version(data.get(version_key))

        unknown_required = sorted(
            key
            for key in data
            if isinstance(key, str) and key.endswith("_") and key not in name_mappings.values()
        )
        if unknown_required:
            raise ValueError(f"Unknown mandatory SenML labels: {unknown_required}")

        # Data fields
        result["name"] = data.get(name_mappings["n"], None)
        result["unit"] = data.get(name_mappings["u"], None)
        vkeys = set(data) & {name_mappings[key] for key in ("v", "vb", "vs", "vd")}
        if len(vkeys) > 1:
            raise KeyError(f"Multiple value keys {vkeys} in data")
        if len(vkeys) == 1:
            if name_mappings["v"] in data:
                value = data.get(name_mappings["v"])
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    raise ValueError(f"value {value} is not a number")
            elif name_mappings["vb"] in data:
                value = data.get(name_mappings["vb"])
                if not isinstance(value, bool):
                    raise ValueError(f"value {value} is not a bool")
            elif name_mappings["vs"] in data:
                value = data.get(name_mappings["vs"])
                if not isinstance(value, str):
                    raise ValueError(f"value {value} is not a string")
            elif name_mappings["vd"] in data:
                value = data[name_mappings["vd"]]
                if name_mappings["vd"] != cbor_mappings["vd"]:
                    if not isinstance(value, str):
                        raise ValueError("Binary value must be Base64 text for this field mapping")
                    if name_mappings["vd"] == protobuf_mappings["vd"]:
                        value = base64.b64decode(value, validate=True)
                    else:
                        value = base64.b64decode(
                            value + "=" * (-len(value) % 4), altchars=b"-_", validate=True
                        )
                if not isinstance(value, (bytes, bytearray)):
                    raise ValueError(f"value {value!r} is not binary")
            else:
                raise KeyError("Unhandled value key in data")
            result["value"] = value
        result["sum"] = data.get(name_mappings["s"], None)
        result["time"] = data.get(name_mappings["t"], None)
        result["update_time"] = data.get(name_mappings["ut"], None)
        result["content_type"] = data.get(name_mappings["ct"], None)
        return result

    def _todata_fields(self, name_mappings=None) -> dict:  # pylint: disable=too-many-branches
        result = {}

        validate_metadata_fields(self)
        _validate_numeric_fields(self, ("sum", "time", "update_time"))
        if isinstance(self.value, float) and not math.isfinite(self.value):
            raise ValueError("SenML numeric fields must be finite: value")

        if not name_mappings:
            name_mappings = json_mappings

        # Data fields
        if self.name is not None:
            result[name_mappings["n"]] = self.name
        if self.unit is not None:
            result[name_mappings["u"]] = self.unit
        if self.value is not None:
            # bool must be first because bool is a subclass of int
            if isinstance(self.value, bool):
                result[name_mappings["vb"]] = self.value
            elif isinstance(self.value, (int, float)):
                result[name_mappings["v"]] = self.value
            elif isinstance(self.value, str):
                result[name_mappings["vs"]] = self.value
            elif isinstance(self.value, (bytes, bytearray)):
                if name_mappings["vd"] == cbor_mappings["vd"]:
                    result[name_mappings["vd"]] = self.value
                elif name_mappings["vd"] == protobuf_mappings["vd"]:
                    result[name_mappings["vd"]] = base64.b64encode(self.value).decode("ascii")
                else:
                    result[name_mappings["vd"]] = (
                        base64.urlsafe_b64encode(self.value).decode("ascii").rstrip("=")
                    )
            else:
                value_type = type(self.value)
                raise ValueError(f"Unhandled value type {value_type} for mapping")
        if self.sum is not None:
            result[name_mappings["s"]] = self.sum
        if self.time is not None:
            result[name_mappings["t"]] = self.time
        if self.update_time is not None:
            result[name_mappings["ut"]] = self.update_time
        if self.content_type is not None:
            if name_mappings["ct"] is None:
                raise ValueError("Content type is not supported by this field mapping")
            result[name_mappings["ct"]] = self.content_type

        return result


@pydantic_dataclass(config={"extra": "allow"})
class SenmlRecord(SenmlFields, SenmlBaseFields):
    """A measurement record with optional SenML base fields."""

    json_mappings: ClassVar[MappingProxyType] = json_mappings
    cbor_mappings: ClassVar[MappingProxyType] = cbor_mappings
    protobuf_mappings: ClassVar[MappingProxyType] = protobuf_mappings
    _base_field_names: ClassVar[frozenset[str]] = frozenset(
        field.name for field in fields(SenmlBaseFields)
    )

    def __setattr__(self, name: str, value: Any) -> None:
        previous = getattr(self, name, None)
        object.__setattr__(self, name, value)
        if name in self._base_field_names and (
            previous != value or type(previous) is not type(value)
        ):
            self._notify_base_change()

    def __delattr__(self, name: str) -> None:
        previous = getattr(self, name, None)
        object.__delattr__(self, name)
        value = getattr(self, name, None)
        if name in self._base_field_names and (
            previous != value or type(previous) is not type(value)
        ):
            self._notify_base_change()

    def _notify_base_change(self) -> None:
        listeners = self.__dict__.get("_base_change_listeners", set())
        for reference in tuple(listeners):
            listener = reference()
            if listener is None:
                listeners.discard(reference)
            else:
                listener()

    def __getstate__(self) -> dict[str, Any]:
        """Keep runtime observers out of copies and serialized records."""
        return {
            key: value for key, value in self.__dict__.items() if key != "_base_change_listeners"
        }

    def _add_base_change_listener(self, listener: MethodType) -> None:
        self.__dict__.setdefault("_base_change_listeners", set()).add(WeakMethod(listener))

    def _remove_base_change_listener(self, listener: MethodType) -> None:
        self.__dict__.get("_base_change_listeners", set()).discard(WeakMethod(listener))

    @staticmethod
    def _fromdata_mapping(data: dict, name_mappings=None) -> dict:
        result = SenmlBaseFields._fromdata_basefields(data, name_mappings=name_mappings)
        result.update(SenmlFields._fromdata_fields(data, name_mappings=name_mappings))
        return result

    @classmethod
    def from_dict(cls, data: dict, name_mappings=None) -> Self:
        """Parse a record using the selected field-name mapping."""
        data = cls._fromdata_mapping(data, name_mappings=name_mappings)
        return cls(**data)

    @classmethod
    def from_json(cls, json_data: str | bytes) -> Self:
        """Parse a JSON-encoded SenML record."""
        data = json.loads(json_data)
        data = cls._fromdata_mapping(data, name_mappings=json_mappings)
        return cls(**data)

    @classmethod
    def from_cbor(cls, cbor_data: bytes) -> Self:
        """Parse a CBOR-encoded SenML record."""
        data = cbor2.loads(cbor_data)
        data = cls._fromdata_mapping(data, name_mappings=cbor_mappings)
        return cls(**data)

    @classmethod
    def from_protobuf(cls, protobuf_data: senml_pb2.Record) -> Self:  # pylint: disable=no-member
        """Convert a generated Protobuf record into a SenML record."""
        json_data = json_format.MessageToJson(protobuf_data)
        data = json.loads(json_data)
        data = cls._fromdata_mapping(data, name_mappings=protobuf_mappings)
        return cls(**data)

    @classmethod
    def from_protobuf_binary(cls, protobuf_binary: bytes) -> Self:
        """Decode a binary Protobuf record."""
        protobuf_data = senml_pb2.Record()  # pylint: disable=no-member
        protobuf_data.ParseFromString(protobuf_binary)
        return cls.from_protobuf(protobuf_data)

    def _todata_mapping(self, name_mappings=None) -> dict:
        result = self._todata_basefields(name_mappings=name_mappings)
        result.update(self._todata_fields(name_mappings=name_mappings))
        return result

    def to_dict(self, name_mappings=None) -> dict:
        """Serialize the record using the selected field-name mapping."""
        return self._todata_mapping(name_mappings=name_mappings)

    def to_json(self) -> Any:
        """Serialize the record as JSON."""
        data = self._todata_mapping(name_mappings=json_mappings)
        return json.dumps(data)

    def to_cbor(self) -> Any:
        """Serialize the record as CBOR."""
        data = self._todata_mapping(name_mappings=cbor_mappings)
        return cbor2.dumps(data)

    def to_protobuf(self) -> senml_pb2.Record:  # pylint: disable=no-member
        """Build a generated Protobuf record."""
        data = self._todata_mapping(name_mappings=protobuf_mappings)
        json_data = json.dumps(data)
        protobuf_data = senml_pb2.Record()  # pylint: disable=no-member
        json_format.Parse(json_data, protobuf_data)
        return protobuf_data

    def to_protobuf_binary(self) -> bytes:
        """Serialize the record as binary Protobuf."""
        protobuf_data = self.to_protobuf()
        return protobuf_data.SerializeToString()


@pydantic_dataclass(config={"extra": "forbid"})
class SenmlResolved(SenmlFields):
    """Resolved measurement fields, retaining non-default SenML versions."""

    base_version: int | None = None

    json_mappings: ClassVar[MappingProxyType] = json_mappings
    cbor_mappings: ClassVar[MappingProxyType] = cbor_mappings
    protobuf_mappings: ClassVar[MappingProxyType] = protobuf_mappings

    @field_validator("base_version", mode="before")
    @classmethod
    def validate_version(cls, version: Any) -> int | None:
        """Reject invalid or unsupported resolved-record versions."""
        return validate_base_version(version)

    @staticmethod
    def _fromdata_mapping(data: dict, name_mappings=None) -> dict:
        if not name_mappings:
            name_mappings = json_mappings
        result = SenmlFields._fromdata_fields(data, name_mappings=name_mappings)
        version_key = name_mappings.get("bver")
        result["base_version"] = data.get(version_key) if version_key is not None else None
        return result

    @classmethod
    def from_dict(cls, data: dict, name_mappings=None) -> Self:
        """Parse a record using the selected field-name mapping."""
        data = cls._fromdata_mapping(data, name_mappings=name_mappings)
        return cls(**data)

    @classmethod
    def from_json(cls, json_data: str | bytes) -> Self:
        """Parse a JSON-encoded SenML record."""
        data = json.loads(json_data)
        data = cls._fromdata_mapping(data, name_mappings=json_mappings)
        return cls(**data)

    @classmethod
    def from_cbor(cls, cbor_data: bytes) -> Self:
        """Parse a CBOR-encoded SenML record."""
        data = cbor2.loads(cbor_data)
        data = cls._fromdata_mapping(data, name_mappings=cbor_mappings)
        return cls(**data)

    @classmethod
    def from_protobuf(cls, protobuf_data: senml_pb2.Record) -> Self:  # pylint: disable=no-member
        """Convert a generated Protobuf record into a SenML record."""
        json_data = json_format.MessageToJson(protobuf_data)
        data = json.loads(json_data)
        data = cls._fromdata_mapping(data, name_mappings=protobuf_mappings)
        return cls(**data)

    def _todata_mapping(self, name_mappings=None) -> dict:
        if not name_mappings:
            name_mappings = json_mappings
        validate_base_version(self.base_version)
        result = self._todata_fields(name_mappings=name_mappings)
        if self.base_version is not None and self.base_version != SENML_VERSION:
            result[name_mappings["bver"]] = self.base_version
        return result

    def to_dict(self, name_mappings=None) -> dict:
        """Serialize the record using the selected field-name mapping."""
        return self._todata_mapping(name_mappings=name_mappings)

    def to_json(self) -> Any:
        """Serialize the record as JSON."""
        data = self._todata_mapping(name_mappings=json_mappings)
        return json.dumps(data)

    def to_cbor(self) -> Any:
        """Serialize the record as CBOR."""
        data = self._todata_mapping(name_mappings=cbor_mappings)
        return cbor2.dumps(data)

    def to_protobuf(self) -> senml_pb2.Record:  # pylint: disable=no-member
        """Build a generated Protobuf record."""
        data = self._todata_mapping(name_mappings=protobuf_mappings)
        json_data = json.dumps(data)
        protobuf_data = senml_pb2.Record()  # pylint: disable=no-member
        json_format.Parse(json_data, protobuf_data)
        return protobuf_data
