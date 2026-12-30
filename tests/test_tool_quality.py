"""Keep discovery and tool documentation aligned with the callable API."""

import pytest
from eng_dna.mcp_server import guide, tool_map, tool_schema
from eng_dna.schemas import CATALOG, PROFILES, RESPONSE, schema


def fields(spec):
    for key, field in spec.get("properties", {}).items():
        assert field["description"].strip(), key
        yield field
        yield from fields(field)
    if "items" in spec:
        yield from fields(spec["items"])


def test_catalogue():
    descriptions = [spec[0] for spec in CATALOG.values()]
    assert len(set(descriptions)) == len(CATALOG)
    for op in CATALOG:
        spec = schema(op)
        assert len(spec["description"].split()) >= 15, op
        assert set(spec["required"]) <= spec["properties"].keys()
        list(fields(spec))
    list(fields(RESPONSE))
    assert "running" in schema("run list")["properties"]["status"]["enum"]
    assert "running" not in schema("run finish")["properties"]["status"]["enum"]


def test_examples():
    validator = pytest.importorskip("jsonschema").Draft202012Validator
    for op in tool_map("read-only").values():
        spec = tool_schema(op, "read-only")
        validator(spec).validate(spec["examples"][0])
    for op in CATALOG:
        spec = schema(op)
        validator.check_schema(spec)
        for field in fields(spec):
            for example in field.get("examples", []):
                validator(field).validate(example)


@pytest.mark.parametrize("profile", PROFILES)
def test_profile_guide(profile):
    tools = tool_map(profile)
    data = {"workspace": {"initialized": False}}
    guide(data, tools)
    assert "next_tool" not in data
    assert set(data["operations"]) == set(tools.values())
    assert "edna_init" not in tools
    assert ("edna_task_next" in tools) == (profile != "read-only")
    assert ("edna_project_delete" in tools) == (profile == "maintainer")
    for route in data["workflows"].values():
        assert route and set(route) <= tools.keys()
    for op in tools.values():
        spec = tool_schema(op, profile)
        if op in ("dependencies", "dependants", "impact"):
            assert "scope" not in spec["properties"]
        if op in ("issues", "decisions", "handover"):
            assert "kind" not in spec["properties"]
        assert ("dry_run" in spec["properties"]) == bool(CATALOG[op][3])
