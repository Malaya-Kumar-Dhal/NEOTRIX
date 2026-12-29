import base64
import io

from pypdf import PdfReader

from neotrix.forge_apps import WorkflowSpec, export_report


def test_approved_workflow_reports_include_evidence_and_are_readable():
    spec = WorkflowSpec.model_validate({"title": "Evidence report", "input_columns": ["value"],
        "nodes": [{"id": "data", "op": "input"},
                  {"id": "report", "op": "report", "depends_on": ["data"]}]})
    output = {"table": [{"value": 3}]}
    csv = base64.b64decode(export_report(spec, output, ["doc-1"], "csv")["base64"])
    html = base64.b64decode(export_report(spec, output, ["doc-1"], "html")["base64"])
    pdf = base64.b64decode(export_report(spec, output, ["doc-1"], "pdf")["base64"])
    assert b"doc-1" in csv and b"_assumptions" in csv
    assert b"doc-1" in html and b"Reproducible workflow" in html
    assert "doc-1" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
