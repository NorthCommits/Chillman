from datetime import UTC, datetime
from app.archive.writer import ArchivedMessage, ArchiveRecord, ArchiveWriter


def test_archive_object_has_no_raw_value(aws, settings):
    writer = ArchiveWriter(
        session=aws.session,
        bucket_name=settings.chilman_archive_bucket,
        kms_key_id=settings.chilman_archive_kms_key_id,
    )
    record = ArchiveRecord(
        request_id="req-1",
        app_id="app-1",
        user_hash="user-a",
        created_at=datetime(2026, 12, 29, 12, 0, 0, tzinfo=UTC),
        messages=[ArchivedMessage(role="user", content="PAN ABCPE1234F")],
    )
    writer.write(record)
    client = aws.session.client("s3")
    listed = client.list_objects_v2(Bucket=settings.chilman_archive_bucket)
    assert listed["KeyCount"] == 1
    body = client.get_object(Bucket=settings.chilman_archive_bucket, Key=listed["Contents"][0]["Key"])["Body"].read()
    assert b"ABCPE1234F" not in body
