"""Local REST interface for ingestion, time travel and analysis."""
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import jobs
from . import scheduler as source_scheduler
from .chronos import changes
from .chronos import query as memory_query
from .config import DB_PATH, MAX_UPLOAD_BYTES
from .connectors import PROVIDERS, ingest_connector
from .council_graph import investigate
from .dense_memory import DenseMemory
from .evaluation import replay_counts
from .forecast_lab import compare_models, simulate_scenarios
from .forge import execute_solution
from .forge_apps import (
    WorkflowSpec,
    compose_workflow,
    execute_workflow,
    export_package,
    inspect_dataset,
    repair_workflow,
    smoke_test_workflow,
)
from .forge_pipeline import SolutionSpec, execute_pipeline
from .graphrag import explore as explore_graph
from .graphrag import retrieve as retrieve_graph
from .historical import snapshot
from .lineage import trace
from .models import ForecastRequest, IngestURL, ScenarioRequest, SourceCreate
from .orchestrator import run_analysis
from .perception import ingest_bytes, ingest_url
from .registry import capabilities
from .storage import Store


@asynccontextmanager
async def lifespan(app: FastAPI):
    source_scheduler.start(get_store().list_sources())
    jobs.recover(get_store())
    yield
    source_scheduler.stop()


app = FastAPI(title="AION Autonomous Temporal Intelligence", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@lru_cache(maxsize=1)
def get_store() -> Store:
    return Store(DB_PATH)


@app.get("/api/health")
def health():
    get_store()
    return {"status": "ok", "version": "0.1.0"}


@app.post("/api/ingest")
async def ingest(file: Annotated[UploadFile, File()]):
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File exceeds upload limit")
    try:
        docs = ingest_bytes(get_store(), file.filename or "upload.txt", data)
        return {"records": len(docs), "inserted": sum(d["inserted"] for d in docs), "documents": docs}
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/ingest/url")
async def ingest_remote(request: IngestURL):
    try:
        docs = await ingest_url(get_store(), request.url, request.source)
        return {"records": len(docs), "inserted": sum(d["inserted"] for d in docs), "documents": docs}
    except Exception as exc:
        get_store().dead_letter(request.url, str(exc), request.url)
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/connectors")
def connectors():
    return sorted(PROVIDERS)


@app.post("/api/connectors/{provider}/ingest")
async def ingest_named_connector(provider: str, q: str, limit: int = 20):
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown connector")
    try:
        documents = await ingest_connector(get_store(), provider, q, limit)
        return {"records": len(documents), "inserted": sum(d["inserted"] for d in documents),
                "documents": documents}
    except Exception as exc:
        get_store().dead_letter(provider, str(exc), q)
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/documents")
def documents(limit: int = 100, as_of: str | None = None, q: str | None = None):
    if q:
        return memory_query(get_store(), q, as_of=as_of, limit=limit)
    return get_store().list_documents(limit=limit, as_of=as_of)


@app.post("/api/memory/index")
def index_memory():
    memory = DenseMemory(get_store())
    try:
        result = memory.index()
        get_store().audit("dense_memory_indexed", result)
        return result
    finally:
        memory.close()


@app.get("/api/memory/search")
def search_memory(q: str, as_of: str | None = None, limit: int = 20):
    memory = DenseMemory(get_store())
    try:
        return memory.search(q, as_of=as_of, limit=max(1, min(limit, 100)))
    finally:
        memory.close()


@app.get("/api/changes")
def temporal_changes(days: int = 30, as_of: str | None = None):
    return changes(get_store(), days=max(1, min(days, 3650)), as_of=as_of)


@app.post("/api/analyze")
def analyze():
    return run_analysis(get_store())


@app.post("/api/jobs/analyze")
def queue_analysis():
    try:
        return jobs.submit(get_store())
    except ValueError as exc:
        raise HTTPException(429, str(exc)) from exc


@app.get("/api/jobs")
def list_jobs():
    return get_store().list_jobs()


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = get_store().get_job(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


@app.post("/api/jobs/{job_id}/pause")
def pause_job(job_id: str):
    job = get_store().get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] not in {"queued", "running"}:
        raise HTTPException(409, "Job cannot be paused")
    return get_store().update_job(job_id, status="paused")


@app.post("/api/jobs/{job_id}/resume")
def resume_job(job_id: str):
    job = get_store().get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] != "paused":
        raise HTTPException(409, "Job is not paused")
    return jobs.resume(get_store(), job_id)


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job = get_store().get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] not in {"queued", "running", "paused"}:
        raise HTTPException(409, "Job cannot be cancelled")
    return get_store().update_job(job_id, status="cancelled")


