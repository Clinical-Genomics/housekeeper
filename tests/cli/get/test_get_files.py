"""Tests for cli get file functionality"""

from datetime import datetime

from click.testing import CliRunner
from pytest_mock import MockerFixture
from rich.table import Table

from housekeeper.cli.get import files_cmd
from housekeeper.services.file_report_service.utils import (
    _get_suffix,
    get_files_table,
    squash_names,
)
from housekeeper.store.models import Bundle, File, Version
from housekeeper.store.store import Store
from tests.cli.conftest import populated_context


def test_get_files_no_files(base_context, cli_runner):
    """Test to get all files when there are no files"""
    # GIVEN a context with a populated store and a cli runner
    store = base_context["store"]

    # GIVEN a store without files
    assert not store.get_files().all()

    # WHEN fetching all files by not specifying any file
    result = cli_runner.invoke(files_cmd, ["--json"], obj=base_context)

    # THEN assert that output was produced
    assert result.exit_code == 0


def test_get_files_json(populated_context, cli_runner):
    """Test to get all files from a populated store"""
    # GIVEN a context
    store: Store = populated_context["store"]

    # GIVEN a store with files

    # WHEN fetching all files
    result = cli_runner.invoke(files_cmd, ["--json"], obj=populated_context)

    # THEN assert that the full paths of all local files were printed
    local_files: list[File] = store.get_files(local_only=True)
    for file in local_files:
        assert file.full_path in result.output

    # THEN assert that the relative paths for the remote files were printed
    remote_files: list[File] = store.get_files(remote_only=True)
    for file in remote_files:
        assert file.path in result.output


def test_get_files(populated_context, cli_runner, mocker: MockerFixture):
    """Test to get all files from a populated store in human friendly format"""
    # GIVEN a context and a store
    store: Store = populated_context["store"]

    # GIVEN a store with some files
    assert store.get_files().all()

    # GIVEN a local file name
    row_spy = mocker.spy(Table, "add_row")
    file: File = store.get_files(local_only=True).first()

    # WHEN fetching all files by not specifying any file
    cli_runner.invoke(files_cmd, [], obj=populated_context)

    # THEN assert that the full file path is shown
    file_paths_in_output = [done_call.args[2] for done_call in row_spy.call_args_list]
    assert any(file.full_path in file_path for file_path in file_paths_in_output)


def test_get_files_tag(populated_context, cli_runner, vcf_tag_name):
    """Test to get files with a specific tag from a populated store"""
    # GIVEN a context with a populated store
    store: Store = populated_context["store"]

    # GIVEN a store with some files that are tagged
    tagged_files: list[File] = store.get_files(tag_names=[vcf_tag_name]).all()
    assert tagged_files

    # WHEN fetching all files by not specifying any file
    result = cli_runner.invoke(files_cmd, ["--tag", vcf_tag_name, "--json"], obj=populated_context)

    # THEN assert that all files where fetched
    for file in tagged_files:
        assert file.path in result.output


def test_get_files_with_file_type(populated_context: dict, store: Store, vcf_tag_name: str):
    """Test to get files with a specific file type from a populated store"""
    cli_runner = CliRunner()
    # GIVEN a store with a file with a file type vcf

    vcf_file = File(file_type="vcf", path="path/to/vcf/file")
    other_file = File(file_type="other", path="path/to/other/file")

    version = Version(created_at=datetime.now(), files=[vcf_file, other_file])
    bundle = Bundle(name="case_1", created_at=datetime.now(), versions=[version])
    store.session.add(bundle)
    store.session.commit()
    populated_context["store"] = store

    # WHEN fetching the file by file type
    result = cli_runner.invoke(files_cmd, ["--file-type", "vcf", "--json"], obj=populated_context)

    # THEN assert that only the vcf file was fetched
    assert vcf_file.path in result.output
    assert other_file.path not in result.output


