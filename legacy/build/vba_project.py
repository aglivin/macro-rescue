"""Compile .bas text files into a source-only vbaProject.bin (MS-OVBA in an MS-CFB container)."""

import struct

CODEPAGE = "cp1252"
FREE, END, FATSECT, NONE = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFF
SECTOR, MINI, CUTOFF = 512, 64, 4096
DOC_CLSID = {"ThisWorkbook": "0{00020819-0000-0000-C000-000000000046}"}
SHEET_CLSID = "0{00020820-0000-0000-C000-000000000046}"
REFERENCES = [
    (
        "VBA",
        r"*\G{000204EF-0000-0000-C000-000000000046}#4.2#9#C:\PROGRA~2\COMMON~1\MICROS~1\VBA\VBA7.1\VBE7.DLL#Visual Basic For Applications",
    ),
    (
        "Excel",
        r"*\G{00020813-0000-0000-C000-000000000046}#1.9#0#C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE#Microsoft Excel 16.0 Object Library",
    ),
    (
        "stdole",
        r"*\G{00020430-0000-0000-C000-000000000046}#2.0#0#C:\Windows\System32\stdole2.tlb#OLE Automation",
    ),
]


def copy_token(chunk, pos):
    bits = max(4, (pos - 1).bit_length())
    max_len = (0xFFFF >> bits) + 3
    best_len, best_off = 0, 0
    for start in range(pos - 1, -1, -1):
        n = 0
        while pos + n < len(chunk) and n < max_len and chunk[start + n] == chunk[pos + n]:
            n += 1
        if n > best_len:
            best_len, best_off = n, pos - start
    if best_len < 3:
        return None
    return best_len, ((best_off - 1) << (16 - bits)) | (best_len - 3)


def compress_chunk(chunk):
    out, pos = bytearray(), 0
    while pos < len(chunk):
        flag, body = 0, bytearray()
        for bit in range(8):
            if pos >= len(chunk):
                break
            token = copy_token(chunk, pos) if pos else None
            if token:
                flag |= 1 << bit
                body += struct.pack("<H", token[1])
                pos += token[0]
            else:
                body.append(chunk[pos])
                pos += 1
        out.append(flag)
        out += body
    if len(out) > 4096:
        return struct.pack("<H", 0x3FFF) + chunk.ljust(4096, b"\0")
    return struct.pack("<H", 0xB000 | (len(out) - 1)) + bytes(out)


def compress(data):
    return b"\x01" + b"".join(compress_chunk(data[i : i + 4096]) for i in range(0, len(data), 4096))


def record(rid, data):
    return struct.pack("<HI", rid, len(data)) + data


def both(rid, uid, text):
    return record(rid, text.encode(CODEPAGE)) + record(uid, text.encode("utf-16-le"))


def dir_stream(modules, project):
    out = record(0x01, struct.pack("<I", 1)) + record(0x02, struct.pack("<I", 0x409))
    out += record(0x14, struct.pack("<I", 0x409)) + record(0x03, struct.pack("<H", 1252))
    out += record(0x04, project.encode(CODEPAGE)) + both(0x05, 0x40, "") + both(0x06, 0x3D, "")
    out += record(0x07, struct.pack("<I", 0)) + record(0x08, struct.pack("<I", 0))
    out += struct.pack("<HIIH", 0x09, 4, 1, 1) + both(0x0C, 0x3C, "")
    for name, libid in REFERENCES:
        raw = libid.encode(CODEPAGE)
        out += both(0x16, 0x3E, name) + record(0x0D, struct.pack("<I", len(raw)) + raw + bytes(6))
    out += record(0x0F, struct.pack("<H", len(modules))) + record(0x13, b"\xff\xff")
    for name, _, is_doc in modules:
        out += both(0x19, 0x47, name) + both(0x1A, 0x32, name) + both(0x1C, 0x48, "")
        out += record(0x31, struct.pack("<I", 0)) + record(0x1E, struct.pack("<I", 0))
        out += record(0x2C, b"\xff\xff") + record(0x22 if is_doc else 0x21, b"") + record(0x2B, b"")
    return out + record(0x10, b"")


def encrypt(data, project_id, seed=0):
    key = sum(project_id.encode(CODEPAGE)) & 0xFF
    out = [seed, seed ^ 2, seed ^ key]
    plain1, enc1, enc2 = key, out[2], out[1]
    ignored = (seed & 6) // 2
    for byte in bytes(ignored) + struct.pack("<I", len(data)) + data:
        enc = byte ^ ((enc2 + plain1) & 0xFF)
        out.append(enc)
        enc2, enc1, plain1 = enc1, enc, byte
    return bytes(out).hex().upper()


def project_stream(modules, project):
    pid = "{00000000-0000-0000-0000-000000000000}"
    lines = [f'ID="{pid}"']
    lines += [f"Document={n}/&H00000000" if doc else f"Module={n}" for n, _, doc in modules]
    lines += [f'Name="{project}"', 'HelpContextID="0"', 'VersionCompatible32="393222000"']
    lines += [
        f'CMG="{encrypt(bytes(4), pid)}"',
        f'DPB="{encrypt(bytes(1), pid)}"',
        f'GC="{encrypt(bytes([255]), pid)}"',
    ]
    lines += [
        "",
        "[Host Extender Info]",
        "&H00000001={3832D640-CF90-11CF-8E43-00A0C911005A};VBE;&H00000000",
        "",
        "[Workspace]",
    ]
    lines += [f"{n}=0, 0, 0, 0, C" for n, _, _ in modules]
    return ("\r\n".join(lines) + "\r\n").encode(CODEPAGE)