def _latest(kind: str):
    records = get_store().list_artifacts(kind, 1)
    return records[0]["payload"] if records else {"items": []}


@app.get("/api/signals")
def signals():
    return _latest("signals")


@app.get("/api/clusters")
def clusters():
    return _latest("clusters")


@app.get("/api/stream/clusters")
def stream_clusters():
    return _latest("stream_clusters")


@app.get("/api/graph")
def graph():
    return _latest("graph").get("items", {"nodes": [], "edges": []})


@app.get("/api/graphrag/explore")
def graphrag_explore(as_of: str | None = None, node_id: str | None = None,
                     max_hops: int = 2, limit: int = 100):
    if not 0 <= max_hops <= 3 or not 1 <= limit <= 200:
        raise HTTPException(422, "Graph bounds are out of range")
    try:
        return explore_graph(get_store(), as_of=as_of, node_id=node_id, max_hops=max_hops, limit=limit)
    except KeyError as exc:
        raise HTTPException(404, "Graph node not found") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/graphrag/search")
def graphrag_search(q: str, as_of: str | None = None, limit: int = 10, max_hops: int = 2):
    if not 1 <= limit <= 100 or not 1 <= max_hops <= 3:
        raise HTTPException(422, "Search bounds are out of range")
    try:
        return retrieve_graph(get_store(), q, as_of=as_of, limit=limit, max_hops=max_hops)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/forecasts")
def forecasts():
    return _latest("forecasts")


@app.post("/api/forecast/compare")
def compare_forecast(request: ForecastRequest):
    try:
        return compare_models(request.counts, min_train=request.min_train)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/forecast/scenarios")
def forecast_scenarios(request: ScenarioRequest):
    try:
        return simulate_scenarios(request.counts, horizon=request.horizon, draws=request.draws)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/opportunities")
def opportunities():
    return _latest("opportunities")


@app.post("/api/council/investigate/{opportunity_id}")
def investigate_opportunity(opportunity_id: str, as_of: str | None = None, max_reviews: int = 1):
    opportunity = next((item for item in _latest("opportunities").get("items", [])
                        if item["id"] == opportunity_id), None)
    if opportunity is None:
        raise HTTPException(404, "Opportunity not found")
    if not 1 <= max_reviews <= 2:
        raise HTTPException(422, "Review budget must be one or two rounds")
    thread_id = str(uuid4())
    try:
        documents = get_store().list_documents(limit=10000, as_of=as_of)
        retrieval = retrieve_graph(get_store(), opportunity.get("hypothesis") or opportunity.get("title", ""),
                                   as_of=as_of, limit=12)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    result = investigate(opportunity, documents, DB_PATH.parent / "council_checkpoints.sqlite3", thread_id,
                         retrieval=retrieval, max_reviews=max_reviews)
    get_store().add_artifact("council_investigations", {"opportunity_id": opportunity_id, **result})
    get_store().audit("council_investigated", {"opportunity_id": opportunity_id,
                                               "thread_id": thread_id, "mode": result["mode"]})
    return result


@app.get("/api/council/investigations")
def investigations():
    return [record["payload"] for record in get_store().list_artifacts("council_investigations")]


@app.get("/api/solutions")
def solutions():
    proposals = _latest("solutions").get("items", [])
    builds = [record["payload"] for record in get_store().list_artifacts("solution_builds")]
    return {"items": [{**proposal, "builds": [build for build in builds if build["solution_id"] == proposal["id"]]}
                      for proposal in proposals]}


@app.post("/api/solutions/{solution_id}/approve")
def approve_solution(solution_id: str):
    proposals = _latest("solutions").get("items", [])
    solution = next((item for item in proposals if item["id"] == solution_id), None)
    if solution is None:
        raise HTTPException(404, "Solution proposal not found")
    opportunity_id = solution["opportunity_id"]
    opportunities = _latest("opportunities").get("items", [])
    opportunity = next((item for item in opportunities if item["id"] == opportunity_id), None)
    if opportunity is None or opportunity.get("status") != "supported":
        raise HTTPException(409, "Opportunity is not supported by current evidence")
    store = get_store()
    store.audit("solution_approved", {"solution_id": solution_id, "opportunity_id": opportunity_id})
    try:
        execution = execute_solution(solution, store.list_documents(limit=10000))
    except (ValueError, KeyError) as exc:
        store.audit("solution_failed", {"solution_id": solution_id, "error": str(exc)})
        raise HTTPException(422, str(exc)) from exc
    build = {"solution_id": solution_id, "opportunity_id": opportunity_id, "execution": execution,
             "status": "executed"}
    store.add_artifact("solution_builds", build)
    store.audit("solution_executed", {"solution_id": solution_id, "evidence_ids": execution["evidence_ids"]})
    return build


