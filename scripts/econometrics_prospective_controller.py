"""Apply controller write policy outside the registered prospective implementation."""
import pandas as pd

import econometrics_prospective as prospective


def capture_status(report, client, *, allow_write):
    if allow_write is True:
        return prospective.capture_status(report, client)

    try:
        records = prospective.read_records(client)
        panel = report["panel"]
        origin = panel["timestamps"][-1]
        observed = pd.Timestamp(panel["observed_at"])
        status = "WAITING_FOR_FRESH_WEEK"
        if origin >= prospective.START:
            cutoff = prospective.decision(origin)
            if cutoff <= observed < cutoff + pd.Timedelta(days=1):
                archived = any(record["origin"] == origin for record in records)
                status = "WEEK_ALREADY_ARCHIVED" if archived else "CAPTURE_NOT_AUTHORIZED"

        result = prospective.blank(status)
        if records:
            first = records[0]["freeze"]["first_origin"]
            result.update(
                first_origin=first,
                last_origin=records[-1]["origin"],
                archived_weeks=len(records),
                signal_weeks=sum(
                    (pd.Timestamp(record["origin"]) - pd.Timestamp(first)).days // 7
                    < prospective.SIGNAL_WEEKS for record in records
                ),
                freeze_sha256=records[0]["freeze_sha256"],
                scores=prospective.scores(records),
            )
        return result
    except Exception as exc:
        unavailable = getattr(exc, "code", None) in ("PGRST202", "PGRST205", "42P01", "42883")
        return prospective.blank("NOT_ENABLED" if unavailable else "ARCHIVE_FAILED")
