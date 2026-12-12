from types import SimpleNamespace
from unittest.mock import patch

from jobhunt.cli import JobPipeline
from jobhunt.fetch import Job
from jobhunt.store import Store


def test_failed_digest_retries_and_marks_only_shortlisted_jobs(tmp_path):
    store_path = tmp_path / "seen.json"
    jobs = [
        Job(str(index), "example", "Example", f"Job {index}", "India", "https://example.com", "Role")
        for index in range(3)
    ]
    config = {"digest_file": tmp_path / "digest.html", "tracker_csv": tmp_path / "tracker.csv"}

    def pipeline_for(candidates):
        pipeline = JobPipeline(SimpleNamespace(send=True), config, {}, Store(store_path))
        pipeline.jobs = candidates
        pipeline.shortlist = jobs[:1]
        return pipeline

    with patch("jobhunt.cli.mailer.send", side_effect=RuntimeError("offline")):
        assert not pipeline_for(jobs).finalize_digest()

    pending = Store(store_path).unseen(jobs)
    assert pending == jobs[:1]
    assert Store(store_path).stats()["emailed"] == 0

    with patch("jobhunt.cli.mailer.send") as send:
        assert pipeline_for(pending).finalize_digest()
        send.assert_called_once()

    saved = Store(store_path)
    assert saved.unseen(jobs) == []
    assert [job_id for job_id, row in saved.data.items() if row["emailed"]] == ["0"]