def test_get_files_with_multiple_file_types(populated_context: dict, store: Store):
    """Test fetching files filtering by multiple file types."""
    cli_runner = CliRunner()
    # GIVEN a store with files of different file types
    vcf_file = File(file_type="vcf", path="path/to/vcf/file")
    bam_file = File(file_type="bam", path="path/to/bam/file")
    other_file = File(file_type="other", path="path/to/other/file")
    version = Version(created_at=datetime.now(), files=[vcf_file, bam_file, other_file])
    bundle = Bundle(name="case_1", created_at=datetime.now(), versions=[version])
    store.session.add(bundle)
    store.session.commit()
    populated_context["store"] = store

    # WHEN fetching the files by multiple file types
    result = cli_runner.invoke(
        files_cmd, ["-ft", "vcf", "--file-type", "bam", "--json"], obj=populated_context
    )

    # THEN assert that only the vcf and bam files were fetched
    assert result.exit_code == 0
    assert vcf_file.path in result.output
    assert bam_file.path in result.output
    assert other_file.path not in result.output


def test_get_files_multiple_tags(populated_context, cli_runner, vcf_tag_name, family_tag_name):
    """Test to get files with multiple tags tag from a populated store"""
    # GIVEN a context with a populated store
    store: Store = populated_context["store"]

    # GIVEN a store with some files that are tagged
    files: list[File] = store.get_files(tag_names=[vcf_tag_name, family_tag_name]).all()
    assert files

    # WHEN fetching all files by not specifying any file
    result = cli_runner.invoke(
        files_cmd,
        ["--tag", vcf_tag_name, "--tag", family_tag_name, "--json"],
        obj=populated_context,
    )

    # THEN assert that all files where fetched
    for file in files:
        assert file.path in result.output


def test_get_files_rare_tag(populated_context, cli_runner, family_tag_name):
    """Test to get files with a tag that is not on all files from a populated store"""
    # GIVEN a context with a populated store and a cli runner
    store: Store = populated_context["store"]

    # GIVEN a store with some tagged files
    tagged_files: list[File] = store.get_files(tag_names=[family_tag_name]).all()

    # WHEN fetching all tagged files
    result = cli_runner.invoke(
        files_cmd, ["--tag", family_tag_name, "--json"], obj=populated_context
    )

    # THEN all tagged files where fetched
    for tagged_file in tagged_files:
        assert tagged_file.path in result.output


def test_get_files_compact():
    """Test to get all files from a populated store in human friendly format, subsequent names concatenated"""
    # GIVEN an example result file list
    file_list = [
        {"path": "family.vcf", "full_path": "tests/family.vcf", "tags": [], "id": 7},
        {
            "path": "family.2.vcf",
            "full_path": "/tests/family.2.vcf",
            "tags": [],
            "id": 8,
        },
        {
            "path": "family.3.vcf",
            "full_path": "/tests/family.3.vcf",
            "tags": [],
            "id": 9,
        },
    ]

    # WHEN calling `squash_names` on list of files
    squashed = squash_names(file_list)

    # THEN assert that the file names displayed are squashed
    assert len(squashed) < len(file_list)


def test_get_suffix():
    # GIVEN
    dont_split_name1 = "asdf2.asdf.vcf"
    dont_split_name2 = "1123"
    dont_split_name3 = "asdf.vcf"
    dont_split_name4 = "asdf_2.asdf.vcf"

    split_name1 = "asdf1.png"
    split_name2 = "asdf8A8_7777_asdf_8.png"

    # THEN assert filename parsing *does not* split name into (prefix, integer, suffix)
    assert (dont_split_name1, "", "") == _get_suffix(dont_split_name1)
    assert (dont_split_name2, "", "") == _get_suffix(dont_split_name2)
    assert (dont_split_name3, "", "") == _get_suffix(dont_split_name3)
    assert (dont_split_name4, "", "") == _get_suffix(dont_split_name4)

    # THEN assert filename parsing *does* split name into (prefix, integer, suffix)
    assert (split_name1, "", "") != _get_suffix(split_name1)
    assert (split_name2, "", "") != _get_suffix(split_name2)


def test_files_table_shows_file_type_before_tags():
    """Test that the files table has a file type column placed just before the tags column."""
    # GIVEN a formatted file row with a file type and a tag
    rows = [
        {
            "id": 1,
            "full_path": "path/to/file.vcf",
            "path": "path/to/file.vcf",
            "file_type": "vcf",
            "tags": [{"id": 1, "name": "variants"}],
        }
    ]

    # WHEN building the files table
    table = get_files_table(rows=rows, header="Local files", file_names=False)

    # THEN the file type column is the second to last, just before tags
    headers = [column.header for column in table.columns]
    assert headers[-2:] == ["File type", "Tags"]

    # THEN the file type value is shown in that column
    assert list(table.columns[-2].cells) == ["vcf"]
