"""Verifica delle funzioni di impronta e dell'albero di Merkle."""
from __future__ import annotations

import hashlib

from webforensicpage.hashing import (
    PRIMARY,
    canonical_json,
    hash_bytes,
    hash_file,
    hash_tree,
    merkle_root,
)


def test_hash_bytes_coincide_con_hashlib():
    data = b"prova di acquisizione"
    digests = hash_bytes(data)
    assert digests[PRIMARY] == hashlib.sha256(data).hexdigest()
    assert digests["sha3_512"] == hashlib.sha3_512(data).hexdigest()
    assert digests["blake2b"] == hashlib.blake2b(data).hexdigest()


def test_hash_file_su_file_grande(tmp_path):
    path = tmp_path / "grande.bin"
    payload = b"x" * (3 * 1024 * 1024 + 7)
    path.write_bytes(payload)
    assert hash_file(path)[PRIMARY] == hashlib.sha256(payload).hexdigest()


def test_merkle_root_cambia_con_il_contenuto():
    entries = [{"path": "a.txt", "digests": {PRIMARY: "aa" * 32}},
               {"path": "b.txt", "digests": {PRIMARY: "bb" * 32}}]
    radice = merkle_root(entries)
    entries[1]["digests"][PRIMARY] = "cc" * 32
    assert merkle_root(entries) != radice


def test_merkle_root_cambia_con_il_nome_del_file():
    base = [{"path": "a.txt", "digests": {PRIMARY: "aa" * 32}}]
    rinominato = [{"path": "z.txt", "digests": {PRIMARY: "aa" * 32}}]
    assert merkle_root(base) != merkle_root(rinominato)


def test_merkle_root_e_deterministica():
    entries = [{"path": f"f{i}", "digests": {PRIMARY: f"{i:064x}"}} for i in range(7)]
    assert merkle_root(entries) == merkle_root(entries)


def test_hash_tree_ordina_e_esclude(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "b.txt").write_text("b")
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "sub" / "c.txt").write_text("c")
    (tmp_path / "escluso.txt").write_text("x")
    entries = hash_tree(tmp_path, exclude=["escluso.txt"])
    assert [item["path"] for item in entries] == ["a.txt", "b.txt", "sub/c.txt"]


def test_canonical_json_e_stabile():
    primo = canonical_json({"b": 1, "a": {"d": 2, "c": 3}})
    secondo = canonical_json({"a": {"c": 3, "d": 2}, "b": 1})
    assert primo == secondo
