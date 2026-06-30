from cdt.normalize import normalize_date, normalize_phone, normalize_skill, normalize_location, normalize_email


def test_normalize_date_valid():
    val, ok, note = normalize_date("July 2019")
    assert ok and val == "2019-07"


def test_normalize_date_unparseable_degrades_to_null():
    val, ok, note = normalize_date("Summer 2021")
    assert val is None and not ok
    assert "vague" in note or "unparseable" in note


def test_normalize_date_present():
    val, ok, note = normalize_date("Present")
    assert val is None and ok  # "present" is a valid signal, not a failure


def test_normalize_phone_e164():
    val, ok, _ = normalize_phone("9876543210", default_region="IN")
    assert ok and val == "+919876543210"


def test_normalize_phone_garbage_degrades_to_null():
    val, ok, note = normalize_phone("not-a-real-number")
    assert val is None and not ok


def test_normalize_skill_known_alias():
    val, ok, note = normalize_skill("JS")
    assert ok and val == "JavaScript"


def test_normalize_skill_unmapped_passes_through():
    val, ok, note = normalize_skill("Carrier Pigeon Ops")
    assert ok and val == "Carrier Pigeon Ops"
    assert "unmapped" in note


def test_normalize_location_known_country():
    norm, ok, note = normalize_location("Bengaluru", "Karnataka", "India")
    assert ok and norm["country"] == "IN"


def test_normalize_location_unknown_country_degrades():
    norm, ok, note = normalize_location(None, None, "Wakanda")
    assert not ok and norm["country"] is None


def test_normalize_email_malformed():
    val, ok, note = normalize_email("not-an-email")
    assert val is None and not ok
