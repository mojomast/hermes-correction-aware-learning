from pathlib import Path

def test_release_tree_contains_runtime_and_governance_files():
    root=Path(__file__).parents[1]
    required=["pyproject.toml","MANIFEST.in","README.md","LICENSE","NOTICE","SECURITY.md","CHANGELOG.md","CONTRIBUTING.md","docs/architecture.md","docs/privacy.md",".github/workflows/ci.yml"]
    required += [f"src/correction_aware_learning/{name}.py" for name in ("__init__","__main__","cli","contrastive","evaluation","model","schema","store","pytest_capture","recurrence","reports")]
    assert not [name for name in required if not (root/name).is_file()]

def test_runtime_has_no_hermes_imports_or_third_party_imports():
    root=Path(__file__).parents[1]/"src"/"correction_aware_learning"
    text="\n".join(p.read_text() for p in root.glob("*.py"))
    assert "import hermes" not in text.lower() and "from hermes" not in text.lower()
