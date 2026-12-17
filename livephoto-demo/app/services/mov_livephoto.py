"""Pure-Python QuickTime `mebx` timed metadata track injector for Apple Live Photos.

iOS Photos requires TWO metadata linkages to pair a .jpg + .mov into a Live Photo:
1. Matching ContentIdentifier UUID in JPG (MakerApple 0x0011) and MOV (Keys:ContentIdentifier)
2. A QuickTime timed metadata track (`mebx`) carrying `com.apple.quicktime.still-image-time`

FFmpeg and ExifTool cannot author the `mebx` timed metadata track on Linux.
This module surgically appends a minimal spec-compliant `mebx` `trak` to `moov`
and writes its tiny sample in a new `mdat` box right before `moov` (keeping all
existing video track `stco`/`co64` chunk offsets untouched).
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import List, Tuple


def _box(box_type: bytes, payload: bytes) -> bytes:
    assert len(box_type) == 4
    return struct.pack(">I", 8 + len(payload)) + box_type + payload


def _full_box(box_type: bytes, version: int, flags: int, payload: bytes) -> bytes:
    vf = (version << 24) | (flags & 0xFFFFFF)
    return _box(box_type, struct.pack(">I", vf) + payload)


def _iter_boxes(data: bytes, start: int = 0, end: int | None = None) -> List[Tuple[bytes, int, int, int]]:
    """Return list of (box_type, box_start, header_size, box_end)."""
    if end is None:
        end = len(data)
    pos = start
    boxes: List[Tuple[bytes, int, int, int]] = []
    while pos + 8 <= end:
        size, btype = struct.unpack_from(">I4s", data, pos)
        hdr = 8
        if size == 1:
            if pos + 16 > end:
                break
            size = struct.unpack_from(">Q", data, pos + 8)[0]
            hdr = 16
        elif size == 0:
            size = end - pos
        if size < hdr or pos + size > end:
            break
        boxes.append((btype, pos, hdr, pos + size))
        pos += size
    return boxes


def _parse_mvhd(mvhd_payload: bytes) -> Tuple[int, int, int, int]:
    """Return (version, timescale, duration, next_track_id) from mvhd payload."""
    version = mvhd_payload[0]
    if version == 0:
        timescale, duration = struct.unpack_from(">II", mvhd_payload, 12)
        next_track_id = struct.unpack_from(">I", mvhd_payload, 96)[0]
    else:
        timescale, duration = struct.unpack_from(">IQ", mvhd_payload, 20)
        next_track_id = struct.unpack_from(">I", mvhd_payload, 108)[0]
    return version, timescale, duration, next_track_id


def _bump_mvhd_next_track_id(mvhd_payload: bytes, new_next_track_id: int) -> bytes:
    buf = bytearray(mvhd_payload)
    version = buf[0]
    offset = 96 if version == 0 else 108
    struct.pack_into(">I", buf, offset, new_next_track_id)
    return bytes(buf)


def _build_still_image_time_trak(
    track_id: int,
    movie_timescale: int,
    movie_duration: int,
    sample_offset: int,
    sample_size: int,
    still_time_sec: float,
) -> bytes:
    """Build a QuickTime `trak` atom containing the `mebx` `still-image-time` stream."""
    md_timescale = 600
    total_sec = movie_duration / max(1, movie_timescale)
    md_duration = max(1, int(round(total_sec * md_timescale)))

    # Place the still-image-time sample at the target timestamp (clamped inside duration)
    still_start = max(0, min(md_duration - 20, int(round(still_time_sec * md_timescale))))
    still_dur = max(1, min(20, md_duration - still_start))
    rem_dur = max(0, md_duration - still_start - still_dur)

    # 1. tkhd (version=0, flags=0x00000F -> enabled, in movie, in preview, in poster)
    identity_matrix = struct.pack(
        ">9I",
        0x00010000, 0, 0,
        0, 0x00010000, 0,
        0, 0, 0x40000000,
    )
    tkhd_body = (
        struct.pack(">IIIIII", 0, 0, track_id, 0, movie_duration, 0)
        + struct.pack(">IHHHH", 0, 0, 0, 0, 0)
        + identity_matrix
        + struct.pack(">II", 0, 0)
    )
    tkhd = _full_box(b"tkhd", 0, 0x00000F, tkhd_body)

    # 2. edts -> elst
    elst = _full_box(
        b"elst",
        0,
        0,
        struct.pack(">IIiI", 1, movie_duration, 0, 0x00010000),
    )
    edts = _box(b"edts", elst)

    # 3. mdia -> mdhd
    mdhd = _full_box(
        b"mdhd",
        0,
        0,
        struct.pack(">IIIIHH", 0, 0, md_timescale, md_duration, 0x55C4, 0),
    )

    # 4. mdia -> hdlr (QuickTime metadata media handler)
    hdlr_body = (
        b"mhlr"
        + b"meta"
        + b"\x00\x00\x00\x00"
        + struct.pack(">II", 0, 0)
        + b"\x13Core Media Metadata"
    )
    hdlr = _full_box(b"hdlr", 0, 0, hdlr_body)

    # 5. minf -> nmhd + dinf(dref) + stbl
    nmhd = _full_box(b"nmhd", 0, 0, b"")
    dref_entry = _full_box(b"alis", 0, 1, b"")
    dref = _full_box(b"dref", 0, 0, struct.pack(">I", 1) + dref_entry)
    dinf = _box(b"dinf", dref)

    # 6. stsd -> mebx -> keys -> [local_key_id=1] -> (keyd + dtyp)
    keyd = _box(b"keyd", b"mdta" + b"com.apple.quicktime.still-image-time")
    # QuickTime well-known namespace (0), data type 65 (0x41 = 8-bit signed integer SInt8)
    dtyp = _box(b"dtyp", struct.pack(">II", 0, 65))
    key_entry = _box(struct.pack(">I", 1), keyd + dtyp)
    keys_box = _box(b"keys", key_entry)
    mebx = _box(b"mebx", b"\x00" * 6 + struct.pack(">H", 1) + keys_box)
    stsd = _full_box(b"stsd", 0, 0, struct.pack(">I", 1) + mebx)

    # 7. stts (time-to-sample)
    # Use a single metadata sample covering still_dur at still_start via elst or simple 1-sample timeline:
    # Actually: 1 sample with empty gap before/after uses 3 samples OR 1 sample with elst offset.
    # Simplest & cleanest Apple-native layout: 1 sample covering the still frame duration with edts offset,
    # OR 1 sample covering the full track duration (value = 0). Let's use 1 sample covering still_dur
    # starting at still_start via elst (empty edit + media edit), which Apple AVAssetWriter emits!
    if still_start > 0:
        # 2-entry elst: empty segment of still_start (in movie_timescale) + still sample
        empty_movie_dur = int(round((still_start / md_timescale) * movie_timescale))
        still_movie_dur = max(1, movie_duration - empty_movie_dur)
        elst = _full_box(
            b"elst",
            0,
            0,
            struct.pack(">I", 2)
            + struct.pack(">IiI", empty_movie_dur, -1, 0x00010000)
            + struct.pack(">IiI", still_movie_dur, 0, 0x00010000),
        )
        edts = _box(b"edts", elst)
        sample_delta = max(1, md_duration - still_start)
    else:
        sample_delta = md_duration

    stts = _full_box(b"stts", 0, 0, struct.pack(">III", 1, 1, sample_delta))
    stsc = _full_box(b"stsc", 0, 0, struct.pack(">IIII", 1, 1, 1, 1))
    # stsz with sample_size=0: sample_size(4)=0, sample_count(4)=1, entry[0](4)=sample_size
    stsz = _full_box(b"stsz", 0, 0, struct.pack(">III", 0, 1, sample_size))
    stco = _full_box(b"stco", 0, 0, struct.pack(">II", 1, sample_offset))

    stbl = _box(b"stbl", stsd + stts + stsc + stsz + stco)
    minf = _box(b"minf", nmhd + dinf + stbl)
    mdia = _box(b"mdia", mdhd + hdlr + minf)

    return _box(b"trak", tkhd + edts + mdia)


def inject_still_image_time_track(mov_path: Path, still_time_sec: float = 0.0) -> None:
    """Append an Apple `mebx` `com.apple.quicktime.still-image-time` track to a MOV file.

    Requires `moov` to be located after `mdat` (standard FFmpeg output without +faststart)
    so existing video track chunk offsets remain 100% valid.
    """
    data = mov_path.read_bytes()
    top_boxes = _iter_boxes(data)

    moov_info = next((b for b in top_boxes if b[0] == b"moov"), None)
    if moov_info is None:
        raise RuntimeError("Invalid MOV file: missing moov box")

    _, moov_start, moov_hdr, moov_end = moov_info
    if moov_end != len(data):
        # Ensure moov is the final box so inserting a new mdat right before moov doesn't shift anything before moov
        trailing = [b for b in top_boxes if b[1] >= moov_end and b[0] == b"mdat"]
        if trailing:
            raise RuntimeError("MOV has mdat after moov; disable +faststart before injecting still-image-time track")

    moov_children = _iter_boxes(data, moov_start + moov_hdr, moov_end)
    mvhd_info = next((b for b in moov_children if b[0] == b"mvhd"), None)
    if mvhd_info is None:
        raise RuntimeError("Invalid MOV file: missing mvhd box")

    _, mvhd_start, mvhd_hdr, mvhd_end = mvhd_info
    mvhd_payload = data[mvhd_start + mvhd_hdr : mvhd_end]
    _, movie_timescale, movie_duration, next_track_id = _parse_mvhd(mvhd_payload)

    # Timed metadata sample payload for local key ID 1, SInt8 value = 0 (still image marker)
    # In mebx, each sample contains one or more [size(4)][local_key_id(4)][payload] boxes
    sample_payload = struct.pack(">IIb", 9, 1, 0)
    meta_mdat = _box(b"mdat", sample_payload)

    # We place `meta_mdat` right at `moov_start`, so the sample starts at `moov_start + 8`
    sample_file_offset = moov_start + 8

    new_mvhd = _box(b"mvhd", _bump_mvhd_next_track_id(mvhd_payload, next_track_id + 1))
    new_trak = _build_still_image_time_trak(
        track_id=next_track_id,
        movie_timescale=movie_timescale,
        movie_duration=movie_duration,
        sample_offset=sample_file_offset,
        sample_size=len(sample_payload),
        still_time_sec=still_time_sec,
    )

    # Rebuild moov children with updated mvhd + appended metadata trak
    rebuilt_moov_body = bytearray()
    for btype, bstart, bhdr, bend in moov_children:
        if btype == b"mvhd":
            rebuilt_moov_body.extend(new_mvhd)
        else:
            rebuilt_moov_body.extend(data[bstart:bend])
    rebuilt_moov_body.extend(new_trak)
    new_moov = _box(b"moov", bytes(rebuilt_moov_body))

    # Write updated file: [everything before moov] + [meta_mdat] + [new_moov] + [any non-mdat trailing]
    out_bytes = data[:moov_start] + meta_mdat + new_moov + data[moov_end:]
    mov_path.write_bytes(out_bytes)
