import validate_ssot


def test_repository_registers_have_no_errors():
    assert validate_ssot.errors(validate_ssot.load()) == []


def test_committed_report_is_current():
    expected = validate_ssot.report(validate_ssot.load())
    assert validate_ssot.REPORT.read_text(encoding="utf-8") == expected


def test_detects_unknown_reference_and_duplicate():
    ssot = validate_ssot.load()
    ssot["use_cases"][0]["requirements"] = ["R99"]
    ssot["use_cases"].append(dict(ssot["use_cases"][1]))
    found = "\n".join(validate_ssot.errors(ssot))
    assert "unknown requirement R99" in found
    assert "duplicate id UC02" in found


def test_detects_subtest_drift():
    ssot = validate_ssot.load()
    poc = next(p for p in ssot["pocs"] if p["id"] == "P14")
    poc["subtests"][0]["test"] = "changed"
    assert any(e.startswith("PT-01:") for e in validate_ssot.errors(ssot))
