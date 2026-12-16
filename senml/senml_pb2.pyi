from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Record(_message.Message):
    __slots__ = ("baseName", "baseTime", "baseUnit", "baseVersion", "baseValue", "baseSum", "name", "unit", "time", "updateTime", "value", "stringValue", "dataValue", "boolValue", "sum")
    BASENAME_FIELD_NUMBER: _ClassVar[int]
    BASETIME_FIELD_NUMBER: _ClassVar[int]
    BASEUNIT_FIELD_NUMBER: _ClassVar[int]
    BASEVERSION_FIELD_NUMBER: _ClassVar[int]
    BASEVALUE_FIELD_NUMBER: _ClassVar[int]
    BASESUM_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    UNIT_FIELD_NUMBER: _ClassVar[int]
    TIME_FIELD_NUMBER: _ClassVar[int]
    UPDATETIME_FIELD_NUMBER: _ClassVar[int]
    VALUE_FIELD_NUMBER: _ClassVar[int]
    STRINGVALUE_FIELD_NUMBER: _ClassVar[int]
    DATAVALUE_FIELD_NUMBER: _ClassVar[int]
    BOOLVALUE_FIELD_NUMBER: _ClassVar[int]
    SUM_FIELD_NUMBER: _ClassVar[int]
    baseName: str
    baseTime: float
    baseUnit: str
    baseVersion: int
    baseValue: float
    baseSum: float
    name: str
    unit: str
    time: float
    updateTime: float
    value: float
    stringValue: str
    dataValue: str
    boolValue: bool
    sum: float
    def __init__(self, baseName: _Optional[str] = ..., baseTime: _Optional[float] = ..., baseUnit: _Optional[str] = ..., baseVersion: _Optional[int] = ..., baseValue: _Optional[float] = ..., baseSum: _Optional[float] = ..., name: _Optional[str] = ..., unit: _Optional[str] = ..., time: _Optional[float] = ..., updateTime: _Optional[float] = ..., value: _Optional[float] = ..., stringValue: _Optional[str] = ..., dataValue: _Optional[str] = ..., boolValue: bool = ..., sum: _Optional[float] = ...) -> None: ...

class Message(_message.Message):
    __slots__ = ("pack",)
    PACK_FIELD_NUMBER: _ClassVar[int]
    pack: _containers.RepeatedCompositeFieldContainer[Record]
    def __init__(self, pack: _Optional[_Iterable[_Union[Record, _Mapping]]] = ...) -> None: ...