@app.post("/api/forge/proposals")
def propose_pipeline(spec: SolutionSpec):
    proposal = {"id": str(uuid4()), "spec": spec.model_dump(), "status": "awaiting_approval"}
    get_store().add_artifact("pipeline_proposals", proposal)
    get_store().audit("pipeline_proposed", {"id": proposal["id"]})
    return proposal


@app.get("/api/forge/proposals")
def pipeline_proposals():
    return [record["payload"] for record in get_store().list_artifacts("pipeline_proposals")]


@app.post("/api/forge/proposals/{proposal_id}/approve")
def approve_pipeline(proposal_id: str, rows: list[dict]):
    proposal = next((record["payload"] for record in get_store().list_artifacts("pipeline_proposals")
                     if record["payload"]["id"] == proposal_id), None)
    if proposal is None:
        raise HTTPException(404, "Pipeline proposal not found")
    store = get_store()
    store.audit("pipeline_approved", {"id": proposal_id})
    try:
        output = execute_pipeline(SolutionSpec.model_validate(proposal["spec"]), rows)
    except (ValueError, TypeError) as exc:
        store.audit("pipeline_failed", {"id": proposal_id, "error": str(exc)})
        raise HTTPException(422, str(exc)) from exc
    build = {"id": str(uuid4()), "proposal_id": proposal_id, "status": "executed", "output": output}
    store.add_artifact("pipeline_builds", build)
    store.audit("pipeline_executed", {"id": proposal_id, "build_id": build["id"]})
    return build


@app.get("/api/forge/builds")
def pipeline_builds():
    return [record["payload"] for record in get_store().list_artifacts("pipeline_builds")]


class ForgeGenerateRequest(BaseModel):
    opportunity: dict
    rows: list[dict] = Field(min_length=1, max_length=10000)


def _forge_app(app_id: str) -> dict:
    records = [r["payload"] for r in get_store().list_artifacts("forge_apps", 10000)
               if r["payload"]["id"] == app_id]
    if not records:
        raise HTTPException(404, "Application not found")
    return records[0]


@app.post("/api/forge/apps/generate")
def generate_app(request: ForgeGenerateRequest):
    try:
        cited = request.opportunity.get("evidence_ids")
        evidence = get_store().get_documents_by_ids(cited[:20] if isinstance(cited, list) else [])
        spec, mode = compose_workflow(request.opportunity, request.rows, evidence)
        profile = inspect_dataset(request.rows)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    proposal = {"id": str(uuid4()), "version": 1, "status": "awaiting_approval", "repair_count": 0,
                "spec": spec.model_dump(), "input_profile": profile,
                "opportunity": request.opportunity, "composition_mode": mode,
                "evidence_ids": [d["id"] for d in evidence]}
    get_store().add_artifact("forge_apps", proposal)
    get_store().audit("forge_app_generated", {"id": proposal["id"]})
    return proposal


@app.get("/api/forge/apps")
def forge_apps():
    records = [r["payload"] for r in get_store().list_artifacts("forge_apps", 10000)]
    return list({r["id"]: r for r in reversed(records)}.values())


@app.post("/api/forge/apps/{app_id}/approve")
def approve_app(app_id: str, rows: list[dict]):
    proposal = _forge_app(app_id)
    if proposal["status"] != "awaiting_approval":
        raise HTTPException(409, "Application version is not awaiting approval")
    get_store().audit("forge_app_approved", {"id": app_id, "version": proposal["version"]})
    try:
        spec = WorkflowSpec.model_validate(proposal["spec"])
        output = execute_workflow(spec, rows)
        output["automated_test"] = smoke_test_workflow(spec, rows, output)
    except (ValueError, TypeError, KeyError) as exc:
        get_store().audit("forge_app_failed", {"id": app_id, "error": str(exc)})
        repair = repair_workflow(WorkflowSpec.model_validate(proposal["spec"]), rows)
        detail: dict = {"error": str(exc)}
        if repair and proposal.get("repair_count", 0) < 2:
            revised = {**proposal, "version": repair.version, "spec": repair.model_dump(),
                       "repair_count": proposal.get("repair_count", 0) + 1}
            get_store().add_artifact("forge_apps", revised)
            detail["repair_proposal"] = revised
        raise HTTPException(422, detail) from exc
    updated = {**proposal, "status": "approved"}
    get_store().add_artifact("forge_apps", updated)
    run = {"id": str(uuid4()), "app_id": app_id, "version": proposal["version"], "output": output,
           "status": "executed"}
    get_store().add_artifact("forge_app_runs", run)
    return run


