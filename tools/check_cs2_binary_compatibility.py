#!/usr/bin/env python3
"""Verify SelfieStick signatures against installed CS2 PE images."""

from __future__ import annotations

import argparse
import hashlib
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Section:
    name: str
    virtual_address: int
    virtual_size: int
    raw_offset: int
    raw_size: int
    characteristics: int

    def contains_rva(self, rva: int) -> bool:
        return self.virtual_address <= rva < self.virtual_address + max(self.virtual_size, self.raw_size)


@dataclass(frozen=True)
class PeImage:
    data: bytes
    timestamp: int
    size_of_image: int
    checksum: int
    sections: tuple[Section, ...]

    @classmethod
    def read(cls, path: Path) -> "PeImage":
        data = path.read_bytes()
        if len(data) < 0x100 or data[:2] != b"MZ":
            raise ValueError(f"{path} is not a valid PE image")
        pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe_offset : pe_offset + 4] != b"PE\0\0":
            raise ValueError(f"{path} has no PE signature")
        section_count = struct.unpack_from("<H", data, pe_offset + 6)[0]
        timestamp = struct.unpack_from("<I", data, pe_offset + 8)[0]
        optional_size = struct.unpack_from("<H", data, pe_offset + 20)[0]
        optional_offset = pe_offset + 24
        size_of_image = struct.unpack_from("<I", data, optional_offset + 56)[0]
        checksum = struct.unpack_from("<I", data, optional_offset + 64)[0]
        section_offset = optional_offset + optional_size
        sections: list[Section] = []
        for index in range(section_count):
            offset = section_offset + index * 40
            raw_name = data[offset : offset + 8].split(b"\0", 1)[0]
            virtual_size, virtual_address, raw_size, raw_offset = struct.unpack_from("<IIII", data, offset + 8)
            characteristics = struct.unpack_from("<I", data, offset + 36)[0]
            sections.append(
                Section(
                    raw_name.decode("ascii", errors="replace"),
                    virtual_address,
                    virtual_size,
                    raw_offset,
                    raw_size,
                    characteristics,
                )
            )
        return cls(data, timestamp, size_of_image, checksum, tuple(sections))

    def raw_to_rva(self, raw_offset: int) -> int:
        for section in self.sections:
            if section.raw_offset <= raw_offset < section.raw_offset + section.raw_size:
                return section.virtual_address + raw_offset - section.raw_offset
        raise ValueError(f"raw offset 0x{raw_offset:X} is outside PE sections")

    def is_executable_rva(self, rva: int) -> bool:
        return any(section.contains_rva(rva) and section.characteristics & 0x20000000 for section in self.sections)

    def contains_rva(self, rva: int) -> bool:
        return any(section.contains_rva(rva) for section in self.sections)


def parse_patterns(source: str) -> dict[str, tuple[int | None, ...]]:
    expressions = re.findall(r'constexpr char (kPattern\w+)\[\] = "([^"]+)";', source)
    return {
        name: tuple(None if token in {"?", "??"} else int(token, 16) for token in expression.split())
        for name, expression in expressions
    }


def parse_hex_constant(source: str, name: str) -> int:
    match = re.search(rf"constexpr std::uint32_t {re.escape(name)} = 0x([0-9A-Fa-f]+)u;", source)
    if match is None:
        raise ValueError(f"missing source constant {name}")
    return int(match.group(1), 16)


