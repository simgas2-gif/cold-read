"""A small QR code writer: byte mode, version 4, error correction L (up to 78 bytes)."""

SIZE, DATA, ECC = 33, 80, 20


def _ecc(data):
    exp, log, x = [0] * 512, [0] * 256, 1
    for i in range(255):
        exp[i], log[x] = x, i
        x = x << 1 ^ (0x11D if x & 0x80 else 0)
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    gen = [1]
    for i in range(ECC):
        nxt = gen + [0]
        for j, g in enumerate(gen):
            if g:
                nxt[j + 1] ^= exp[log[g] + i]
        gen = nxt
    rem = list(data) + [0] * ECC
    for i in range(len(data)):
        lead = rem[i]
        if lead:
            for j, g in enumerate(gen):
                rem[i + j] ^= exp[log[g] + log[lead]]
    return rem[-ECC:]


def matrix(text):
    raw = text.encode()
    if len(raw) > 78:
        raise ValueError("too long for this QR code")
    bits = "0100" + f"{len(raw):08b}" + "".join(f"{b:08b}" for b in raw)
    bits += "0" * min(4, DATA * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(DATA - len(words))]
    stream = "".join(f"{b:08b}" for b in words + _ecc(words)) + "0" * 7

    grid = [[None] * SIZE for _ in range(SIZE)]

    def put(r, c, v):
        if 0 <= r < SIZE and 0 <= c < SIZE:
            grid[r][c] = v

    for r0, c0 in ((0, 0), (0, SIZE - 7), (SIZE - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                ring = max(abs(r - 3), abs(c - 3))
                put(r0 + r, c0 + c, int(ring in (0, 1, 3)))
    for r in range(-2, 3):
        for c in range(-2, 3):
            put(26 + r, 26 + c, int(max(abs(r), abs(c)) != 1))
    for i in range(8, SIZE - 8):
        grid[6][i] = grid[i][6] = int(i % 2 == 0)
    grid[SIZE - 8][8] = 1
    form = "111011111000100"  # level L, mask 0
    for i, v in enumerate(map(int, form)):
        a = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)][i]
        b = (SIZE - 1 - i, 8) if i < 7 else (8, SIZE - 15 + i)
        grid[a[0]][a[1]] = grid[b[0]][b[1]] = v

    pos, up, col = 0, True, SIZE - 1
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(SIZE - 1, -1, -1) if up else range(SIZE)):
            for c in (col, col - 1):
                if grid[r][c] is None:
                    grid[r][c] = int(stream[pos]) ^ int((r + c) % 2 == 0)
                    pos += 1
        up, col = not up, col - 2
    return grid


def svg(text):
    path = "".join(f"M{c + 4} {r + 4}h1v1h-1z" for r, row in enumerate(matrix(text)) for c, v in enumerate(row) if v)
    n = SIZE + 8
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<path fill="#fff" d="M0 0h{n}v{n}H0z"/><path d="{path}"/></svg>')
