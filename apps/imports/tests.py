import csv
import io
import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.catalog.models import Direction
from apps.questions.models import Question

from .models import ImportJob
from .services import (
    TEMPLATE_HEADERS,
    ImportValidationError,
    apply_import,
    build_template_workbook,
    export_topic_workbook,
    parse_import_file,
)

User = get_user_model()

HEADERS = [
    "Направление",
    "Предмет",
    "Раздел",
    "Тип",
    "Вопрос",
    "Код",
    "Пояснение",
] + [f"Вариант {index}" for index in range(1, 11)] + [
    "Правильные",
    "Теги",
    "Изображение",
]

ROW = [
    "Направление А",
    "Предмет Б",
    "Раздел В",
    "single",
    "Сколько будет 2+2?",
    "",
    "Четыре",
    "3",
    "4",
    "5",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "2",
    "математика, базовое",
    "",
]


def make_csv(rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HEADERS)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


class ImportServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("admin", password="pass12345")

    def _write_csv(self, rows, name="import.csv"):
        directory = Path(tempfile.mkdtemp())
        path = directory / name
        path.write_bytes(make_csv(rows))
        self.addCleanup(shutil.rmtree, directory, True)
        return path

    def test_template_has_expected_headers(self):
        workbook = build_template_workbook()
        sheet = workbook.active
        headers = [cell.value for cell in sheet[1]]
        self.assertEqual(headers, TEMPLATE_HEADERS)
        self.assertGreaterEqual(sheet.max_row, 2)

    def test_parse_valid_file(self):
        path = self._write_csv([ROW])
        rows, errors = parse_import_file(path, "import.csv")
        self.assertEqual(errors, [])
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["direction"], "Направление А")
        self.assertEqual(row["answer_type"], Question.AnswerType.SINGLE)
        self.assertEqual(row["correct_indices"], [2])
        self.assertEqual(row["tags"], ["математика", "базовое"])

    def test_parse_reports_row_errors(self):
        bad_type = list(ROW)
        bad_type[3] = "unknown"
        no_correct = list(ROW)
        no_correct[17] = ""
        too_many_correct = list(ROW)
        too_many_correct[17] = "1,2"
        path = self._write_csv([ROW, bad_type, no_correct, too_many_correct])
        rows, errors = parse_import_file(path, "import.csv")
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(errors), 3)
        self.assertEqual({error["row"] for error in errors}, {3, 4, 5})

    def test_parse_rejects_missing_headers(self):
        directory = Path(tempfile.mkdtemp())
        path = directory / "bad.csv"
        path.write_text("Направление,Предмет\nA,B\n", encoding="utf-8")
        self.addCleanup(shutil.rmtree, directory, True)
        with self.assertRaises(ImportValidationError):
            parse_import_file(path, "bad.csv")

    def test_apply_import_creates_catalog_and_questions(self):
        path = self._write_csv([ROW])
        rows, errors = parse_import_file(path, "import.csv")
        result = apply_import(rows, self.user)

        self.assertEqual(result["questions"], 1)
        self.assertEqual(result["directions"], 1)
        self.assertEqual(result["subjects"], 1)
        self.assertEqual(result["topics"], 1)
        question = Question.objects.get(text="Сколько будет 2+2?")
        self.assertEqual(question.options.count(), 3)
        self.assertEqual(question.options.get(is_correct=True).text, "4")
        self.assertEqual(question.revisions.count(), 1)
        self.assertEqual(
            list(question.tags.values_list("name", flat=True)),
            ["базовое", "математика"],
        )
        self.assertEqual(Direction.objects.count(), 1)

    def test_import_is_idempotent_for_catalog_and_duplicates_questions(self):
        path = self._write_csv([ROW])
        rows, _ = parse_import_file(path, "import.csv")
        apply_import(rows, self.user)
        result = apply_import(rows, self.user)
        self.assertEqual(result["directions"], 0)
        self.assertEqual(result["subjects"], 0)
        self.assertEqual(result["topics"], 0)
        self.assertEqual(Question.objects.count(), 2)

    def test_import_assigns_image_name(self):
        row = list(ROW)
        row[19] = "questions/picture.png"
        path = self._write_csv([row])
        rows, errors = parse_import_file(path, "import.csv")
        self.assertEqual(errors, [])
        apply_import(rows, self.user)
        question = Question.objects.get(text="Сколько будет 2+2?")
        self.assertEqual(question.image.name, "questions/picture.png")

    def test_import_rejects_unsafe_image_path(self):
        row = list(ROW)
        row[19] = "../../etc/passwd"
        path = self._write_csv([row])
        rows, errors = parse_import_file(path, "import.csv")
        self.assertEqual(rows, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("Изображение", errors[0]["errors"][0])

    def test_export_workbook(self):
        path = self._write_csv([ROW])
        rows, _ = parse_import_file(path, "import.csv")
        apply_import(rows, self.user)
        topic = Direction.objects.get().subjects.get().topics.get()
        workbook = export_topic_workbook(topic)
        sheet = workbook.active
        headers = [cell.value for cell in sheet[1]]
        self.assertIn("Правильные", headers)
        self.assertEqual(sheet.max_row, 2)
        values = [cell.value for cell in sheet[2]]
        self.assertEqual(values[headers.index("Вопрос")], "Сколько будет 2+2?")
        self.assertEqual(values[headers.index("Правильные")], "2")

    def test_export_keeps_formula_like_text_literal(self):
        row = list(ROW)
        row[4] = "=1+1"
        path = self._write_csv([row])
        rows, _ = parse_import_file(path, "import.csv")
        apply_import(rows, self.user)
        topic = Direction.objects.get().subjects.get().topics.get()
        sheet = export_topic_workbook(topic).active
        headers = [cell.value for cell in sheet[1]]
        cell = sheet.cell(row=2, column=headers.index("Вопрос") + 1)
        self.assertEqual(cell.value, "=1+1")
        self.assertEqual(cell.data_type, "s")


class ImportViewsTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            "admin",
            password="pass12345",
            is_staff=True,
        )
        self.media_root = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media_root, True)

    def _upload(self, content):
        self.client.force_login(self.staff)
        upload = SimpleUploadedFile(
            "questions.csv",
            content,
            content_type="text/csv",
        )
        return self.client.post(reverse("import_upload"), {"file": upload})

    def test_upload_valid_file_preview_and_apply(self):
        response = self._upload(make_csv([ROW]))
        self.assertEqual(response.status_code, 302)
        job = ImportJob.objects.get()
        self.assertEqual(job.errors, [])
        self.assertEqual(response.url, reverse("import_preview", args=[job.pk]))

        self.assertEqual(
            self.client.get(reverse("import_preview", args=[job.pk])).status_code,
            200,
        )
        response = self.client.post(reverse("import_apply", args=[job.pk]))
        self.assertEqual(response.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.status, ImportJob.Status.APPLIED)
        self.assertEqual(job.result["questions"], 1)
        self.assertEqual(
            self.client.get(reverse("import_result", args=[job.pk])).status_code,
            200,
        )
        self.client.get(reverse("import_template"))

    def test_upload_invalid_file_blocks_apply(self):
        bad = list(ROW)
        bad[4] = ""
        response = self._upload(make_csv([bad]))
        self.assertEqual(response.status_code, 302)
        job = ImportJob.objects.get()
        self.assertTrue(job.errors)

        response = self.client.post(reverse("import_apply", args=[job.pk]))
        self.assertEqual(response.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.status, ImportJob.Status.PENDING)
        self.assertEqual(Question.objects.count(), 0)

    def test_non_staff_cannot_upload(self):
        user = User.objects.create_user("user", password="pass12345")
        self.client.force_login(user)
        response = self.client.get(reverse("import_upload"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)


class ImportAdminTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            "admin",
            password="pass12345",
            is_staff=True,
        )
        self.media_root = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media_root, True)

    def _upload(self, content):
        self.client.force_login(self.staff)
        upload = SimpleUploadedFile(
            "questions.csv",
            content,
            content_type="text/csv",
        )
        return self.client.post(
            reverse("admin:imports_importjob_upload"), {"file": upload}
        )

    def test_changelist_shows_upload_entry_points(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:imports_importjob_changelist"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("admin:imports_importjob_upload"))
        self.assertContains(response, reverse("admin:imports_importjob_template"))

    def test_admin_upload_preview_apply_and_result(self):
        response = self._upload(make_csv([ROW]))
        self.assertEqual(response.status_code, 302)
        job = ImportJob.objects.get()
        self.assertEqual(job.errors, [])
        self.assertEqual(
            response.url, reverse("admin:imports_importjob_preview", args=[job.pk])
        )

        response = self.client.get(
            reverse("admin:imports_importjob_preview", args=[job.pk])
        )
        self.assertContains(response, "Подтвердить импорт")

        response = self.client.post(
            reverse("admin:imports_importjob_apply", args=[job.pk])
        )
        self.assertEqual(response.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.status, ImportJob.Status.APPLIED)
        self.assertEqual(job.result["questions"], 1)
        self.assertEqual(Question.objects.count(), 1)

        response = self.client.get(
            reverse("admin:imports_importjob_result", args=[job.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Вопросов")

    def test_admin_apply_blocked_when_file_has_errors(self):
        bad = list(ROW)
        bad[4] = ""
        response = self._upload(make_csv([bad]))
        self.assertEqual(response.status_code, 302)
        job = ImportJob.objects.get()
        self.assertTrue(job.errors)

        response = self.client.get(
            reverse("admin:imports_importjob_preview", args=[job.pk])
        )
        self.assertNotContains(response, "Подтвердить импорт")

        response = self.client.post(
            reverse("admin:imports_importjob_apply", args=[job.pk])
        )
        job.refresh_from_db()
        self.assertEqual(job.status, ImportJob.Status.PENDING)
        self.assertEqual(Question.objects.count(), 0)

    def test_admin_template_download(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:imports_importjob_template"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def test_admin_non_staff_redirected_to_login(self):
        user = User.objects.create_user("user", password="pass12345")
        self.client.force_login(user)
        response = self.client.get(reverse("admin:imports_importjob_changelist"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)
