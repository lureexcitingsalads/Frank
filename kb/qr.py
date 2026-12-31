"""A small QR code maker, so /phone works without installing anything.

Byte mode, error correction L, versions 1 to 5 (up to 106 bytes: plenty for a pairing link).
These versions hold everything in one block, which keeps this short.
"""

from __future__ import annotations

_DATA = (19, 34, 55, 80, 108)  # data and error-correction bytes, for versions 1 to 5
_ECC = (7, 10, 15, 20, 26)
_MASKS = (lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3,
          lambda r, c: (r // 2 + c // 3) % 2, lambda r, c: r * c % 2 + r * c % 3,
          lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2)


def _mul(a: int, b: int) -> int:
    out = 0
    while b:
        if b & 1:
            out ^= a
        a = a << 1 ^ (0x11D if a & 0x80 else 0)
        b >>= 1
    return out


def _error_correction(data: list[int], n: int) -> list[int]:
    gen, root = [1], 1
    for _ in range(n):
        gen = [a ^ _mul(b, root) for a, b in zip(gen + [0], [0] + gen)]
        root = _mul(root, 2)
    rest = data + [0] * n
    for i in range(len(data)):
        k = rest[i]
        for j, g in enumerate(gen):
            rest[i + j] ^= _mul(g, k)
    return rest[-n:]


def _codewords(raw: bytes, version: int) -> list[int]:
    size = _DATA[version - 1]
    bits = "0100" + f"{len(raw):08b}" + "".join(f"{b:08b}" for b in raw)
    bits += "0" * min(4, size * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(size - len(data))]
    return data + _error_correction(data, _ECC[version - 1])


def _frame(version: int) -> list[list]:
    """Everything but the data: True dark, False light, None still free."""
    n = 17 + 4 * version
    m = [[None] * n for _ in range(n)]
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):  # the three corner squares, with their light edge
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < n and 0 <= left + c < n:
                    m[top + r][left + c] = max(abs(r - 3), abs(c - 3)) in (0, 1, 3)
    if version > 1:
        for r in range(-2, 3):
            for c in range(-2, 3):
                m[n - 7 + r][n - 7 + c] = max(abs(r), abs(c)) != 1
    for i in range(8, n - 8):
        m[6][i] = m[i][6] = i % 2 == 0
    return m


def _format_places(n: int) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    one = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(r, 8) for r in (7, 5, 4, 3, 2, 1, 0)]
    two = [(n - 1 - i, 8) for i in range(7)] + [(8, n - 8 + i) for i in range(8)]
    return list(zip(one, two))


def _penalty(m: list[list[bool]]) -> int:
    n, score = len(m), 0
    for lines in (m, list(zip(*m))):
        for line in lines:
            text = "".join("1" if x else "0" for x in line)
            run = 1
            for a, b in zip(text, text[1:] + "x"):
                if a == b:
                    run += 1
                else:
                    score += run - 2 if run >= 5 else 0
                    run = 1
            for look in ("10111010000", "00001011101"):
                score += 40 * sum(text.startswith(look, i) for i in range(n - 10))
    score += 3 * sum(m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]
                     for r in range(n - 1) for c in range(n - 1))
    dark = sum(map(sum, m)) * 100 / (n * n)
    return score + 10 * int(abs(dark - 50) / 5)


def matrix(text: str) -> list[list[bool]]:
    """The code as rows of True (dark) and False, without a border. Raises ValueError if it's too long."""
    raw = text.encode()
    version = next((v for v in range(1, 6) if len(raw) + 2 <= _DATA[v - 1]), None)
    if version is None:
        raise ValueError("too long for this QR code maker")
    frame = _frame(version)
    n = len(frame)
    places = _format_places(n)
    reserved = {p for pair in places for p in pair} | {(n - 8, 8)}
    free, up = [], True
    for right in range(n - 1, 0, -2):
        right -= right <= 6  # the column of timing dots is skipped
        for r in (range(n - 1, -1, -1) if up else range(n)):
            free += [(r, c) for c in (right, right - 1) if frame[r][c] is None and (r, c) not in reserved]
        up = not up
    bits = "".join(f"{b:08b}" for b in _codewords(raw, version))
    best = None
    for number, mask in enumerate(_MASKS):
        m = [row[:] for row in frame]
        for i, (r, c) in enumerate(free):
            m[r][c] = (i < len(bits) and bits[i] == "1") ^ (mask(r, c) == 0)
        info = rest = (0b01 << 3 | number) << 10
        for shift in range(4, -1, -1):
            if rest >> (shift + 10) & 1:
                rest ^= 0x537 << shift
        info = (info | rest) ^ 0x5412
        for i, pair in enumerate(places):
            for r, c in pair:
                m[r][c] = bool(info >> (14 - i) & 1)
        m[n - 8][8] = True
        score = _penalty(m)
        if best is None or score < best[0]:
            best = (score, m)
    return best[1]
