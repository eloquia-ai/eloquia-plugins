import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins/eloquia/skills/add-sessions/scripts"))
from check_files import check, report  # noqa: E402

CUE = "1\n00:00:01.000 --> 00:00:04.000\nAda: Hello there, this is a line of talk.\n\n"


class CheckFilesTest(unittest.TestCase):
    def write(self, name, data):
        path = pathlib.Path(self.dir.name) / name
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return check(path)

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_vtt_with_a_date_in_its_name(self):
        r = self.write("2026-12-01_Acme_intro.vtt", "WEBVTT\n\n" + CUE * 40)
        self.assertEqual((r["ok"], r["format"], r["date"], r["title"]), (True, "WebVTT", "2026-12-01", "Acme intro"))
        self.assertTrue(r["reference"].startswith("sha256:"))

    def test_vtt_without_a_vtt_suffix_still_counts_when_named(self):
        r = self.write("call", "WEBVTT\n\n" + CUE * 40)
        self.assertEqual((r["ok"], r["format"]), (True, "WebVTT"))

    def test_problems_are_named(self):
        self.assertIn("not a text", self.write("a.mp3", b"\xff\xfb\x90\x00")["problem"])
        self.assertIn("not a WebVTT", self.write("notes.txt", "Just some notes.")["problem"])
        self.assertIn("64 KB", self.write("long.vtt", "WEBVTT\n\n" + CUE * 1000)["problem"])

    def test_short_file_and_unknown_date(self):
        r = self.write("call.vtt", "WEBVTT\n\n" + CUE)
        self.assertIn("too short", r["note"])
        self.assertIn("last changed", r["date_from"])

    def test_folder_lists_transcripts_and_skips_other_files_unread(self):
        folder = pathlib.Path(self.dir.name)
        (folder / "call.vtt").write_text("WEBVTT\n\n" + CUE * 40)
        (folder / "scan.pdf").write_bytes(b"\xff\xfb\x90\x00")
        rows = {row["file"]: row for row in report([str(folder)])}
        self.assertTrue(rows["call.vtt"]["ok"])
        self.assertEqual(rows["scan.pdf"]["problem"], "not a WebVTT or Teams transcript")
        self.assertNotIn("bytes", rows["scan.pdf"])

    def test_folder_does_not_follow_a_symlink_outside(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        target = pathlib.Path(outside.name) / "secret.vtt"
        target.write_text("WEBVTT\n\n" + CUE * 40)
        folder = pathlib.Path(self.dir.name)
        (folder / "call.vtt").symlink_to(target)
        rows = report([str(folder)])
        self.assertEqual(rows[0]["problem"], "outside the folder")
        self.assertFalse(rows[0]["ok"])

    def test_a_named_symlink_can_still_be_checked(self):
        target = pathlib.Path(self.dir.name) / "real.vtt"
        target.write_text("WEBVTT\n\n" + CUE * 40)
        link = pathlib.Path(self.dir.name) / "alias.vtt"
        link.symlink_to(target)
        r = check(link)
        self.assertTrue(r["ok"])


if __name__ == "__main__":
    unittest.main()
