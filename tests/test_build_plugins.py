import copy
import importlib.util
import json
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock


MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "tools" / "build_plugins.py"


def load_module():
    spec = importlib.util.spec_from_file_location("build_plugins", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class BuildPluginsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One full build for the tests that only read it. A build writes several
        # hundred files. Tests that change the output make their own.
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.built_root = pathlib.Path(tmp.name)
        load_module().build_all(cls.built_root)

    def setUp(self):
        self.module = load_module()

    def minimal_manifest(self, shared_copy):
        return {
            "repository": {
                "homepage": "https://example.test",
                "repository": "https://example.test/repo",
                "license": "Apache-2.0",
                "author": {"name": "Test", "url": "https://example.test"},
            },
            "skills": [],
            "shared_copy": shared_copy,
            "plugins": [
                {
                    "name": "test-plugin",
                    "runtime": "opencode",
                    "manifest_path": "package.json",
                    "description": "Test plugin",
                    "keywords": [],
                    "runtime_docs": [],
                }
            ],
        }

    def test_build_creates_expected_runtime_manifests(self):
        root = self.built_root

        self.assertTrue((root / "plugins" / "vgc-coach-codex" / ".codex-plugin" / "plugin.json").exists())
        self.assertTrue((root / "plugins" / "vgc-coach-claude" / ".claude-plugin" / "plugin.json").exists())
        self.assertTrue((root / "plugins" / "vgc-coach-opencode" / "package.json").exists())
        self.assertTrue((root / ".agents" / "plugins" / "marketplace.json").exists())
        self.assertTrue((root / ".claude-plugin" / "marketplace.json").exists())
        self.assertTrue((root / "package.json").exists())

    def test_build_aligns_site_package_version(self):
        generated = json.loads((self.built_root / "site" / "package.json").read_text())

        self.assertEqual(generated["version"], self.module.load_version())

    def test_shipped_versions_are_newer_than_the_regulation_m_c_release(self):
        # Installed plugins update only when the version changes, and 0.3.0
        # shipped the Regulation M-C package.
        root = self.module.ROOT
        read = lambda path: json.loads((root / path).read_text())
        marketplace = read(".claude-plugin/marketplace.json")
        versions = {
            "VERSION": (root / "VERSION").read_text().strip(),
            "Claude marketplace": marketplace["metadata"]["version"],
            **{f"marketplace entry {p['name']}": p["version"] for p in marketplace["plugins"]},
            "package.json": read("package.json")["version"],
            **{
                plugin["name"]: read(f"plugins/{plugin['name']}/{plugin['manifest_path']}")["version"]
                for plugin in self.module.load_manifest()["plugins"]
            },
        }
        for name, version in versions.items():
            with self.subTest(name):
                self.assertGreater(tuple(map(int, version.split("."))), (0, 3, 0))
                self.assertEqual(version, versions["VERSION"])

    def test_update_from_0_3_0_installs_the_current_legality_note(self):
        # Claude Code keeps one installed copy for each version, and an update
        # copies the package only when that version is not installed yet.
        root = self.module.ROOT
        package = root / "plugins/vgc-coach-claude"
        references = "docs/skills/shared/references"
        cache = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        released = cache / "0.3.0" / references
        released.mkdir(parents=True)
        for regulation in ("m-a", "m-c"):  # the notes that v0.3.0 shipped
            (released / f"champions-reg-{regulation}-legality.md").write_text("0.3.0\n")

        version = json.loads((package / ".claude-plugin/plugin.json").read_text())["version"]
        installed = cache / version
        if not installed.exists():
            shutil.copytree(package, installed)

        snapshots = [
            json.loads(path.read_text()) for path in (root / "data/snapshots").glob("*.json")
        ]
        (current,) = [s for s in snapshots if s["temporal_status"] == "current"]
        name = current["format"]["regulation_id"].replace("regulation-", "champions-reg-")
        note = f"{references}/{name}-legality.md"
        self.assertIn(note, [str(p.relative_to(installed)) for p in installed.rglob("*.md")])
        self.assertEqual((installed / note).read_text(), (root / note).read_text())
        self.assertFalse((installed / references / "champions-reg-m-c-legality.md").exists())

    def test_first_release_notes_entry_names_a_regulation_with_its_window(self):
        # The entry can trail the current snapshot: a regulation transition
        # merges before the version bump that releases it.
        root = self.module.ROOT
        entry = (root / "RELEASE_NOTES.md").read_text().split("\n## ")[1]
        version, date = entry.splitlines()[0].split(" - ")
        self.assertEqual(version, self.module.load_version())
        self.assertGreater(date, "2026-12-23")

        stated = re.search(
            r"Regulation (M-[A-Z]) \((\S+ \S+) UTC through (\S+ \S+) UTC\)", entry
        )
        self.assertIsNotNone(stated)
        regulation, start, end = stated.groups()
        (snapshot,) = (root / "data/snapshots").glob(f"champions-reg-{regulation.lower()}-*.json")
        window = json.loads(snapshot.read_text())["format"]["active_window"]
        self.assertEqual(f"{start.replace(' ', 'T')}:00Z", window["start"])
        self.assertEqual(f"{end.replace(' ', 'T')}:00Z", window["end"])
        self.assertGreaterEqual(start, "2026-12-02 02:00")  # Regulation M-D or later

    def test_build_copies_docs_and_tools_into_plugin(self):
        root = self.built_root

        plugin_root = root / "plugins" / "vgc-coach-opencode"
        self.assertTrue((plugin_root / "docs" / "skills" / "vgc-team-builder" / "references" / "build-principles.md").exists())
        self.assertTrue((plugin_root / "docs" / "skills" / "shared" / "references" / "live-source-registry.yaml").exists())
        self.assertTrue((plugin_root / "docs" / "skills" / "shared" / "references" / "live-source-map.md").exists())
        self.assertTrue((plugin_root / "tools" / "browser_damage_calc.py").exists())
        self.assertTrue((plugin_root / "tools" / "ingest_battle_state.py").exists())
        self.assertTrue((plugin_root / "data" / "schemas" / "battle-state-v1.schema.json").exists())
        self.assertTrue((plugin_root / "data" / "fixtures" / "battle-state-v1.example.json").exists())
        self.assertTrue((plugin_root / "skills" / "vgc-team-builder" / "agents" / "openai.yaml").exists())

    def test_drift_check_reports_a_replaced_file_and_an_extra_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            expected, actual = pathlib.Path(tmp, "expected"), pathlib.Path(tmp, "actual")
            expected.mkdir()
            (expected / "SKILL.md").write_text("skill")
            (actual / "SKILL.md").mkdir(parents=True)
            (actual / "tags").mkdir()

            self.assertEqual(
                sorted(self.module.compare_directories(expected, actual)),
                [
                    f"Not the same kind of file: {actual / 'SKILL.md'}",
                    f"Unexpected in repo: {actual / 'tags'}",
                ],
            )

    def test_validation_rejects_workspace_only_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            plugin_root = root / "plugins" / "vgc-coach-codex"
            plugin_root.mkdir(parents=True, exist_ok=True)
            bad_file = plugin_root / "README.md"
            bad_file.write_text("See .agents/skills/foo for source")

            issues = self.module.validate_generated_outputs(root)

            self.assertEqual(len(issues), 1)
            self.assertIn(".agents/skills/", issues[0])

    def load_installer(self):
        installer_path = pathlib.Path(__file__).resolve().parents[1] / "tools" / "install_codex_plugin.py"
        spec = importlib.util.spec_from_file_location("install_codex_plugin", installer_path)
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        installer.SOURCE_PLUGIN = self.built_root / "plugins" / "vgc-coach-codex"
        return installer

    def test_codex_installer_copies_plugin_and_marketplace(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)

            destination, _marketplace_name = self.load_installer().install_plugin(home)

            self.assertTrue((destination / ".codex-plugin" / "plugin.json").exists())
            marketplace = home / ".agents" / "plugins" / "marketplace.json"
            self.assertTrue(marketplace.exists())
            self.assertIn("./plugins/vgc-coach-codex", marketplace.read_text())

    def test_codex_installer_keeps_the_rest_of_an_existing_marketplace(self):
        installer = self.load_installer()
        other = {"name": "other-tool", "source": {"source": "local", "path": "./plugins/other"}}
        stale = {"name": "vgc-coach-codex", "category": "Old"}
        existing = {"name": "mine", "owner": {"name": "me"}, "plugins": [stale, other]}
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            marketplace = home / ".agents" / "plugins" / "marketplace.json"
            marketplace.parent.mkdir(parents=True)

            marketplace.write_text(json.dumps(existing))
            with mock.patch("sys.stdout") as stdout:
                self.assertEqual(installer.main(["--home", str(home)]), 0)
            written = json.loads(marketplace.read_text())
            self.assertEqual((written["name"], written["owner"]), ("mine", {"name": "me"}))
            self.assertEqual(written["plugins"][0], other)
            self.assertEqual([p["name"] for p in written["plugins"]], ["other-tool", "vgc-coach-codex"])
            self.assertEqual(written["plugins"][1]["category"], "Productivity")
            printed = "".join(call.args[0] for call in stdout.write.call_args_list)
            self.assertIn("codex plugin add vgc-coach-codex@mine", printed)

            for unreadable in ("{", "[]", '{"name": "mine", "plugins": {}}'):
                with self.subTest(unreadable), mock.patch("sys.stderr"):
                    marketplace.write_text(unreadable)
                    self.assertEqual(installer.main(["--home", str(home)]), 1)
                    self.assertEqual(marketplace.read_text(), unreadable)

    def test_runtime_docs_reference_packaged_installs(self):
        repo_root = pathlib.Path(__file__).resolve().parents[1]
        codex_doc = (repo_root / "docs" / "runtime" / "codex.md").read_text()
        claude_doc = (repo_root / "docs" / "runtime" / "claude-code.md").read_text()
        opencode_doc = (repo_root / "docs" / "runtime" / "opencode.md").read_text()

        self.assertIn("python3 tools/install_codex_plugin.py", codex_doc)
        self.assertIn("codex plugin add vgc-coach-codex@vgc-coach", codex_doc)
        self.assertIn("claude plugin install vgc-coach-claude@vgc-coach", claude_doc)
        self.assertIn("vgc-coach-opencode@git+https://github.com/NoahJenkins/vgc-coach.git", opencode_doc)

    def test_manifest_rejects_every_path_bearing_field_before_build_reads_sources(self):
        cases = [
            (("skills", 0, "name"), "../escape"),
            (("shared_copy", "files", 0), "../escape"),
            (("shared_copy", "directories", 0), "../escape"),
            (("shared_copy", "tools", 0), "../escape"),
            (("plugins", 0, "name"), "../escape"),
            (("plugins", 0, "manifest_path"), "../escape"),
            (("plugins", 0, "runtime_docs", 0), "../escape"),
        ]
        original = self.module.load_manifest()

        for field_path, bad_value in cases:
            with self.subTest(field_path=field_path):
                manifest = copy.deepcopy(original)
                target = manifest
                for component in field_path[:-1]:
                    target = target[component]
                target[field_path[-1]] = bad_value

                with tempfile.TemporaryDirectory() as tmp:
                    build_root = pathlib.Path(tmp) / "build"
                    with mock.patch.object(
                        self.module, "load_manifest", return_value=manifest
                    ), mock.patch.object(self.module, "load_version") as load_version:
                        with self.assertRaisesRegex(ValueError, "repository-relative POSIX path"):
                            self.module.build_all(build_root)
                        load_version.assert_not_called()
                    self.assertFalse(build_root.exists())

    def test_manifest_rejects_non_normalized_or_unsafe_posix_paths(self):
        invalid_paths = [
            "",
            ".",
            "/absolute",
            "double//component",
            "dot/./component",
            "parent/../component",
            "windows\\component",
            "control/\x01component",
            "control/\u0085component",
        ]
        original = self.module.load_manifest()

        for bad_path in invalid_paths:
            with self.subTest(path=repr(bad_path)):
                manifest = copy.deepcopy(original)
                manifest["plugins"][0]["name"] = bad_path
                with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
                    self.module, "load_manifest", return_value=manifest
                ), mock.patch.object(
                    self.module, "load_version", return_value="test"
                ) as load_version:
                    with self.assertRaisesRegex(ValueError, "repository-relative POSIX path"):
                        self.module.build_all(pathlib.Path(tmp) / "build")
                    load_version.assert_not_called()

    def test_destination_symlink_escape_is_rejected_before_recursive_delete(self):
        manifest = copy.deepcopy(self.module.load_manifest())
        manifest["plugins"] = [manifest["plugins"][2]]

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            self.module, "load_manifest", return_value=manifest
        ):
            disposable_root = pathlib.Path(tmp)
            build_root = disposable_root / "build"
            outside_root = disposable_root / "outside"
            escaped_plugin = outside_root / "vgc-coach-opencode"
            escaped_plugin.mkdir(parents=True)
            sentinel = escaped_plugin / "sentinel.txt"
            sentinel.write_bytes(b"must survive")
            build_root.mkdir()
            (build_root / "plugins").symlink_to(outside_root, target_is_directory=True)

            with self.assertRaisesRegex(ValueError, "outside intended root"):
                self.module.build_all(build_root)

            self.assertEqual(sentinel.read_bytes(), b"must survive")

    def test_in_root_plugin_ancestor_symlink_is_rejected_before_recursive_delete(self):
        manifest = copy.deepcopy(self.module.load_manifest())
        manifest["plugins"] = [manifest["plugins"][2]]

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            self.module, "load_manifest", return_value=manifest
        ):
            build_root = pathlib.Path(tmp) / "build"
            redirected_root = build_root / "redirected"
            redirected_plugin = redirected_root / "vgc-coach-opencode"
            redirected_plugin.mkdir(parents=True)
            sentinel = redirected_plugin / "sentinel.txt"
            sentinel.write_bytes(b"unrelated data")
            (build_root / "plugins").symlink_to(
                redirected_root,
                target_is_directory=True,
            )

            with self.assertRaisesRegex(ValueError, "Destination symlink not allowed"):
                self.module.build_all(build_root)

            self.assertEqual(sentinel.read_bytes(), b"unrelated data")

    def test_canonical_file_symlink_is_rejected_without_reading_target(self):
        manifest = self.minimal_manifest(
            {"files": ["linked.txt"], "directories": [], "tools": []}
        )

        with tempfile.TemporaryDirectory() as tmp:
            disposable_root = pathlib.Path(tmp)
            source_root = disposable_root / "source"
            source_root.mkdir()
            outside = disposable_root / "outside.txt"
            outside.write_text("outside canonical source")
            linked_source = source_root / "linked.txt"
            linked_source.symlink_to(outside)
            with mock.patch.object(self.module, "ROOT", source_root), mock.patch.object(
                self.module, "load_manifest", return_value=manifest
            ), mock.patch.object(
                self.module, "load_version", return_value="test"
            ) as load_version:
                with self.assertRaisesRegex(ValueError, "Source symlink not allowed"):
                    self.module.build_all(disposable_root / "build")
                load_version.assert_not_called()

            self.assertFalse((disposable_root / "build").exists())

    def test_canonical_directory_symlink_is_rejected_without_walking_target(self):
        manifest = self.minimal_manifest(
            {"files": [], "directories": ["linked-dir"], "tools": []}
        )

        with tempfile.TemporaryDirectory() as tmp:
            disposable_root = pathlib.Path(tmp)
            source_root = disposable_root / "source"
            source_root.mkdir()
            outside_dir = disposable_root / "outside"
            outside_dir.mkdir()
            (source_root / "linked-dir").symlink_to(outside_dir, target_is_directory=True)
            with mock.patch.object(self.module, "ROOT", source_root), mock.patch.object(
                self.module, "load_manifest", return_value=manifest
            ), mock.patch.object(
                self.module, "load_version", return_value="test"
            ) as load_version:
                with self.assertRaisesRegex(ValueError, "Source symlink not allowed"):
                    self.module.build_all(disposable_root / "build")
                load_version.assert_not_called()

            self.assertFalse((disposable_root / "build").exists())


if __name__ == "__main__":
    unittest.main()
