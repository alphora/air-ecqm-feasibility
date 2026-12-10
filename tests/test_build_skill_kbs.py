"""Tests for scripts/build_skill_kbs.py (cqf-skills knowledge-base builder)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest import mock

import helpers  # noqa: F401  (adds scripts/ to sys.path)
import build_skill_kbs as b

REF = "a6b3099869600092f627635b53745a4bf787afb4"

# Path handling per platform (CLAUDE_CONFIG_DIR / PYTHON conversion):
#
# | Platform          | Python interpreter            | PYTHON passed to bash          |
# | ----------------- | ----------------------------- | ------------------------------ |
# | macOS / Linux     | /home/u/.venv/bin/python      | unchanged                      |
# | Windows backslash | C:\Users\u\.venv\python.exe   | C:/Users/u/.venv/python.exe    |
# | Windows forward   | C:/Users/u/.venv/python.exe   | unchanged                      |


def make_skill_tree(cache: Path, version: str, built: bool = False) -> None:
    for skill in b.SKILLS:
        folder = cache / skill.plugin / version / "skills" / skill.name
        folder.mkdir(parents=True, exist_ok=True)
        if built:
            for marker in skill.built_markers:
                path = folder / marker
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")


class PinTests(unittest.TestCase):
    def test_read_pinned_ref(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "settings.json"
            p.write_text(
                json.dumps(
                    {"extraKnownMarketplaces": {"cqf-skills": {"source": {"ref": REF}}}}
                ),
                encoding="utf-8",
            )
            self.assertEqual(b.read_pinned_ref(p), REF)

    def test_read_pinned_ref_missing_or_bad(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "settings.json"
            self.assertIsNone(b.read_pinned_ref(p))
            p.write_text("not json", encoding="utf-8")
            self.assertIsNone(b.read_pinned_ref(p))
            p.write_text("{}", encoding="utf-8")
            self.assertIsNone(b.read_pinned_ref(p))

    def test_repo_settings_pin_is_a_commit(self):
        ref = b.read_pinned_ref()
        self.assertRegex(ref or "", r"^[0-9a-f]{40}$")

    def test_ref_matches(self):
        self.assertTrue(b.ref_matches("a6b309986960", REF))
        self.assertTrue(b.ref_matches(REF, REF))
        self.assertFalse(b.ref_matches("deadbeef0000", REF))
        self.assertFalse(b.ref_matches("a6b", REF))  # too short to trust


class CacheRootTests(unittest.TestCase):
    def test_default_under_home(self):
        root = b.plugin_cache_root(environ={}, home=Path("/home/u"))
        self.assertEqual(root, Path("/home/u/.claude/plugins/cache/cqf-skills"))

    def test_config_dir_override(self):
        root = b.plugin_cache_root(environ={"CLAUDE_CONFIG_DIR": "/cfg"}, home=Path("/home/u"))
        self.assertEqual(root, Path("/cfg/plugins/cache/cqf-skills"))

    def test_pure_path_forms(self):
        # The cache sub-path has the same shape under every home-folder style.
        for pure in (PurePosixPath("/h"), PureWindowsPath("C:\\Users\\u"), PureWindowsPath("C:/Users/u")):
            sub = pure / ".claude" / "plugins" / "cache" / "cqf-skills"
            self.assertEqual(sub.parts[-4:], (".claude", "plugins", "cache", "cqf-skills")[-4:])


class FindPluginTests(unittest.TestCase):
    def test_selects_version_matching_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache / "cql" / "000000000000").mkdir(parents=True)
            (cache / "cql" / "a6b309986960").mkdir(parents=True)
            (cache / "cql" / "ffffffffffff").mkdir(parents=True)
            self.assertEqual(b.find_plugin_dir("cql", REF, cache).name, "a6b309986960")

    def test_pin_mismatch_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache / "cql" / "000000000000").mkdir(parents=True)
            with self.assertRaises(b.SetupError) as ctx:
                b.find_plugin_dir("cql", REF, cache)
            self.assertIn("000000000000", str(ctx.exception))

    def test_not_installed_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(b.SetupError) as ctx:
                b.find_plugin_dir("fhir", REF, Path(tmp))
            self.assertIn("claude plugin install fhir@cqf-skills", str(ctx.exception))

    def test_no_pin_uses_a_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache / "cql" / "abc1234abcde").mkdir(parents=True)
            self.assertEqual(b.find_plugin_dir("cql", None, cache).name, "abc1234abcde")

    def test_skill_dir_and_is_built(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            make_skill_tree(cache, "a6b309986960")
            for skill in b.SKILLS:
                folder = b.skill_dir(skill, REF, cache)
                self.assertEqual(folder.name, skill.name)
                self.assertFalse(b.is_built(skill, folder))
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            make_skill_tree(cache, "a6b309986960", built=True)
            for skill in b.SKILLS:
                self.assertTrue(b.is_built(skill, b.skill_dir(skill, REF, cache)))

    def test_partially_built_is_not_built(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            make_skill_tree(cache, "a6b309986960", built=True)
            uscore = next(s for s in b.SKILLS if s.name == "uscore")
            folder = b.skill_dir(uscore, REF, cache)
            (folder / "resources/profiles/9.0.0/README.md").unlink()
            self.assertFalse(b.is_built(uscore, folder))

    def test_missing_skill_folder_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache / "fhir" / "a6b309986960").mkdir(parents=True)
            with self.assertRaises(b.SetupError):
                b.skill_dir(b.SKILLS[0], REF, cache)


class FindBashTests(unittest.TestCase):
    def test_posix_uses_path(self):
        self.assertEqual(b.find_bash("posix", which=lambda n: "/bin/bash"), "/bin/bash")

    def test_posix_missing(self):
        with self.assertRaises(b.SetupError):
            b.find_bash("posix", which=lambda n: None)

    def test_windows_prefers_program_files_git(self):
        gitbash = str(PureWindowsPath("C:\\Program Files", "Git", "bin", "bash.exe"))
        found = b.find_bash(
            "nt",
            which=lambda n: r"C:\Windows\System32\bash.exe" if n == "bash" else None,
            environ={"ProgramFiles": "C:\\Program Files"},
            exists=lambda p: p == gitbash,
        )
        self.assertEqual(found, gitbash)

    def test_windows_finds_git_via_git_exe(self):
        expected = str(PureWindowsPath("D:\\Tools\\Git\\cmd\\git.exe").parents[1] / "bin" / "bash.exe")
        found = b.find_bash(
            "nt",
            which=lambda n: "D:\\Tools\\Git\\cmd\\git.exe" if n == "git" else None,
            environ={},
            exists=lambda p: p == expected,
        )
        self.assertEqual(found, expected)

    def test_windows_rejects_wsl_launcher(self):
        for wsl in (r"C:\Windows\System32\bash.exe", "C:/Windows/system32/bash.exe"):
            with self.assertRaises(b.SetupError) as ctx:
                b.find_bash("nt", which=lambda n, w=wsl: w if n == "bash" else None,
                            environ={}, exists=lambda p: False)
            self.assertIn("docs/setup.md", str(ctx.exception))

    def test_windows_accepts_other_bash_on_path(self):
        found = b.find_bash("nt", which=lambda n: "C:/msys64/usr/bin/bash.exe" if n == "bash" else None,
                            environ={}, exists=lambda p: False)
        self.assertEqual(found, "C:/msys64/usr/bin/bash.exe")

    def test_windows_nothing_found(self):
        with self.assertRaises(b.SetupError):
            b.find_bash("nt", which=lambda n: None, environ={}, exists=lambda p: False)

    def test_wsl_detection_table(self):
        self.assertTrue(b._is_wsl_launcher(r"C:\Windows\System32\bash.exe"))
        self.assertTrue(b._is_wsl_launcher("C:/Windows/System32/bash.exe"))
        self.assertFalse(b._is_wsl_launcher(r"C:\Program Files\Git\bin\bash.exe"))
        self.assertFalse(b._is_wsl_launcher("/bin/bash"))


class EnvTests(unittest.TestCase):
    def test_python_and_utf8_set(self):
        env = b.build_env("/venv/bin/python", environ={"PATH": "/x", "PYTHON": "python3"}, os_name="posix")
        self.assertEqual(env["PYTHON"], "/venv/bin/python")
        self.assertEqual(env["PYTHONUTF8"], "1")
        self.assertEqual(env["PATH"], "/x")

    def test_default_python_is_current_interpreter(self):
        import sys

        env = b.build_env(environ={}, os_name="posix")
        self.assertEqual(env["PYTHON"], sys.executable)

    def test_python_path_per_platform(self):
        cases = [
            ("posix", "/home/u/.venv/bin/python", "/home/u/.venv/bin/python"),
            ("nt", "C:\\Users\\u\\.venv\\Scripts\\python.exe", "C:/Users/u/.venv/Scripts/python.exe"),
            ("nt", "C:/Users/u/.venv/Scripts/python.exe", "C:/Users/u/.venv/Scripts/python.exe"),
        ]
        for os_name, given, expected in cases:
            self.assertEqual(b.python_for_bash(given, os_name), expected)

    def test_converted_windows_path_is_a_valid_drive_path(self):
        out = b.python_for_bash("C:\\Users\\u\\py.exe", "nt")
        self.assertEqual(PureWindowsPath(out).drive, "C:")
        self.assertNotIn("\\", out)


class RunAndMainTests(unittest.TestCase):
    def run_main(self, argv, cache, ref=REF, bash="/bin/bash", runner=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(b, "read_pinned_ref", return_value=ref), \
                mock.patch.object(b, "plugin_cache_root", return_value=cache), \
                mock.patch.object(b, "find_bash", return_value=bash), \
                mock.patch.object(b, "run_skill_script", side_effect=runner or (lambda *a: 0)) as run:
            code = b.main(argv)
        return code, out.getvalue(), err.getvalue(), run

    def test_run_skill_script_uses_skill_folder_and_env(self):
        skill = b.SKILLS[0]
        with mock.patch.object(b.subprocess, "run") as run:
            run.return_value.returncode = 0
            code = b.run_skill_script("/bin/bash", skill, Path("/s"), {"PYTHON": "p"})
        self.assertEqual(code, 0)
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["/bin/bash", "scripts/build-kb.sh"])
        self.assertEqual(kwargs["cwd"], Path("/s"))
        self.assertEqual(kwargs["env"], {"PYTHON": "p"})

    def test_check_all_built_exit_0(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill_tree(Path(tmp), "a6b309986960", built=True)
            code, out, _, run = self.run_main(["--check"], Path(tmp))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("  built\n"), 4)
        run.assert_not_called()

    def test_check_missing_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill_tree(Path(tmp), "a6b309986960", built=False)
            code, out, _, run = self.run_main(["--check"], Path(tmp))
        self.assertEqual(code, 1)
        self.assertIn("MISSING", out)
        run.assert_not_called()

    def test_check_plugin_not_installed_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _, _ = self.run_main(["--check"], Path(tmp))
        self.assertEqual(code, 1)
        self.assertIn("not installed", out)

    def test_build_skips_built(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill_tree(Path(tmp), "a6b309986960", built=True)
            code, out, _, run = self.run_main([], Path(tmp))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("[skip]"), 4)
        run.assert_not_called()

    def test_force_rebuilds(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill_tree(Path(tmp), "a6b309986960", built=True)
            code, out, _, run = self.run_main(["--force"], Path(tmp))
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 4)

    def test_build_runs_only_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            make_skill_tree(cache, "a6b309986960", built=True)
            marker = cache / "cql/a6b309986960/skills/cql-ig" / b.SKILLS[3].built_markers[0]
            marker.unlink()

            def runner(bash, skill, folder, env):
                marker.write_text("x", encoding="utf-8")
                return 0

            code, out, _, run = self.run_main([], cache, runner=runner)
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args[0][1].name, "cql-ig")

    def test_failed_script_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill_tree(Path(tmp), "a6b309986960", built=False)
            code, _, err, _ = self.run_main([], Path(tmp), runner=lambda *a: 3)
        self.assertEqual(code, 1)
        self.assertIn("FAILED", err)

    def test_missing_plugin_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err, _ = self.run_main([], Path(tmp))
        self.assertEqual(code, 2)
        self.assertIn("claude plugin install", err)

    def test_missing_bash_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill_tree(Path(tmp), "a6b309986960")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                    mock.patch.object(b, "read_pinned_ref", return_value=REF), \
                    mock.patch.object(b, "plugin_cache_root", return_value=Path(tmp)), \
                    mock.patch.object(b, "find_bash", side_effect=b.SetupError("no bash")):
                code = b.main([])
        self.assertEqual(code, 2)
        self.assertIn("no bash", err.getvalue())


class SkillTableTests(unittest.TestCase):
    def test_skills_cover_expected(self):
        self.assertEqual([s.name for s in b.SKILLS], ["usqualitycore", "uscore", "cql", "cql-ig"])
        for s in b.SKILLS:
            self.assertTrue(s.script.endswith(".sh"))
            self.assertTrue(s.built_markers)


if __name__ == "__main__":
    unittest.main()
