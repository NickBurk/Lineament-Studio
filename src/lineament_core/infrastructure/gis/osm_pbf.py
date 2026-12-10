"""Admission checks for the bounded local OSM PBF profile before native indexing."""

import zlib

from ..execution import check_cancelled

_MAX_BLOB = 4 * 1024**2
_MAX_EXPANDED = 24 * 1024**2
_MAX_BLOCKS = 1024
_MAX_NODES = 250_000
_MAX_WAYS_RELATIONS = 50_000
_MAX_WAY_REFS = 1024
_MAX_TOTAL_WAY_REFS = 250_000
_MAX_RELATION_MEMBERS = 256
_MAX_TOTAL_RELATION_MEMBERS = 1024


def _varint(data, position):
    value = 0
    for shift in range(0, 70, 7):
        if position == len(data):
            break
        byte = data[position]
        position += 1
        value |= (byte & 127) << shift
        if byte < 128 and value < 2**64:
            return value, position
    raise ValueError("Malformed OpenStreetMap PBF varint")


def _fields(data):
    position = 0
    while position < len(data):
        tag, position = _varint(data, position)
        number, wire = divmod(tag, 8)
        if not number or wire not in (0, 2):
            raise ValueError("Unsupported OpenStreetMap PBF field encoding")
        value, position = _varint(data, position)
        if wire == 2:
            if value > len(data) - position:
                raise ValueError("OpenStreetMap PBF field exceeds its containing block")
            end = position + value
            value = data[position:end]
            position = end
        yield number, value


def _blob(data, remaining):
    fields = {}
    for number, item in _fields(data):
        if number in fields or number not in (1, 2, 3):
            raise ValueError("OpenStreetMap PBF accepts raw or zlib blobs only")
        fields[number] = item
    maximum = min(_MAX_BLOB, remaining)
    if type(raw := fields.get(1)) is memoryview and not fields.keys() - {1, 2}:
        if len(raw) > maximum or fields.get(2, len(raw)) != len(raw):
            raise ValueError("OpenStreetMap PBF exceeds the decoded blob budget")
        return raw
    compressed, declared = fields.get(3), fields.get(2)
    if (
        set(fields) != {2, 3}
        or type(compressed) is not memoryview
        or type(declared) is not int
        or not 0 < declared <= maximum
    ):
        raise ValueError(
            "OpenStreetMap PBF exceeds the decoded blob budget or is malformed"
        )
    try:
        decoder = zlib.decompressobj()
        result = decoder.decompress(compressed, declared + 1)
    except zlib.error as error:
        raise ValueError("Malformed compressed OpenStreetMap PBF blob") from error
    if len(result) != declared or not decoder.eof or decoder.unused_data:
        raise ValueError(
            "OpenStreetMap PBF decoded length differs from its declaration"
        )
    return memoryview(result)


def _packed_count(value, *, member_types=False):
    if type(value) is not memoryview:
        raise ValueError("Malformed OpenStreetMap PBF packed references")
    position = count = 0
    while position < len(value):
        item, position = _varint(value, position)
        if member_types and item not in (0, 1):
            raise ValueError(
                "Nested relations are outside the bounded OpenStreetMap PBF profile"
            )
        count += 1
    return count


def _way_references(entity):
    count = sum(_packed_count(value) for field, value in _fields(entity) if field == 8)
    if count > _MAX_WAY_REFS:
        raise ValueError("OpenStreetMap way exceeds the node reference budget")
    return count


def _relation_members(entity):
    counts = {8: 0, 9: 0, 10: 0}
    for field, value in _fields(entity):
        if field in counts:
            counts[field] += _packed_count(value, member_types=field == 10)
    if len(set(counts.values())) != 1:
        raise ValueError("OpenStreetMap PBF relation member arrays disagree")
    count = counts[9]
    if count > _MAX_RELATION_MEMBERS:
        raise ValueError("OpenStreetMap relation exceeds the member budget")
    return count


def _count_entities(block, counts):
    nodes, ways_relations, way_references, relation_members = counts
    for number, group in _fields(block):
        if number != 2:
            continue
        if type(group) is not memoryview:
            raise ValueError("Malformed OpenStreetMap PBF primitive group")
        for field, entity in _fields(group):
            if type(entity) is not memoryview:
                raise ValueError("Malformed OpenStreetMap PBF entity")
            if field == 1:
                nodes += 1
            elif field == 2:
                counts = {1: 0, 8: 0, 9: 0}
                for key, values in _fields(entity):
                    if key in counts:
                        if type(values) is not memoryview or (
                            values and values[-1] >= 128
                        ):
                            raise ValueError(
                                "Malformed OpenStreetMap PBF dense node arrays"
                            )
                        counts[key] += sum(byte < 128 for byte in values)
                if counts[1] != counts[8] or counts[1] != counts[9]:
                    raise ValueError("OpenStreetMap PBF dense-node arrays disagree")
                nodes += counts[1]
            elif field == 3:
                ways_relations += 1
                way_references += _way_references(entity)
            elif field == 4:
                ways_relations += 1
                relation_members += _relation_members(entity)
            else:
                raise ValueError("Unsupported OpenStreetMap PBF primitive group field")
            if nodes > _MAX_NODES or ways_relations > _MAX_WAYS_RELATIONS:
                raise ValueError(
                    "OpenStreetMap PBF exceeds the native indexing entity budget"
                )
            if (
                way_references > _MAX_TOTAL_WAY_REFS
                or relation_members > _MAX_TOTAL_RELATION_MEMBERS
            ):
                raise ValueError(
                    "OpenStreetMap PBF exceeds the aggregate reference budget"
                )
    return nodes, ways_relations, way_references, relation_members


def validate_osm_pbf(path, cancelled):
    """Check PBF framing, bounded decompression and capped native index entities."""
    expanded = 0
    counts = (0, 0, 0, 0)
    with path.open("rb") as stream:
        for index in range(_MAX_BLOCKS + 1):
            check_cancelled(cancelled)
            prefix = stream.read(4)
            if not prefix and index:
                return
            size = int.from_bytes(prefix, "big")
            if index == _MAX_BLOCKS or len(prefix) != 4 or not 0 < size < 64 * 1024:
                raise ValueError("Invalid OpenStreetMap PBF block header")
            header = stream.read(size)
            if len(header) != size:
                raise ValueError("Truncated OpenStreetMap PBF block header")
            fields = {}
            for number, value in _fields(memoryview(header)):
                if number in fields:
                    raise ValueError("Duplicate OpenStreetMap PBF header field")
                fields[number] = value
            expected = b"OSMData" if index else b"OSMHeader"
            length = fields.get(3)
            if (
                fields.get(1) != expected
                or type(length) is not int
                or not 0 < length <= _MAX_BLOB
            ):
                raise ValueError("Invalid OpenStreetMap PBF block framing")
            encoded = stream.read(length)
            if len(encoded) != length:
                raise ValueError("Truncated OpenStreetMap PBF data blob")
            block = _blob(memoryview(encoded), _MAX_EXPANDED - expanded)
            expanded += len(block)
            if index:
                counts = _count_entities(block, counts)
