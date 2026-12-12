# -*- coding: utf-8 -*-
"""跨平台字节哈希：换行先归一到 LF 再算 SHA-256。

Windows 工作区是 CRLF、Linux checkout 是 LF，直接对 read_bytes() 取哈希会让同一份
内容在两个平台得到不同摘要，归档里的 provenance 会随平台漂移（C-118 的 CI 失败根因）。
"""
import hashlib
import pathlib


def norm_bytes(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def sha256_file(path) -> str:
    return hashlib.sha256(norm_bytes(pathlib.Path(path).read_bytes())).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(norm_bytes(text.encode("utf-8"))).hexdigest()