def project_wm(modules):
    return (
        b"".join(
            n.encode(CODEPAGE) + b"\0" + n.encode("utf-16-le") + b"\0\0" for n, _, _ in modules
        )
        + b"\0\0"
    )


def doc_source(name):
    base = DOC_CLSID.get(name, SHEET_CLSID)
    flags = [
        ("GlobalNameSpace", False),
        ("Creatable", False),
        ("PredeclaredId", True),
        ("Exposed", True),
        ("TemplateDerived", False),
        ("Customizable", True),
    ]
    head = [f'Attribute VB_Name = "{name}"', f'Attribute VB_Base = "{base}"']
    return "\n".join(head + [f"Attribute VB_{k} = {v}" for k, v in flags]) + "\n"


def tree(ids, names):
    if not ids:
        return NONE, {}
    ids = sorted(ids, key=lambda i: (len(names[i]), names[i].upper()))
    depth_limit = len(ids).bit_length() - 1
    links = {}

    def build(lo, hi, depth):
        if lo >= hi:
            return NONE
        mid = (lo + hi) // 2
        left, right = build(lo, mid, depth + 1), build(mid + 1, hi, depth + 1)
        links[ids[mid]] = (left, right, 0 if depth == depth_limit and depth else 1)
        return ids[mid]

    return build(0, len(ids), 0), links


def chain(fat, count):
    start = len(fat)
    fat += [start + i + 1 for i in range(count - 1)] + [END] if count else []
    return start if count else END


def pad(data, size):
    return data + bytes(-len(data) % size)


def cfb(root_streams, vba_streams):
    entries = [("Root Entry", 5, None), ("VBA", 1, None)]
    entries += [(n, 2, d) for n, d in vba_streams] + [(n, 2, d) for n, d in root_streams]
    names = [e[0] for e in entries]
    vba_ids = list(range(2, 2 + len(vba_streams)))
    root_ids = [1, *range(2 + len(vba_streams), len(entries))]
    vba_child, links = tree(vba_ids, names)
    root_child, root_links = tree(root_ids, names)
    links.update(root_links)

    fat, minifat, sectors, mini, starts = [], [], b"", b"", {}
    for i, (_, kind, data) in enumerate(entries):
        if kind != 2:
            continue
        if len(data) < CUTOFF:
            starts[i] = chain(minifat, -(-len(data) // MINI))
            mini += pad(data, MINI)
        else:
            starts[i] = chain(fat, -(-len(data) // SECTOR))
            sectors += pad(data, SECTOR)
    starts[0] = chain(fat, -(-len(mini) // SECTOR))
    sectors += pad(mini, SECTOR)
    raw = b"".join(struct.pack("<I", x) for x in minifat)
    raw += b"\xff" * (-len(raw) % SECTOR)
    minifat_count = len(raw) // SECTOR
    minifat_start = chain(fat, minifat_count)
    sectors += raw

    directory = b""
    for i, (name, kind, data) in enumerate(entries):
        left, right, color = links.get(i, (NONE, NONE, 1))
        child = {0: root_child, 1: vba_child}.get(i, NONE)
        size = len(mini) if i == 0 else len(data or b"")
        uname = name.encode("utf-16-le") + b"\0\0"
        directory += uname.ljust(64, b"\0") + struct.pack(
            "<HBBIII", len(uname), kind, color, left, right, child
        )
        directory += bytes(36) + struct.pack("<IQ", starts.get(i, 0), size)
    while len(directory) % SECTOR:
        directory += bytes(66) + struct.pack("<BBIII", 0, 0, NONE, NONE, NONE) + bytes(48)
    dir_start = chain(fat, len(directory) // SECTOR)
    sectors += directory

    fat_count = 1
    while fat_count * 128 < len(fat) + fat_count:
        fat_count += 1
    fat_ids = list(range(len(fat), len(fat) + fat_count))
    fat += [FATSECT] * fat_count
    fat += [FREE] * (fat_count * 128 - len(fat))
    sectors += b"".join(struct.pack("<I", x) for x in fat)

    header = (
        bytes.fromhex("D0CF11E0A1B11AE1")
        + bytes(16)
        + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6)
        + bytes(6)
    )
    header += struct.pack(
        "<IIIIIIIII", 0, fat_count, dir_start, 0, CUTOFF, minifat_start, minifat_count, END, 0
    )
    header += b"".join(struct.pack("<I", x) for x in fat_ids + [FREE] * (109 - fat_count))
    return header + sectors


def compile_project(sources, sheet_count, project="VBAProject"):
    docs = ["ThisWorkbook"] + [f"Sheet{i}" for i in range(1, sheet_count + 1)]
    modules = [(n, doc_source(n), True) for n in docs]
    modules += [(name, source, False) for name, source in sources.items()]
    streams = [
        ("_VBA_PROJECT", bytes.fromhex("CC61FFFF000000")),
        ("dir", compress(dir_stream(modules, project))),
    ]
    streams += [
        (n, compress(s.replace("\r\n", "\n").replace("\n", "\r\n").encode(CODEPAGE)))
        for n, s, _ in modules
    ]
    return cfb(
        [("PROJECT", project_stream(modules, project)), ("PROJECTwm", project_wm(modules))], streams
    )
