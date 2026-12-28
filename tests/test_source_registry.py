import importlib.util
import pathlib
import sys
import unittest
import copy


REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "tools" / "render_source_registry_docs.py"
REGISTRY_PATH = REPO_ROOT / "docs" / "skills" / "shared" / "references" / "live-source-registry.yaml"
LEGACY_MAP_PATH = REPO_ROOT / "docs" / "skills" / "vgc-meta-research" / "references" / "current-source-map.md"


def load_module():
    spec = importlib.util.spec_from_file_location("render_source_registry_docs", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class SourceRegistryTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()

    def test_registry_keeps_pikalytics_supporting_and_the_regulation_official(self):
        by_role = {
            entry["role"]: entry for entry in self.module.load_registry(REGISTRY_PATH)["sources"]
        }

        self.assertFalse(by_role["supporting_sets"]["required_for_minimum_stack"])
        self.assertIn("set_tendencies", by_role["supporting_sets"]["allowed_claim_types"])
        self.assertIn("legality", by_role["official_regulation"]["allowed_claim_types"])

    def test_registry_rejects_missing_required_evidence_fields(self):
        payload = copy.deepcopy(self.module.load_registry(REGISTRY_PATH))
        del payload["sources"][0]["required_evidence_fields"]

        with self.assertRaisesRegex(ValueError, "required_evidence_fields"):
            self.module.validate_registry(payload)

    def test_official_regulation_requires_regulation_id(self):
        payload = copy.deepcopy(self.module.load_registry(REGISTRY_PATH))
        del payload["sources"][0]["regulation_id"]

        with self.assertRaisesRegex(ValueError, "regulation_id"):
            self.module.validate_registry(payload)

    def test_registry_rejects_missing_minimum_stack_url(self):
        payload = copy.deepcopy(self.module.load_registry(REGISTRY_PATH))
        payload["sources"][0]["canonical_url"] = ""

        with self.assertRaisesRegex(ValueError, "canonical_url"):
            self.module.validate_registry(payload)

    def test_registry_rejects_current_meta_source_without_freshness(self):
        payload = copy.deepcopy(self.module.load_registry(REGISTRY_PATH))
        del payload["sources"][2]["freshness"]

        with self.assertRaisesRegex(ValueError, "freshness"):
            self.module.validate_registry(payload)

    def test_rendered_map_shows_every_source_with_its_limits(self):
        # The validation step checks that the committed map is this output.
        registry = self.module.load_registry(REGISTRY_PATH)
        rendered = self.module.render_markdown(registry)

        self.assertIn("## Recommended Minimum Live Stack", rendered)
        for source in registry["sources"]:
            with self.subTest(source=source["id"]):
                for value in (source["display_name"], source["canonical_url"], source["role"]):
                    self.assertIn(value, rendered)
        for label in ("Freshness:", "Required evidence fields:"):
            self.assertEqual(rendered.count(label), len(registry["sources"]))
        (window,) = [s["active_window"] for s in registry["sources"] if "active_window" in s]
        self.assertIn(window["end"], rendered)

    def test_legacy_meta_research_map_is_wrapper_to_shared_doc(self):
        content = LEGACY_MAP_PATH.read_text()

        self.assertIn("../../shared/references/live-source-map.md", content)


if __name__ == "__main__":
    unittest.main()
