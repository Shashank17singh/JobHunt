"""seen.json doubles as the dedupe index AND the application tracker."""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from .fetch import Job


class Store:
    def __init__(self, path: str | Path = "seen.json"):
        self.path = Path(path)
        self.data: dict[str, dict] = {}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Cannot read the job tracker {self.path}") from exc

    def unseen(self, jobs: list[Job]) -> list[Job]:
        return [job for job in jobs if job.job_id not in self.data or self.is_pending(job)]

    def is_pending(self, job: Job) -> bool:
        row = self.data.get(job.job_id, {})
        return bool(row.get("pending_digest") and not row.get("emailed") and not row.get("applied"))

    def record(self, jobs: list[Job], shortlisted: list[Job]) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        shortlisted_ids = {job.job_id for job in shortlisted}
        for job in jobs:
            row = self.data.setdefault(
                job.job_id,
                {"first_seen": now, "emailed": False, "applied": False, "applied_on": None},
            )
            row.update(
                company=job.company, title=job.title, location=job.location,
                url=job.url, score=job.score, reason=job.reason,
            )
            if job.job_id in shortlisted_ids and not (row["emailed"] or row["applied"]):
                row["pending_digest"] = True
        self.save()

    def mark_emailed(self, shortlisted: list[Job]) -> None:
        for job in shortlisted:
            row = self.data[job.job_id]
            row["emailed"] = True
            row["pending_digest"] = False
        self.save()

    def mark_applied(self, job_id: str) -> bool:
        if job_id not in self.data:
            return False
        self.data[job_id]["applied"] = True
        self.data[job_id]["applied_on"] = datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        )
        self.save()
        return True

    def stats(self) -> dict:
        return {
            "tracked": len(self.data),
            "emailed": sum(1 for v in self.data.values() if v.get("emailed")),
            "applied": sum(1 for v in self.data.values() if v.get("applied")),
        }

    def export_csv(self, path: str | Path = "out/tracker.csv") -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        cols = [
            "first_seen",
            "company",
            "title",
            "location",
            "score",
            "reason",
            "emailed",
            "pending_digest",
            "applied",
            "applied_on",
            "url",
        ]
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["job_id"] + cols, extrasaction="ignore")
            w.writeheader()
            for jid, row in sorted(
                self.data.items(),
                key=lambda kv: kv[1].get("first_seen", ""),
                reverse=True,
            ):
                w.writerow({"job_id": jid, **row})
        return path

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.path.parent, delete=False
        ) as temporary:
            pending_path = Path(temporary.name)
            try:
                json.dump(self.data, temporary, indent=2, ensure_ascii=False)
                temporary.close()
                os.replace(pending_path, self.path)
            finally:
                temporary.close()
                pending_path.unlink(missing_ok=True)
