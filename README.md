# PySenML

Python library for Sensor Measurement Lists (SenML), with JSON, CBOR, and
Protocol Buffers encoding and decoding. Includes typed records, base-field
resolution, measurement units, and MIME-based payload decoding.

Requires Python 3.13 or later. Runtime dependencies are installed automatically.
The distribution is named `pysenml`; the Python import is `senml`.

## Installation

Install from the public Git repository:

```sh
uv add "pysenml @ git+https://github.com/tempo-opensource/pysenml.git"
```

For reproducible installations, append `@<tag-or-commit>` to the Git URL.

## Usage

```python
from senml import SenmlPack, SenmlRecord, SenmlUnits

pack = SenmlPack()
pack.append(SenmlRecord(
    name="temperature",
    unit=SenmlUnits.SENML_UNIT_DEGREES_CELSIUS,
    value=23.5,
))

json_payload = pack.to_json()
protobuf_payload = pack.to_protobuf_binary()
decoded = SenmlPack.from_protobuf_binary(protobuf_payload)
records = decoded.resolve_list()
```

For broker messages, supply the message's MIME type and payload:

```python
pack = SenmlPack.from_broker_message(
    "application/senml+protobuf;encoding=binary",
    protobuf_payload,
)
```

This MIME type denotes a pack. The
`application/protobuf; encoding=binary; message-type=senml-pack` and
`message-type=senml-record` forms are also supported.

The public API also includes `SenmlResolved`, `SenmlNames`, `senml_isabstime`,
and `senml_mktime`. Generated Protobuf types are available in `senml.senml_pb2`.

## Records and Packs

`extend()` combines independent packs without inheriting unrelated destination
bases. It raises `ValueError` before adding any records if conflicting numeric
or content-type bases cannot be cleared without adding measurements or metadata
absent from the source. Stored records remain mutable; base-field edits through
indexing or iteration invalidate the active-base cache.

Parsing rejects unrecognized labels ending in `_`, which denote mandatory SenML
extensions. Unknown optional labels may be ignored. SenML JSON binary values
use unpadded Base64url.

## Compatibility

PySenML is based on
[KPN's SenML Python library](https://github.com/kpn-iot/senml-python-library),
but is not a drop-in replacement for `kpn_senml`.

The API provides flat record packs with `append()` and `extend()`, rather than
nested packs with `add()`/`remove()` and actuator callbacks. Records use Pydantic
validation, and packs support explicit base-field resolution and Protobuf
serialization. Applications migrating from another SenML implementation should
verify their serialization and integration requirements.

## Development

```sh
uv sync --python 3.13
uv run pytest
uv run bash checks.sh
uv build
```

Formatting and linting target Python 3.13. CI runs checks and tests on Python
3.13, 3.14, and 3.15. The check script applies formatting and automatic lint edits.

Contributions are welcome. Include tests for new behavior and run the checks
before submitting a pull request.

## Maintenance and Support

This library is developed to meet the maintainers' own needs and is shared for
others to use and contribute to. There is no commitment to ongoing maintenance,
support, updates, response times, or accepting contributions. Users are
responsible for evaluating its suitability for their applications. The software
is provided as-is, without warranty, under the MIT license.

## Protobuf Bindings

The wire schema is included in `senml/senml.proto`. Regenerate the implementation
and type stubs with the pinned compiler in the optional `protobuf` dependency
group. The compiler is not required to use or test the library.

Run this command from the repository root so generated message classes use the
importable module name `senml.senml_pb2`:

```sh
uv run --isolated --python 3.14 --group protobuf python -m grpc_tools.protoc \
  -I . --python_out=. --pyi_out=. senml/senml.proto
```

The schema does not track presence for `baseName`, `baseTime`, `baseUnit`, or
`unit`. Explicit empty-string and zero resets for those fields cannot be
preserved during Protobuf round trips. JSON and CBOR retain these explicit
values. Tests for these Protobuf format limitations are marked as strict
expected failures.

## License and Attribution

Distributed under the MIT license. Based on
[KPN's SenML Python library](https://github.com/kpn-iot/senml-python-library).
The upstream license and copyright notices are preserved in `LICENSE` and
the source files.
