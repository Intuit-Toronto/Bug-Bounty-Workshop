import os
import tempfile
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .batch import process_batch
from .forms import BatchUploadForm
from .halftone import apply_halftone
from .models import ActivityLog, BatchJob, ImageUpload, Preset
from .utils import validate_preset_config


def build_test_image(name="test.png", color=(0, 0, 0)):
    buffer = BytesIO()
    image = Image.new("RGB", (20, 20), color)
    image.save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class ProcessorViewRegressionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="viewer", password="password123")
        self.client.force_login(self.user)

    def test_preset_creation_saves_default_flag(self):
        response = self.client.post(
            reverse("preset_create"),
            {
                "name": "Default Preset",
                "dot_spacing": 10,
                "style": "classic",
                "is_default": "on",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("preset_list"))
        preset = Preset.objects.get(user=self.user, name="Default Preset")
        self.assertTrue(preset.is_default)

    def test_gallery_ajax_cursor_does_not_repeat_items(self):
        for index in range(20):
            ImageUpload.objects.create(
                user=self.user,
                original=f"uploads/{index}.png",
                processed=f"processed/{index}.png",
                title=f"Image {index}",
            )

        first_page = self.client.get(
            reverse("gallery"),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        ).json()
        first_ids = [item["id"] for item in first_page["results"]]
        second_page = self.client.get(
            f"{reverse('gallery')}?after={first_ids[-1]}",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        ).json()
        second_ids = [item["id"] for item in second_page["results"]]

        self.assertTrue(first_page["has_more"])
        self.assertFalse(set(first_ids) & set(second_ids))
        self.assertFalse(second_page["has_more"])

    def test_presets_heading_is_visible(self):
        template = Path(__file__).resolve().parent / "templates" / "processor" / "presets.html"

        self.assertIn("<h1>Your Presets</h1>", template.read_text())

    def test_failed_batch_status_is_reported_as_complete_for_polling(self):
        batch = BatchJob.objects.create(
            user=self.user,
            total_images=2,
            processed_count=0,
            status="failed",
        )

        response = self.client.get(
            reverse("batch_status", kwargs={"batch_id": batch.pk}),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(
            response.json(),
            {
                "status": "failed",
                "processed_count": 0,
                "total_images": 2,
                "progress": 0,
                "completed": True,
            },
        )


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"], RATE_LIMIT_WINDOW=5, RATE_LIMIT_UPLOADS=2)
class ProcessorMiddlewareRegressionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ratelimit", password="password123")
        self.client.force_login(self.user)

    def test_recent_uploads_are_rate_limited(self):
        now = timezone.now()
        ActivityLog.objects.bulk_create(
            [
                ActivityLog(user=self.user, path="/", method="POST", status_code=302),
                ActivityLog(user=self.user, path="/", method="POST", status_code=302),
            ]
        )
        ActivityLog.objects.filter(user=self.user).update(timestamp=now - timedelta(minutes=1))

        response = self.client.post(reverse("upload"))

        self.assertEqual(response.status_code, 429)

    def test_old_uploads_do_not_trigger_rate_limit(self):
        now = timezone.now()
        ActivityLog.objects.bulk_create(
            [
                ActivityLog(user=self.user, path="/", method="POST", status_code=302),
                ActivityLog(user=self.user, path="/", method="POST", status_code=302),
            ]
        )
        ActivityLog.objects.filter(user=self.user).update(timestamp=now - timedelta(minutes=10))

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("upload"),
                    {"image": build_test_image("upload.png")},
                )

        self.assertEqual(response.status_code, 302)


class ProcessorModelAndFormRegressionTests(TestCase):
    def test_public_uploads_receive_unique_share_tokens(self):
        user = User.objects.create_user(username="tokens", password="password123")

        first = ImageUpload.objects.create(user=user, original="uploads/first.png", is_public=True)
        second = ImageUpload.objects.create(user=user, original="uploads/second.png", is_public=True)

        self.assertTrue(first.share_token)
        self.assertTrue(second.share_token)
        self.assertNotEqual(first.share_token, second.share_token)

    def test_batch_form_renders_multiple_file_input(self):
        rendered = str(BatchUploadForm()["images"])

        self.assertIn("multiple", rendered)
        self.assertNotIn("allow_multiple_selected", rendered)

    def test_validate_preset_config_rejects_non_positive_or_boolean_spacing(self):
        invalid_configs = [
            {"dot_spacing": 0, "style": "classic"},
            {"dot_spacing": -1, "style": "classic"},
            {"dot_spacing": True, "style": "classic"},
        ]

        for config in invalid_configs:
            with self.assertRaisesMessage(ValidationError, "dot_spacing"):
                validate_preset_config(config)


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class ProcessorBatchRegressionTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_root.cleanup)
        self.user = User.objects.create_user(username="batcher", password="password123")

    @override_settings()
    def test_empty_batch_is_marked_failed(self):
        with override_settings(MEDIA_ROOT=self.media_root.name):
            batch = BatchJob.objects.create(user=self.user, total_images=3)

            process_batch(batch.pk)
            batch.refresh_from_db()

            self.assertEqual(batch.status, "failed")
            self.assertEqual(batch.total_images, 0)
            self.assertEqual(batch.processed_count, 0)

    def test_batch_uses_actual_image_count_and_marks_failures(self):
        with override_settings(MEDIA_ROOT=self.media_root.name):
            batch = BatchJob.objects.create(user=self.user, total_images=5)
            ImageUpload.objects.create(
                user=self.user,
                batch=batch,
                original=build_test_image("broken.png"),
                title="Broken",
            )

            with patch("processor.batch.apply_halftone", side_effect=RuntimeError("boom")):
                process_batch(batch.pk)

            batch.refresh_from_db()
            self.assertEqual(batch.total_images, 1)
            self.assertEqual(batch.processed_count, 0)
            self.assertEqual(batch.status, "failed")


class ProcessorHalftoneRegressionTests(TestCase):
    def test_classic_halftone_keeps_dark_regions_darker(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source_path = os.path.join(tmpdir, "source.png")
            output_path = os.path.join(tmpdir, "output.png")

            image = Image.new("L", (20, 10))
            for x in range(20):
                for y in range(10):
                    image.putpixel((x, y), 0 if x < 10 else 255)
            image.save(source_path)

            apply_halftone(source_path, output_path, dot_spacing=10, style="classic")

            rendered = Image.open(output_path).convert("L")
            left_total = sum(rendered.getpixel((x, y)) for x in range(10) for y in range(10))
            right_total = sum(rendered.getpixel((x, y)) for x in range(10, 20) for y in range(10))

            self.assertLess(left_total, right_total)

    def test_halftone_rejects_non_positive_dot_spacing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source_path = os.path.join(tmpdir, "source.png")
            output_path = os.path.join(tmpdir, "output.png")
            Image.new("L", (10, 10), 0).save(source_path)

            with self.assertRaisesMessage(ValueError, "dot_spacing must be a positive integer"):
                apply_halftone(source_path, output_path, dot_spacing=0, style="classic")
