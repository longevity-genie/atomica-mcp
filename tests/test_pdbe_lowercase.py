"""Unit tests for PDBe API requests with uppercase PDB IDs.

The PDBe API is case-sensitive: URLs such as
``.../mappings/uniprot_segments/2FLU`` return 404 while
``.../mappings/uniprot_segments/2flu`` return 200. PDB IDs are
conventionally written in uppercase, so every PDBe URL must send the
lowercase form.
"""

import requests

import atomica_mcp.mining.pdb_metadata as pdb_metadata


class _FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} Client Error")

    def json(self):
        return self._payload


_DB = {
    "/mappings/uniprot_segments/": {
        "2flu": {
            "UniProt": {
                "Q14145": {"mappings": [{"chain_id": "A"}]},
                "Q16236": {"mappings": [{"chain_id": "B"}]},
            }
        }
    },
    "/pdb/entry/molecules/": {
        "2flu": [
            {"molecule_type": "polypeptide(L)", "molecule_name": ["KEAP1"], "in_chains": ["A"]},
            {"molecule_type": "ligand", "molecule_name": ["GOL"], "in_chains": ["A"]},
        ]
    },
    "/pdb/entry/summary/": {
        "2flu": [
            {
                "title": "Crystal Structure of the Kelch-Neh2 Complex",
                "experimental_method": ["X-ray diffraction"],
                "deposition_date": "20060106",
                "number_of_entities": {"protein": 1},
            }
        ]
    },
    "/pdb/entry/experiment/": {"2flu": [{"resolution": 2.1}]},
    "/pdb/entry/entities/": {
        "2flu": [
            {
                "molecule_type": ["polypeptide(L)"],
                "source": [{"organism_scientific_name": "Homo sapiens", "tax_id": 9606}],
            }
        ]
    },
    "/mappings/uniprot/": {"2flu": {"UniProt": {"Q14145": {}}}},
    "/mappings/best_structures/": {"2flu": {"Q14145": {"uniprot_start": 1}}},
}


def _install_fake_requests(monkeypatch, status_override=None):
    calls = []

    def fake_get(url, timeout=30):
        calls.append(url)
        for suffix, payload in _DB.items():
            if url.endswith(suffix + "2FLU") or url.endswith(suffix + "UPPER"):
                return _FakeResponse(404)
            if suffix in url:
                key = url.rsplit("/", 1)[-1]
                if key != key.lower():
                    return _FakeResponse(404)
                if status_override and suffix in status_override:
                    return _FakeResponse(status_override[suffix])
                return _FakeResponse(200, payload)
        # Unknown endpoint: behave like a missing mapping
        return _FakeResponse(404)

    monkeypatch.setattr(pdb_metadata.requests, "get", fake_get)
    return calls


def test_get_complex_info_accepts_uppercase_pdb_id(monkeypatch):
    calls = _install_fake_requests(monkeypatch)

    info = pdb_metadata.get_complex_info("2FLU", "Q14145")

    assert info is not None
    assert info.has_protein_complex is True
    assert info.has_ligand is True
    assert info.has_nucleotide is False
    assert info.protein_complex_details == ["Q14145: chains A", "Q16236: chains B"]
    # Every PDBe request must use the lowercase PDB ID
    assert calls
    assert all(url.endswith("/2flu") for url in calls), calls


def test_get_complex_info_missing_mapping_returns_none_without_retry(monkeypatch):
    calls = _install_fake_requests(monkeypatch, {"/mappings/uniprot_segments/": 404})

    info = pdb_metadata.get_complex_info("2FLU", "Q14145")

    assert info is None
    # A 404 is not retried and does not raise RetryError
    assert len(calls) == 1
    assert calls[0].endswith("/mappings/uniprot_segments/2flu")


def test_get_complex_info_missing_molecules_still_returns_info(monkeypatch):
    _install_fake_requests(monkeypatch, {"/pdb/entry/molecules/": 404})

    info = pdb_metadata.get_complex_info("2FLU", "Q14145")

    assert info is not None
    assert info.has_protein_complex is True
    assert info.has_ligand is False


def test_get_pdb_structure_metadata_accepts_uppercase_pdb_id(monkeypatch):
    calls = _install_fake_requests(monkeypatch)

    metadata = pdb_metadata.get_pdb_structure_metadata("2FLU")

    assert metadata is not None
    assert metadata["pdb_id"] == "2FLU"
    assert metadata["experimental_method"] == "X-RAY DIFFRACTION"
    assert metadata["resolution"] == 2.1
    assert calls
    assert all(url.endswith("/2flu") for url in calls), calls


def test_resolve_uniprot_ids_uses_lowercase_pdbe_url(monkeypatch):
    calls = _install_fake_requests(monkeypatch)

    uniprot_ids = pdb_metadata.resolve_uniprot_ids_with_fallbacks("2FLU")

    assert uniprot_ids == ["Q14145"]
    assert calls[0].endswith("/mappings/uniprot/2flu")


def test_get_uniprot_mappings_sifts_accepts_uppercase_pdb_id(monkeypatch):
    calls = _install_fake_requests(monkeypatch)

    mappings = pdb_metadata.get_uniprot_mappings_sifts("2FLU")

    assert mappings == {"Q14145": {"uniprot_start": 1}}
    assert calls[0].endswith("/mappings/best_structures/2flu")