def check_static_schema(image: PeImage, source_path: Path, failures: list[str]) -> None:
    """Read PE-resident class/field tables without loading the DLL or invoking schema APIs."""
    data = image.data
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    image_base = struct.unpack_from("<Q", data, pe + 24 + 24)[0]

    def raw_pointer(pointer: int) -> int:
        rva = pointer - image_base
        for section in image.sections:
            if section.virtual_address <= rva < section.virtual_address + section.raw_size:
                return section.raw_offset + rva - section.virtual_address
        raise ValueError("pointer outside file-backed sections")

    def string_pointer(pointer: int) -> str:
        offset = raw_pointer(pointer)
        end = data.find(b"\0", offset, offset + 512)
        if end < 0:
            raise ValueError("unterminated schema name")
        return data[offset:end].decode("ascii")

    source = source_path.read_text(encoding="utf-8")
    expected_fields = re.findall(
        r'matches\("([^"]+)", "([^"]+)"\)\)\s*\{\s*target = (0x[0-9A-Fa-f]+);', source
    )
    if not expected_fields:
        failures.append("no build-gated schema fields found in source")
        return
    for class_name, field_name, expected in expected_fields:
        candidates: set[int] = set()
        cursor = 0
        name = class_name.encode("ascii") + b"\0"
        while (name_offset := data.find(name, cursor)) >= 0:
            cursor = name_offset + len(name)
            try:
                pointer = struct.pack("<Q", image_base + image.raw_to_rva(name_offset))
            except ValueError:
                continue
            reference_cursor = 0
            while (reference := data.find(pointer, reference_cursor)) >= 0:
                reference_cursor = reference + 8
                class_start = reference - 8
                try:
                    count = struct.unpack_from("<H", data, class_start + 0x24)[0]
                    if not 0 < count < 4096:
                        continue
                    fields = raw_pointer(struct.unpack_from("<Q", data, class_start + 0x30)[0])
                    entries = []
                    for index in range(count):
                        entry = fields + index * 0x20
                        entry_name = string_pointer(struct.unpack_from("<Q", data, entry)[0])
                        if not entry_name or not all(32 <= ord(char) < 127 for char in entry_name):
                            raise ValueError("invalid field name")
                        entries.append((entry_name, struct.unpack_from("<I", data, entry + 0x10)[0]))
                    candidates.update(offset for name, offset in entries if name == field_name)
                except (ValueError, struct.error, UnicodeDecodeError):
                    continue
        wanted = int(expected, 16)
        found = ",".join(f"0x{value:X}" for value in sorted(candidates)) or "none"
        print(f"schema {class_name}::{field_name}: expected={expected} file={found}")
        if candidates != {wanted}:
            failures.append(f"static schema mismatch or ambiguity: {class_name}::{field_name}")


def check_player_eye_virtual(image: PeImage, source: str, failures: list[str]) -> None:
    """Validate the primary pawn RTTI/vtable and the eye-output call site offline."""
    slot_match = re.search(r"kRenderEyeOriginVtableIndex\s*=\s*(\d+)u", source)
    if slot_match is None:
        failures.append("missing explicit render-eye vtable index")
        return
    slot = int(slot_match.group(1))
    if not 0 <= slot < 512:
        failures.append("invalid render-eye vtable index")
        return
    data = image.data
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    base = struct.unpack_from("<Q", data, pe + 48)[0]

    def raw(rva: int) -> int:
        for section in image.sections:
            if section.virtual_address <= rva < section.virtual_address + section.raw_size:
                return section.raw_offset + rva - section.virtual_address
        raise ValueError("RVA outside file-backed sections")

    descriptor = data.find(b".?AVC_CSPlayerPawn@@\0")
    if descriptor < 16:
        failures.append("pawn RTTI type descriptor missing")
        return
    type_rva = image.raw_to_rva(descriptor - 16)
    candidates: set[int] = set()
    cursor = 0
    while (reference := data.find(struct.pack("<I", type_rva), cursor)) >= 0:
        cursor = reference + 1
        col = reference - 12
        if col < 0:
            continue
        try:
            values = struct.unpack_from("<6I", data, col)
            if values[:3] != (1, 0, 0) or values[5] != image.raw_to_rva(col):
                continue
            vcursor = 0
            while (vref := data.find(struct.pack("<Q", base + values[5]), vcursor)) >= 0:
                vcursor = vref + 8
                target = struct.unpack_from("<Q", data, vref + 8 + slot * 8)[0] - base
                if image.is_executable_rva(target):
                    candidates.add(target)
        except (ValueError, struct.error):
            continue
    if len(candidates) != 1:
        failures.append(f"pawn eye slot {slot}: missing/ambiguous primary vtable target {candidates}")
        return
    target = next(iter(candidates))
    offset = raw(target)
    prologue = data[offset:offset + 96]
    # Current fingerprint-gated implementation saves the output in RSI, reads
    # pawn camera services at 0x1328 and returns the output pointer. The old slot
    # 166 only forwards to a zero-return stub and cannot pass these checks.
    if not all(pattern in prologue for pattern in (
        b"\x48\x8B\xF2", b"\x48\x8B\x89\x28\x13\x00\x00", b"\x48\x8B\xC6"
    )):
        failures.append(f"pawn eye slot {slot} no longer proves the expected output/camera-service path")
        return
    print(f"pawn RenderEyeOrigin: slot={slot} RVA=0x{target:X}, output/camera-service path verified")


