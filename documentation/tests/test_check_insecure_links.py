import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


DOCS_DIR = Path(__file__).resolve().parents[1]


class CheckInsecureLinksTests(unittest.TestCase):
    def _build_doc(
        self,
        markdown_content: str,
        *,
        extra_conf: str = "",
        warning_is_error: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            srcdir = tmp / "src"
            outdir = tmp / "out"
            srcdir.mkdir()

            ext_dir = (DOCS_DIR / "_ext").as_posix()
            (srcdir / "conf.py").write_text(
                f"""
import sys
sys.path.insert(0, {ext_dir!r})
extensions = ["myst_parser", "check_insecure_links"]
myst_enable_extensions = ["linkify"]
{extra_conf}
""",
                encoding="utf-8",
            )
            (srcdir / "index.md").write_text(markdown_content, encoding="utf-8")

            cmd = [sys.executable, "-m", "sphinx", "-b", "html"]
            if warning_is_error:
                cmd.append("-W")
            cmd.extend([str(srcdir), str(outdir)])
            return subprocess.run(cmd, capture_output=True, text=True, check=False)

    def test_warns_on_insecure_http_links_and_fails_with_w_flag(self):
        md = "# Test\n\nSee [Openverse](http://api.openverse.org/v1/sources) and <http://example.org/ok>.\n"
        res = self._build_doc(md)
        self.assertEqual(res.returncode, 0)
        self.assertIn("http://api.openverse.org/v1/sources", res.stderr)
        self.assertNotIn("http://example.org/ok", res.stderr)

        res_strict = self._build_doc(md, warning_is_error=True)
        self.assertNotEqual(res_strict.returncode, 0)

    def test_allows_https_local_and_code_blocks(self):
        res = self._build_doc(
            "# Test\n\n"
            "Secure: [Openverse](https://api.openverse.org/v1/sources)\n\n"
            "Local: [Dev](http://localhost:8443) <http://127.0.0.1:50230> <http://0.0.0.0:50288>\n\n"
            "Inline code: `http://api.openverse.org/v1/sources`\n\n"
            "```bash\ncurl http://api.openverse.org/v1/sources\n```\n",
            warning_is_error=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)

    def test_respects_custom_allowed_hosts(self):
        res = self._build_doc(
            "# Test\n\n[Internal](http://internal-service.local/health)\n",
            extra_conf='insecure_links_allowed_hosts = ("internal-service.local",)\n',
            warning_is_error=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)


if __name__ == "__main__":
    unittest.main()
