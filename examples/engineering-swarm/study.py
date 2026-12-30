"""Five deterministic workers use the study as their only handover channel."""

import json
import subprocess
import sys
from pathlib import Path

from eng_dna.api import Client

PROJECT = "compressor"
ROLES = ("design", "simulation", "optimisation", "verification", "reporting")


def worker(root, role):
    client = Client(
        workspace=root, profile="contributor", author=role, session=role + "-1"
    )

    def call(operation, **fields):
        reply = client.call(operation, **fields)
        if not reply["success"]:
            raise RuntimeError(reply["errors"])
        return reply["data"]

    def save(filename, text, kind):
        with (root / filename).open("x") as file:
            file.write(text)
        return call("tag", target=filename, type=kind, projects=[PROJECT])["dna"]

    study = call("discover")["workspace"]
    if role != "design":
        claim = call("task next", project=PROJECT)
        if claim["assignee"] != role:
            raise RuntimeError("Unexpected work assignment")
        try:
            perform(role, root, call, save, study)
        except Exception as exc:
            call(
                "task fail",
                task=claim["id"],
                lease=claim["lease"],
                text=str(exc) or type(exc).__name__,
            )
            raise
        call(
            "task complete",
            task=claim["id"],
            lease=claim["lease"],
            text=f"{role} finished",
        )
        return
    perform(role, root, call, save, study)


def perform(role, root, call, save, study):
    if role == "design":
        call("project add", project=PROJECT, name="Illustrative compressor study")
        previous = None
        for assignee in ROLES[1:]:
            previous = call(
                "task create",
                project=PROJECT,
                title=assignee,
                assignee=assignee,
                **({"depends_on": [previous["id"]]} if previous else {}),
            )
        for angle in (20, 30, 40):
            save(f"blade-{angle}.json", json.dumps({"angle_deg": angle}), "geometry")
        return
    assert any(p["id"] == PROJECT for p in study["projects"])
    if role == "simulation":
        for item in call("search", project=PROJECT, type="geometry")["items"]:
            angle = json.loads((root / item["path"]).read_text())["angle_deg"]
            run = call(
                "run start",
                project=PROJECT,
                tool="toy-score",
                version="1",
                inputs=[item["dna"]],
            )["id"]
            score = 100 - (angle - 30) ** 2 / 10
            output = save(f"score-{angle}.json", json.dumps({"score": score}), "result")
            call("run metric", run=run, name="score", value=score, unit="points")
            call("run finish", run=run, status="success", outputs=[output])
        return
    if role == "optimisation":
        runs = [
            call("run show", run=r["id"])
            for r in call("run list", project=PROJECT, status="success")["items"]
        ]
        best = max(runs, key=lambda run: run["metrics"][0]["value"])
        call(
            "note add",
            kind="decision",
            text="Selected highest score",
            run=best["id"],
            evidence=best["id"],
        )
        return
    choice = call("decisions", project=PROJECT)["items"][0]
    selected = call("run show", run=choice["run"])
    files = {f["role"]: f for f in selected["files"]}
    if role == "verification":
        report = call(
            "validation record",
            run=selected["id"],
            rules={
                "name": "Synthetic score and files",
                "require_inputs": True,
                "require_outputs": True,
                "checks": [{"metric": "score", "unit": "points", "min": 0, "max": 100}],
            },
        )
        if not report["passed"]:
            raise RuntimeError("Selected run failed engineering checks")
        call(
            "note add",
            kind="validation",
            run=selected["id"],
            text="Input and output hashes match and score is in range",
            evidence=report["id"],
            review="accepted",
        )
        return
    validation = call("note list", run=selected["id"], kind="validation")["items"][0]
    if validation["review"] != "accepted":
        raise RuntimeError("Validation incomplete")
    source = call("inspect", target=files["input"]["dna"])
    report = f"# Compressor study\n\nSelected {source['path']} with {selected['metrics'][0]['value']} points.\n\nRun {selected['id']}. {validation['text']}.\n"
    dna = save("report.md", report, "report")
    call("link", target=dna, parents=[files["output"]["dna"]])
    call(
        "note add",
        kind="handover",
        project=PROJECT,
        target=dna,
        text="Review report.md before further work.",
    )
    call("task create", project=PROJECT, title="Review report.md", targets=[dna])
    print(report)


def main():
    root = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 3:
        worker(root, sys.argv[2])
        return
    root.mkdir(parents=True, exist_ok=False)
    client = Client(workspace=root, profile="maintainer")
    if not client.call("init")["success"]:
        raise RuntimeError("Could not initialise study")
    for role in ROLES:
        subprocess.run([sys.executable, __file__, str(root), role], check=True)


if __name__ == "__main__":
    main()