def check_prop_lifecycle_virtuals(image: PeImage, source: str, failures: list[str]) -> None:
    """Read primary CGameEntitySystem RTTI/vtable and prove the count accessor."""
    data = image.data
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    base = struct.unpack_from("<Q", data, pe + 48)[0]
    descriptor = data.find(b".?AVCGameEntitySystem@@\0")
    if descriptor < 16:
        failures.append("CGameEntitySystem RTTI missing")
        return
    type_rva = image.raw_to_rva(descriptor - 16)
    wanted = tuple(parse_hex_constant(source, name) for name in (
        "kPropLifecycleVtableRva", "kPropLifecycleAddRva", "kPropLifecycleRemoveRva"))
    candidates: set[tuple[int, int, int]] = set()
    cursor = 0
    while (reference := data.find(struct.pack("<I", type_rva), cursor)) >= 0:
        cursor = reference + 1
        col = reference - 12
        if col < 0:
            continue
        try:
            values = struct.unpack_from("<6I", data, col)
            if values[:3] != (1, 0, 0) or values[5] != image.raw_to_rva(col):
                continue
            vcursor = 0
            while (vref := data.find(struct.pack("<Q", base + values[5]), vcursor)) >= 0:
                vcursor = vref + 8
                add, remove = struct.unpack_from("<QQ", data, vref + 8 + 15 * 8)
                if image.is_executable_rva(add - base) and image.is_executable_rva(remove - base):
                    candidates.add((image.raw_to_rva(vref + 8), add - base, remove - base))
        except (ValueError, struct.error):
            continue
    if candidates != {wanted}:
        failures.append(f"entity lifecycle primary vtable mismatch: {candidates}, expected {wanted}")
        return
    matches = find_pattern(data, parse_patterns(source)["kPatternEntityList"])
    if len(matches) != 1:
        failures.append("entity-count accessor cannot be verified")
        return
    count_rva = relative_call_target_rva(image, matches[0], 27)
    for section in image.sections:
        if section.virtual_address <= count_rva < section.virtual_address + section.raw_size:
            raw = section.raw_offset + count_rva - section.virtual_address
            # mov eax,[rcx+2124]; add eax,[rcx+2120]; ret. It returns a
            # population count, not the last occupied slot in a sparse list.
            if data[raw:raw + 18] != bytes.fromhex("80 fa 01 75 0d 8b 81 24 21 00 00 03 81 20 21 00 00 c3"):
                failures.append("entity-count accessor semantics changed")
                return
            print(f"entity lifecycle: vtable=0x{wanted[0]:X} add[15]=0x{wanted[1]:X} remove[16]=0x{wanted[2]:X}; count accessor 0x{count_rva:X} is not an index bound")
            return
    failures.append("entity-count accessor is outside file-backed code")


def check_resolved_origin_accessor(image: PeImage, source: str, failures: list[str]) -> None:
    """Prove the resolver checks dirty transforms before returning the cached vector."""
    getter = parse_hex_constant(source, "kEntityAbsOriginRva")
    resolver = parse_hex_constant(source, "kSceneTransformResolveRva")
    for section in image.sections:
        if section.virtual_address <= getter < section.virtual_address + section.raw_size:
            raw = section.raw_offset + getter - section.virtual_address
            code = image.data[raw:raw + 48]
            checks = (
                bytes.fromhex("48 8b 99 30 03 00 00"),  # entity -> scene node
                bytes.fromhex("80 bb 10 01 00 00 00 74 08 48 8b cb e8"),  # dirty branch -> recalculate
                bytes.fromhex("48 8d 83 c8 00 00 00"),  # return scene absolute origin
            )
            if not all(pattern in code for pattern in checks):
                failures.append("resolved absolute-origin accessor no longer proves dirty-transform handling")
                return
            call = code.index(checks[1]) + len(checks[1]) - 1
            target = relative_call_target_rva(image, raw, call)
            if target != resolver or not image.is_executable_rva(target):
                failures.append("absolute-origin dirty-transform resolver target changed")
                return
            print(f"resolved prop origin: getter=0x{getter:X}, dirty scene+0x110 -> resolver=0x{resolver:X}, then scene+0xC8")
            return
    failures.append("absolute-origin accessor outside file-backed sections")


