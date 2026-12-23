import json

import pytest

from ops_assistant.logs import LogAccessError, resolve_inside, summarize_logs


def test_summarize_sample_log(settings):
    summary = summarize_logs(settings.logs_dir / "checkout.csv")
    assert summary["total_lines"] == 400
    assert summary["from"] == "2026-12-01T14:00:00"
    assert summary["top_errors"][0]["message"].startswith("MongoServerSelectionError")
    assert next(iter(summary["errors_by_service"])) == "checkout-api"
    json.dumps(summary)  # must be JSON-serializable for the tools


def test_bad_rows_are_counted_not_fatal(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text(
        "timestamp,level,service,message\n"
        "2026-01-01T00:00:00,error,api,boom\n"
        "not-a-date,ERROR,api,boom\n"
        "2026-01-01T00:01:00,INFO,api,ok\n"
    )
    summary = summarize_logs(path)
    assert summary["total_lines"] == 2
    assert summary["skipped_lines"] == 1
    assert summary["error_rate"] == 0.5


def test_missing_columns(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("time,msg\n1,hi\n")
    with pytest.raises(LogAccessError, match="missing columns"):
        summarize_logs(path)


@pytest.mark.parametrize("requested", ["../conftest.py", "/etc/passwd", "../../etc/hosts"])
def test_paths_outside_logs_folder_are_refused(settings, requested):
    with pytest.raises(LogAccessError):
        resolve_inside(settings.logs_dir, requested)


def test_missing_file(settings):
    with pytest.raises(LogAccessError, match="does not exist"):
        resolve_inside(settings.logs_dir, "nope.csv")
