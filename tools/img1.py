# -*- coding: utf-8 -*-
r"""1편 이미지 기록 (2026-11-29, docs §12)
원본(D:, 읽기 전용) 사본에: 실행 파일 제자리(LBA 24, 같은 크기) · DATA.BIN = 원래 크기 이하면 제자리(LBA 360, 남는 칸 0),
넘으면 이미지 끝에 새로 붙이고 ISO 디렉터리 레코드(LBA·크기 LE/BE) + PVD 볼륨 크기 (남의 패치와 같은 방식).
섹터마다 EDC/ECC(cdecc). 새 섹터 = 머리(MSF)·서브헤더(08, 마지막 89)."""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import cdecc

SRC = r'D:/hospi/My Documents/한글패치/PS1/ps/Shin Megami Tensei (Japan)/Shin Megami Tensei (Japan).bin'
DST_F = r'F:/hospi/roms/ps roms/Shin Megami Tensei (Japan)/Shin Megami Tensei (Japan).bin'
SEC = 2352; EXE_LBA = 24; DATA_LBA = 360; DATA_SIZE = 33153024


def write_file(img, lba, data):
    for k in range(0, len(data), 2048):
        s = (lba + k // 2048) * SEC; sec = bytearray(img[s:s + SEC])
        chunk = data[k:k + 2048]; sec[24:24 + len(chunk)] = chunk + bytes(2048 - len(chunk))
        cdecc.fix_any(sec, lba + k // 2048); img[s:s + SEC] = sec


def new_sector(lba, data, last):
    sec = bytearray(SEC); sec[1:11] = b'\xff' * 10; cdecc.set_header(sec, lba)
    sub = bytes([0, 0, 0x89 if last else 0x08, 0]); sec[16:20] = sub; sec[20:24] = sub
    sec[24:24 + len(data)] = data; cdecc.fix_sector(sec); return bytes(sec)


def dir_record_pos(img, name):
    rd = lambda lba: img[lba * SEC + 24:lba * SEC + 24 + 2048]
    root = rd(16)[156:156 + 34]; lba = struct.unpack_from('<I', root, 2)[0]; ln = struct.unpack_from('<I', root, 10)[0]
    for k in range((ln + 2047) // 2048):
        d = rd(lba + k); o = 0
        while o < 2048 and d[o]:
            nm = d[o + 33:o + 33 + d[o + 32]].decode('latin1').split(';')[0]
            if nm == name: return (lba + k) * SEC + 24 + o, lba + k
            o += d[o]
    raise SystemExit(f'⛔ ISO 에 {name} 없음')


def build_image(exe, data):
    img = bytearray(open(SRC, 'rb').read())
    write_file(img, EXE_LBA, exe)
    if len(data) <= DATA_SIZE:
        write_file(img, DATA_LBA, data + bytes(DATA_SIZE - len(data)))
        return bytes(img), DATA_LBA
    lba = len(img) // SEC; n = (len(data) + 2047) // 2048
    for k in range(n): img += new_sector(lba + k, data[k * 2048:(k + 1) * 2048], k == n - 1)
    pos, rlba = dir_record_pos(img, 'DATA.BIN')
    struct.pack_into('<I', img, pos + 2, lba); struct.pack_into('>I', img, pos + 6, lba)
    struct.pack_into('<I', img, pos + 10, len(data)); struct.pack_into('>I', img, pos + 14, len(data))
    s = rlba * SEC; sec = bytearray(img[s:s + SEC]); cdecc.fix_any(sec, rlba); img[s:s + SEC] = sec
    vol = len(img) // SEC; s = 16 * SEC; sec = bytearray(img[s:s + SEC])
    struct.pack_into('<I', sec, 24 + 80, vol); struct.pack_into('>I', sec, 24 + 84, vol); cdecc.fix_any(sec, 16); img[s:s + SEC] = sec
    return bytes(img), lba
