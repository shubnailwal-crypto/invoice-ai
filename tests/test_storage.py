from api.storage import S3ObjectStore, sanitize_filename, sha256_hex, upload_key


class FakeS3Client:
    """In-memory stand-in for a boto3 S3 client. Records every call."""

    def __init__(self):
        self.objects: dict[tuple[str, str], bytes] = {}
        self.put_calls: list[dict] = []

    def put_object(self, *, Bucket, Key, Body, ContentType):
        self.put_calls.append({"Bucket": Bucket, "Key": Key, "ContentType": ContentType})
        self.objects[(Bucket, Key)] = Body

    def get_object(self, *, Bucket, Key):
        import io

        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}


def test_sha256_matches_known_value():
    assert sha256_hex(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_sha256_is_over_the_bytes_not_the_filename():
    assert sha256_hex(b"same") == sha256_hex(b"same")
    assert sha256_hex(b"same") != sha256_hex(b"other")


def test_sanitize_filename_drops_directories_and_unsafe_characters():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("my invoice (1).pdf") == "my_invoice_1_.pdf"
    assert sanitize_filename("...") == "upload"


def test_upload_key_is_content_addressed():
    digest = sha256_hex(b"abc")
    assert upload_key(digest, "Rechnung 1.pdf") == f"uploads/{digest}/Rechnung_1.pdf"


def test_s3_store_round_trip_uses_the_bucket_and_key():
    client = FakeS3Client()
    store = S3ObjectStore("invoices-test", client=client)
    store.put_bytes("uploads/abc/a.pdf", b"%PDF-1.4 data", "application/pdf")
    assert store.get_bytes("uploads/abc/a.pdf") == b"%PDF-1.4 data"
    assert client.put_calls == [{
        "Bucket": "invoices-test", "Key": "uploads/abc/a.pdf", "ContentType": "application/pdf",
    }]
