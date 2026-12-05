#!/usr/bin/env python3
"""perm_proto.py —— 贡献3「许可证」消息编解码

控制面（交换机）→ 服务器：EtherType 0x7777 的 UDP 载荷，24 字节。

字段布局（大端）：
    0      version(4) | msg(4)
    1      flags(8)
    2..7   subject_mac(48)   被授权的服务器网卡 MAC
    8..11  func_mask(32)     bit i = 1 表示允许 function_id = i
    12..13 quota(16)         允许的标签条数，0 = 不限
    14..15 expiry(16)        有效期（tick，1 tick = 65.536 us）
    16..19 sequence(32)      防重放
    20..21 rsv(16) = 0
    22..23 crc16(16)         覆盖 0..21
"""
import struct

TYPE_PERMIT = 0x7777
PROTO_VERSION = 1
MSG_GRANT = 1
MSG_REVOKE = 2
PERMIT_LEN = 24

TICKS_PER_MS = 1000000 / 65536.0
TICKS_PER_S = TICKS_PER_MS * 1000


def crc16_ccitt(data: bytes, poly: int = 0x1021, init: int = 0xFFFF) -> int:
    crc = init
    for b in data:
        crc ^= (b << 8)
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc


def mac_to_bytes(mac: str) -> bytes:
    parts = mac.replace("-", ":").split(":")
    if len(parts) != 6:
        raise ValueError(f"bad mac: {mac}")
    return bytes(int(p, 16) for p in parts)


def bytes_to_mac(b: bytes) -> str:
    return ":".join(f"{x:02x}" for x in b)


def mac_to_int(mac: str) -> int:
    return int.from_bytes(mac_to_bytes(mac), "big")


def mask_from_functions(funcs) -> int:
    m = 0
    for f in funcs:
        m |= (1 << int(f))
    return m


def funcs_from_mask(mask: int):
    return [i for i in range(32) if (mask >> i) & 1]


def pack_permit(subject_mac: str, func_mask: int, quota: int = 0,
                expiry_ticks: int = 0xFFFF, sequence: int = 0,
                msg_type: int = MSG_GRANT) -> bytes:
    out = bytearray(PERMIT_LEN)
    out[0] = (PROTO_VERSION << 4) | (msg_type & 0xF)
    out[1] = 0
    out[2:8] = mac_to_bytes(subject_mac)
    struct.pack_into("!I", out, 8, func_mask & 0xFFFFFFFF)
    struct.pack_into("!H", out, 12, quota & 0xFFFF)
    struct.pack_into("!H", out, 14, expiry_ticks & 0xFFFF)
    struct.pack_into("!I", out, 16, sequence & 0xFFFFFFFF)
    # 20..21 rsv = 0
    struct.pack_into("!H", out, 22, crc16_ccitt(bytes(out[0:22])))
    return bytes(out)


def unpack_permit(b: bytes) -> dict:
    if len(b) < PERMIT_LEN:
        raise ValueError(f"permit too short: {len(b)}")
    b = b[:PERMIT_LEN]
    ver_msg, flags = b[0], b[1]
    subject_mac = bytes_to_mac(b[2:8])
    func_mask, quota, expiry, seq, rsv, crc = struct.unpack("!IHHIHH", b[8:24])
    calc = crc16_ccitt(b[0:22])
    return {
        "version": ver_msg >> 4,
        "msg_type": ver_msg & 0xF,
        "flags": flags,
        "subject_mac": subject_mac,
        "func_mask": func_mask,
        "functions": funcs_from_mask(func_mask),
        "quota": quota,
        "expiry_ticks": expiry,
        "sequence": seq,
        "crc_ok": (crc == calc),
    }


if __name__ == "__main__":
    pkt = pack_permit("0c:42:a1:7a:c6:09", mask_from_functions([6]), quota=0,
                      expiry_ticks=3000, sequence=1)
    print("len", len(pkt), pkt.hex())
    print(unpack_permit(pkt))