def find_pattern(data: bytes, pattern: tuple[int | None, ...], limit: int = 3) -> list[int]:
    matches: list[int] = []
    concrete = next((index for index, value in enumerate(pattern) if value is not None), None)
    if concrete is None:
        return matches
    needle = bytes((pattern[concrete],))
    cursor = 0
    while len(matches) < limit:
        hit = data.find(needle, cursor)
        if hit < 0:
            break
        start = hit - concrete
        if start >= 0 and start + len(pattern) <= len(data):
            if all(expected is None or data[start + index] == expected for index, expected in enumerate(pattern)):
                matches.append(start)
        cursor = hit + 1
    return matches


def relative_call_target_rva(image: PeImage, match_offset: int, call_offset: int) -> int:
    instruction_offset = match_offset + call_offset
    if image.data[instruction_offset] != 0xE8:
        raise ValueError(f"expected CALL at pattern +0x{call_offset:X}")
    displacement = struct.unpack_from("<i", image.data, instruction_offset + 1)[0]
    return image.raw_to_rva(instruction_offset) + 5 + displacement


def check_call(image: PeImage, match_offset: int, call_offset: int, label: str, failures: list[str]) -> None:
    try:
        target_rva = relative_call_target_rva(image, match_offset, call_offset)
        if not image.is_executable_rva(target_rva):
            failures.append(f"{label} target RVA 0x{target_rva:X} is not executable")
    except ValueError as error:
        failures.append(f"{label}: {error}")


