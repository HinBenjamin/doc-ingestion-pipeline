import pytest

from ingest.profil import load_profil, resolve_profil


def test_default_is_generique(monkeypatch):
    monkeypatch.delenv("PROFIL", raising=False)
    monkeypatch.delenv("PROFIL_PATH", raising=False)
    p = resolve_profil()
    assert p.reference_motif is None and p.resume_fin == "intertitre"


def test_env_selects_named_profile(monkeypatch):
    monkeypatch.delenv("PROFIL_PATH", raising=False)
    monkeypatch.setenv("PROFIL", "anses")
    assert resolve_profil().reference_format == "{1}-SA-{2}"


def test_anses_profile():
    p = load_profil("anses")
    assert p.reference_motif.search("saisine 2021 - SA - 0123") and p.reference_format == "{1}-SA-{2}"
    assert (p.titre_ancre, p.titre_marqueur, p.titre_prefixe) == ("avis", "relatif", "Avis ")
    assert p.resume_prefere == ("agence", "anses") and p.resume_fin == "majuscules"


def test_client_file_overrides_and_inherits(tmp_path):
    f = tmp_path / "client.toml"
    f.write_text('[resume]\nintrouvable = "synthèse introuvable"\n', encoding="utf-8")
    p = load_profil(path=f)
    assert p.resume_introuvable == "synthèse introuvable" and p.resume_titres == ("conclusion", "synthese", "resume")


def test_client_file_may_hold_site_sections(tmp_path):
    f = tmp_path / "client.toml"
    f.write_text('[interface]\noutil = "X"\n[ia]\nrefus = "Non."\n[titre]\nancre = "note"\n', encoding="utf-8")
    assert load_profil(path=f).titre_ancre == "note"


@pytest.mark.parametrize("text", ['[reference]\nmotif = "("\n', '[resume]\nfin = "page"\n',
                                  '[autre]\nx = 1\n', '[resume]\ninconnu = 1\n', '[resume]\ntitres = "conclusion"\n',
                                  '[reference]\nmotif = \'(\\d{4})-(\\d{3})\'\nformat = "{1}-{3}"\n',
                                  '[reference]\nformat = "{1}"\n'])
def test_invalid_profile_raises(tmp_path, text):
    f = tmp_path / "p.toml"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_profil(path=f)


def test_unknown_name_raises():
    with pytest.raises(ValueError):
        load_profil("inconnu")


def test_profile_words_are_folded(tmp_path):
    f = tmp_path / "c.toml"
    f.write_text('[titre]\nancre = "Note"\nmarqueur = "Relative"\n[resume]\ntitres = ["Synthèse"]\nprefere = ["Équipe"]\n', encoding="utf-8")
    p = load_profil(path=f)
    assert (p.titre_ancre, p.resume_titres, p.resume_prefere) == ("note", ("synthese",), ("equipe",))
