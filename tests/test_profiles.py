"""Prove sui profili di browser per l'acquisizione di aree autenticate."""
from __future__ import annotations

import pytest

from webforensicpage import profiles
from webforensicpage.pipeline import acquire


@pytest.fixture(autouse=True)
def radice_isolata(tmp_path, monkeypatch):
    monkeypatch.setenv(profiles.PROFILE_ENV, str(tmp_path / "profili"))
    return tmp_path / "profili"


def test_elenco_vuoto_senza_profili():
    assert profiles.list_profiles() == []


def test_nome_profilo_ripulito():
    percorso = profiles.profile_path("cliente rossi/../etc")
    assert percorso.name == "clienterossi..etc"
    assert percorso.parent == profiles.profile_root()


def test_nome_profilo_non_valido():
    with pytest.raises(ValueError):
        profiles.profile_path("///")


def test_elenco_ed_eliminazione(radice_isolata):
    directory = profiles.profile_path("cliente-rossi")
    directory.mkdir(parents=True)
    (directory / "Cookies").write_bytes(b"x" * 2048)

    profili = profiles.list_profiles()
    assert [p["nome"] for p in profili] == ["cliente-rossi"]
    assert profili[0]["byte"] == 2048

    assert profiles.delete_profile("cliente-rossi") is True
    assert profiles.list_profiles() == []
    assert profiles.delete_profile("cliente-rossi") is False


def test_acquisizione_con_profilo_inesistente_viene_rifiutata(tmp_path):
    with pytest.raises(ValueError, match="inesistente"):
        acquire("https://esempio.it", tmp_path, profile="mai-creato", render=True,
                tsa_names=[])
