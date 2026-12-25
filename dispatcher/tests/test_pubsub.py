import base64
import json
import unittest

from app.pubsub import (
    InvalidPubSubBase64Error,
    InvalidPubSubJsonError,
    InvalidPubSubMessageError,
    MalformedPubSubEnvelopeError,
    parse_pubsub_push_message,
)


class PubSubPushParserTestCase(unittest.TestCase):
    @staticmethod
    def make_envelope(payload):
        encoded = base64.b64encode(
            json.dumps(payload).encode("utf-8")
        ).decode("ascii")
        return {"message": {"data": encoded}}

    def test_valid_message_with_gcs_uri(self):
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
                "gcs_uri": "gs://voxscribe-ai-storage/video.mp4",
            }
        )

        result = parse_pubsub_push_message(envelope)

        self.assertEqual(result.video_id, 42)
        self.assertEqual(result.processing_job_id, 73)
        self.assertEqual(
            result.gcs_uri,
            "gs://voxscribe-ai-storage/video.mp4",
        )

    def test_valid_message_without_gcs_uri(self):
        envelope = self.make_envelope(
            {
                "video_id": 42,
                "processing_job_id": 73,
            }
        )

        result = parse_pubsub_push_message(envelope)

        self.assertEqual(result.video_id, 42)
        self.assertEqual(result.processing_job_id, 73)
        self.assertIsNone(result.gcs_uri)

    def test_malformed_envelope(self):
        for envelope in (None, [], {}, {"message": []}):
            with self.subTest(envelope=envelope):
                with self.assertRaises(MalformedPubSubEnvelopeError):
                    parse_pubsub_push_message(envelope)

    def test_missing_encoded_data(self):
        with self.assertRaises(MalformedPubSubEnvelopeError):
            parse_pubsub_push_message({"message": {}})

    def test_invalid_base64(self):
        envelope = {
            "message": {
                "data": "not valid base64%%%",
            }
        }

        with self.assertRaises(InvalidPubSubBase64Error):
            parse_pubsub_push_message(envelope)

    def test_invalid_utf8_json(self):
        encoded = base64.b64encode(b"\xff\xfe").decode("ascii")

        with self.assertRaises(InvalidPubSubJsonError):
            parse_pubsub_push_message({"message": {"data": encoded}})

    def test_invalid_json(self):
        encoded = base64.b64encode(b"{not-json").decode("ascii")

        with self.assertRaises(InvalidPubSubJsonError):
            parse_pubsub_push_message({"message": {"data": encoded}})

    def test_missing_required_fields(self):
        for payload in (
            {},
            {"video_id": 42},
            {"processing_job_id": 73},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(InvalidPubSubMessageError):
                    parse_pubsub_push_message(self.make_envelope(payload))

    def test_invalid_identifiers(self):
        for payload in (
            {"video_id": 0, "processing_job_id": 73},
            {"video_id": 42, "processing_job_id": ""},
            {"video_id": True, "processing_job_id": 73},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(InvalidPubSubMessageError):
                    parse_pubsub_push_message(self.make_envelope(payload))

    def test_invalid_optional_gcs_uri(self):
        for gcs_uri in (
            "",
            "https://example.com/video.mp4",
            123,
        ):
            with self.subTest(gcs_uri=gcs_uri):
                envelope = self.make_envelope(
                    {
                        "video_id": 42,
                        "processing_job_id": 73,
                        "gcs_uri": gcs_uri,
                    }
                )
                with self.assertRaises(InvalidPubSubMessageError):
                    parse_pubsub_push_message(envelope)


if __name__ == "__main__":
    unittest.main()

