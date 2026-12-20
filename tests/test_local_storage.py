"""Tests for keeping picture files in a folder (no database needed)."""

import pytest

from app.storage import LocalStorage, StorageError


@pytest.fixture()
def storage(tmp_path):
    return LocalStorage(tmp_path / "uploads")


def test_a_file_can_be_saved_and_read_back_even_in_new_folders(storage):
    storage.save("listings/12/photo-one.jpg", b"picture bytes")

    assert storage.read("listings/12/photo-one.jpg") == b"picture bytes"
    assert storage.exists("listings/12/photo-one.jpg") is True


def test_saving_again_replaces_the_file(storage):
    storage.save("listings/1/a.jpg", b"first")
    storage.save("listings/1/a.jpg", b"second")

    assert storage.read("listings/1/a.jpg") == b"second"


def test_a_file_can_be_removed_and_removing_a_missing_file_is_fine(storage):
    storage.save("listings/1/a.jpg", b"x")

    storage.delete("listings/1/a.jpg")
    storage.delete("listings/1/a.jpg")

    assert storage.exists("listings/1/a.jpg") is False


def test_reading_a_missing_file_gives_a_clear_error(storage):
    with pytest.raises(StorageError):
        storage.read("listings/1/missing.jpg")
    assert storage.exists("listings/1/missing.jpg") is False


def test_a_whole_listing_folder_can_be_removed_without_touching_others(storage):
    storage.save("listings/1/a.jpg", b"x")
    storage.save("listings/1/b.jpg", b"x")
    storage.save("listings/2/a.jpg", b"x")

    storage.delete_prefix("listings/1")
    storage.delete_prefix("listings/99")  # nothing there: fine

    assert storage.exists("listings/1/a.jpg") is False
    assert storage.exists("listings/1/b.jpg") is False
    assert storage.exists("listings/2/a.jpg") is True


def test_file_names_that_try_to_leave_the_storage_folder_are_refused(storage, tmp_path):
    bad_keys = [
        "../outside.jpg", "/absolute.jpg", "listings/../../outside.jpg", "a/../b.jpg", "Listings/A.jpg",
        "listings//a.jpg", "listings/a b.jpg", ".hidden.jpg", "", "listings/", "x" * 201, None, 5,
        "listings\\a.jpg", "listings/..a.jpg",
    ]

    for key in bad_keys:
        with pytest.raises(StorageError):
            storage.save(key, b"data")
        with pytest.raises(StorageError):
            storage.read(key)

    outside = [path for path in tmp_path.rglob("*") if "uploads" not in path.parts and path != tmp_path / "uploads"]
    assert outside == []


def test_nothing_or_the_wrong_kind_of_data_is_refused(storage):
    for bad in [b"", None, "text", 123]:
        with pytest.raises(StorageError):
            storage.save("listings/1/a.jpg", bad)
    assert storage.exists("listings/1/a.jpg") is False


def test_no_half_written_files_are_left_behind(storage, tmp_path):
    storage.save("listings/1/a.jpg", b"x" * 1000)

    names = sorted(path.name for path in (tmp_path / "uploads" / "listings" / "1").iterdir())

    assert names == ["a.jpg"]


def test_two_storage_objects_on_the_same_folder_share_their_files(tmp_path):
    first = LocalStorage(tmp_path / "uploads")
    second = LocalStorage(tmp_path / "uploads")

    first.save("listings/1/a.jpg", b"x")

    assert second.read("listings/1/a.jpg") == b"x"