def check_hlae_markers(path: Path, patterns: dict[str, tuple[int | None, ...]], failures: list[str]) -> None:
    """Check the shared HLAE 2.193.2 markers on disk. No game or hook code is executed."""
    try:
        data = PeImage.read(path).data
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if struct.unpack_from("<H", data, pe + 4)[0] != 0x8664:
            raise ValueError("expected the x64 build of AfxHookSource2.dll")
    except (OSError, ValueError, struct.error) as error:
        failures.append(f"HLAE {path}: {error}")
        return

    print(f"HLAE {path.name} SHA256={hashlib.sha256(data).hexdigest()}")
    for marker in (b"mirv_loadlibrary", b"Source2Client002", b"Source2EngineToClient001"):
        if marker + b"\0" not in data:
            failures.append(f"HLAE {path.name}: missing {marker.decode('ascii')}")

    # These six patterns are present as text in AfxHookSource2. The qualified
    # schema lookup is specific to Selfiestick and is checked against CS2 only.
    lower = data.lower()
    for name in ("kPatternEntityList", "kPatternGetEntityFromIndex", "kPatternGetSplitScreenPlayer",
                 "kPatternAttachmentAccess", "kPatternSetupViewPatch", "kPatternSchemaSystem"):
        expected = " ".join("??" if b is None else f"{b:02x}" for b in patterns[name])
        if expected.encode("ascii") + b"\0" not in lower:
            failures.append(f"HLAE {path.name}: shared signature differs for {name}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--client", required=True, type=Path, help="Path to game/csgo/bin/win64/client.dll")
    parser.add_argument("--schema", required=True, type=Path, help="Path to game/bin/win64/schemasystem.dll")
    parser.add_argument("--hlae", action="append", type=Path, default=[],
                        help="Optional x64/AfxHookSource2.dll to cross-check against HLAE 2.193.2 markers. Repeatable.")
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "native_dll" / "selfiestick_hlae" / "selfiestick_hlae.cpp",
    )
    args = parser.parse_args()

    source = args.source.read_text(encoding="utf-8")
    patterns = parse_patterns(source)
    client = PeImage.read(args.client)
    schema = PeImage.read(args.schema)
    failures: list[str] = []

    expected_fingerprint = (
        parse_hex_constant(source, "kSupportedClientTimeDateStamp"),
        parse_hex_constant(source, "kSupportedClientSizeOfImage"),
        parse_hex_constant(source, "kSupportedClientChecksum"),
    )
    actual_fingerprint = (client.timestamp, client.size_of_image, client.checksum)
    print(
        "client fingerprint "
        f"timestamp=0x{client.timestamp:08X} image=0x{client.size_of_image:08X} checksum=0x{client.checksum:08X}"
    )
    if actual_fingerprint != expected_fingerprint:
        failures.append(
            "client fingerprint differs from the build-gated schema fallback: "
            f"expected {expected_fingerprint!r}, got {actual_fingerprint!r}"
        )

    requirements = (
        (client, "kPatternEntityList", 1, 1),
        (client, "kPatternGetEntityFromIndex", 1, 1),
        (client, "kPatternGetSplitScreenPlayer", 1, 8),
        (client, "kPatternAttachmentAccess", 1, 1),
        (client, "kPatternSetupViewPatch", 1, 1),
        (schema, "kPatternSchemaSystem", 1, 1),
        (schema, "kPatternSchemaQualifiedClassLookup", 1, 1),
    )
    resolved: dict[str, list[int]] = {}
    for image, name, minimum, maximum in requirements:
        matches = find_pattern(image.data, patterns[name], limit=maximum + 1)
        resolved[name] = matches
        offsets = ",".join(f"0x{offset:X}" for offset in matches) or "none"
        print(f"{name}: matches={len(matches)} raw={offsets}")
        if not minimum <= len(matches) <= maximum:
            failures.append(f"{name} expected {minimum}..{maximum} matches, found {len(matches)}")

    attachment = resolved.get("kPatternAttachmentAccess", [])
    if len(attachment) == 1:
        check_call(client, attachment[0], 0, "LookupAttachment", failures)
        check_call(client, attachment[0], 27, "GetAttachment", failures)

    setup_view = resolved.get("kPatternSetupViewPatch", [])
    if len(setup_view) == 1:
        setup_offset = setup_view[0]
        setup_rva = client.raw_to_rva(setup_offset)
        engine_client_displacement = struct.unpack_from("<i", client.data, setup_offset + 3)[0]
        engine_client_storage_rva = setup_rva + 7 + engine_client_displacement
        if not client.contains_rva(engine_client_storage_rva):
            failures.append(
                f"SetUpView engine client storage RVA 0x{engine_client_storage_rva:X} is outside client.dll"
            )

        if client.data[setup_offset + 16 : setup_offset + 21] != b"\x0F\x57\xFF\x84\xC0":
            failures.append("SetUpView 16-byte patch boundary no longer ends before xorps/test")

        if args.hlae and patterns["kPatternSetupViewHlaePatch"][16:] != patterns["kPatternSetupViewPatch"][16:]:
            failures.append("HLAE and native SetUpView patterns disagree after the 16-byte boundary")

        context_start = max(0, setup_view[0] - 0x100)
        setup_context = client.data[context_start : setup_view[0]]
        rbx_origin_access = b"\x48\x8D\x93\xA0\x04\x00\x00"
        rbx_angles_access = b"\x4C\x8D\x83\xB8\x04\x00\x00"
        if rbx_origin_access not in setup_context or rbx_angles_access not in setup_context:
            failures.append("SetUpView context no longer proves CViewSetup origin/angles at [RBX+0x4A0/0x4B8]")

    for hook in args.hlae:
        check_hlae_markers(hook, patterns, failures)
    check_static_schema(client, args.source.with_name("schema_probe.cpp"), failures)
    check_player_eye_virtual(client, source, failures)
    check_prop_lifecycle_virtuals(client, source, failures)
    check_resolved_origin_accessor(client, source, failures)

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    print("CS2 binary compatibility check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
