from apps.core.i18n import t


def test_t_exact_match_returns_requested_language():
    value = {"en": "Store", "bn": "স্টোর"}
    assert t(value, "bn") == "স্টোর"


def test_t_missing_language_falls_back_to_en():
    value = {"en": "Store", "bn": "স্টোর"}
    assert t(value, "fr") == "Store"


def test_t_missing_en_falls_back_to_any_key():
    value = {"bn": "স্টোর"}
    assert t(value, "en") == "স্টোর"


def test_t_empty_dict_returns_empty_string():
    assert t({}, "en") == ""


def test_t_none_returns_empty_string():
    assert t(None, "en") == ""
