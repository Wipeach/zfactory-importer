from app.ledger import add_entry, get_entry, list_entries, new_entry, update_entry


def test_add_get_update(tmp_path):
    path = tmp_path / "ledger.json"
    e = new_entry(import_id="i1", package_name="X", user_id="100001")
    add_entry(path, e)
    assert get_entry(path, "i1")["package_name"] == "X"

    update_entry(path, "i1", {"status": "rolled_back"})
    assert get_entry(path, "i1")["status"] == "rolled_back"

    # list sorted desc by timestamp
    e2 = new_entry(import_id="i2", package_name="Y", user_id="100002")
    add_entry(path, e2)
    entries = list_entries(path)
    assert len(entries) == 2