@app.post("/api/forge/apps/{app_id}/execute")
def execute_app(app_id: str, rows: list[dict]):
    proposal = _forge_app(app_id)
    if proposal["status"] != "approved":
        raise HTTPException(409, "Approve this application version before execution")
    try:
        output = execute_workflow(WorkflowSpec.model_validate(proposal["spec"]), rows)
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc
    run = {"id": str(uuid4()), "app_id": app_id, "version": proposal["version"], "output": output,
           "status": "executed"}
    get_store().add_artifact("forge_app_runs", run)
    get_store().audit("forge_app_executed", {"id": app_id, "run_id": run["id"]})
    return run


@app.get("/api/forge/apps/{app_id}/history")
def app_history(app_id: str):
    _forge_app(app_id)
    return [r["payload"] for r in get_store().list_artifacts("forge_app_runs", 10000)
            if r["payload"]["app_id"] == app_id]


@app.post("/api/forge/apps/{app_id}/versions")
def version_app(app_id: str, spec: WorkflowSpec):
    previous = _forge_app(app_id)
    if previous["status"] != "approved":
        raise HTTPException(409, "Approve the current version first")
    updated = {**previous, "version": previous["version"] + 1, "status": "awaiting_approval",
               "spec": spec.model_copy(update={"version": previous["version"] + 1}).model_dump()}
    get_store().add_artifact("forge_apps", updated)
    get_store().audit("forge_app_versioned", {"id": app_id, "version": updated["version"]})
    return updated


@app.get("/api/forge/apps/{app_id}/versions")
def app_versions(app_id: str):
    _forge_app(app_id)
    records = [r["payload"] for r in get_store().list_artifacts("forge_apps", 10000)
               if r["payload"]["id"] == app_id]
    by_version = {}
    for record in records:
        by_version.setdefault(record["version"], record)
    return sorted(by_version.values(), key=lambda item: item["version"], reverse=True)


@app.get("/api/forge/apps/{app_id}/export")
def export_app(app_id: str):
    proposal = _forge_app(app_id)
    if proposal["status"] != "approved":
        raise HTTPException(409, "Approve the application before export")
    runs = app_history(app_id)
    return export_package(WorkflowSpec.model_validate(proposal["spec"]), runs[0]["output"] if runs else {})


@app.get("/api/runs")
def runs():
    return [record["payload"] for record in get_store().list_artifacts("runs")]


@app.get("/api/replay")
def replay(horizon_days: int = 7, min_history_days: int = 14):
    if not 1 <= horizon_days <= 90 or not 1 <= min_history_days <= 365:
        raise HTTPException(422, "Replay windows are out of range")
    return replay_counts(get_store().list_documents(limit=10000), horizon_days=horizon_days,
                         min_history_days=min_history_days)


@app.get("/api/replay/snapshot")
def replay_snapshot(as_of: str):
    try:
        return snapshot(get_store(), as_of)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/audit")
def audit():
    return get_store().list_audit()


@app.get("/api/models")
def models():
    return capabilities()


@app.get("/api/lineage")
def lineage(evidence_ids: str):
    return trace(get_store(), [item for item in evidence_ids.split(",") if item][:100])


@app.get("/api/sources")
def sources():
    return get_store().list_sources()


@app.post("/api/sources")
def add_source(source: SourceCreate):
    item = get_store().add_source(source.url, source.name, source.interval_seconds)
    if source_scheduler.scheduler.running:
        source_scheduler.schedule(item)
    return item


@app.delete("/api/sources/{source_id}")
def remove_source(source_id: str):
    source_scheduler.unschedule(source_id)
    if not get_store().remove_source(source_id):
        raise HTTPException(404, "Source not found")
    return {"removed": source_id}
