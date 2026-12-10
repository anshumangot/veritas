"""rest api and the web page"""
from __future__ import annotations
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
import shutil
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import MAX_UPLOAD_BYTES, data_dir
from .registry import LocalRegistry
from .trials import log_run
from .sample import write_sample_prices
from . import chain as chainmod
from .service import (anchor_experiment, create_experiment, export_bundle, preregister, run_experiment,
                      verify_experiment)

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="Veritas Research Registry", version="0.2.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
@app.exception_handler(RuntimeError)
async def runtime_error(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Registry or local service unavailable"})

HASH = r"^[a-fA-F0-9]{64}$"


class ExperimentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code_hash: str = Field(pattern=HASH)
    dataset_hash: str = Field(pattern=HASH)
    config_hash: str = Field(pattern=HASH)
    report_hash: str = Field(pattern=HASH)


class VerifyIn(BaseModel):
    code_hash: str
    dataset_hash: str
    config_hash: str
    report_hash: str


async def _resolve_dataset(file: Optional[UploadFile], tmpdir: str) -> Path:
    if file is not None and file.filename:
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "CSV too large (max 5 MB)")
        path = Path(tmpdir) / "upload.csv"
        path.write_bytes(content)
        return path
    sample = data_dir() / "sample_prices.csv"
    if not sample.exists():
        write_sample_prices(sample)
    return sample


async def _run(file, fast, slow, cost_bps, risk_free_rate, register: bool, prereg_id=None):
    with tempfile.TemporaryDirectory() as tmp:
        path = await _resolve_dataset(file, tmp)
        try:
            if register:
                record, report = create_experiment(path, fast, slow, cost_bps, risk_free_rate, prereg_id=prereg_id)
                log_run(path, {"config": record["config"], "report": report, "hashes": {k: record[k] for k in ("code_hash", "dataset_hash", "config_hash", "report_hash")}})
                return {"record": record, "report": report, "hashes": {
                    k: record[k] for k in ("code_hash", "dataset_hash", "config_hash", "report_hash")}}
            result = run_experiment(path, fast, slow, cost_bps, risk_free_rate)
            log_run(path, result)
            return result
        except ValueError as exc:
            raise HTTPException(400, str(exc))


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok", "service": "veritas"}


@app.post("/api/run")
async def api_run(file: Optional[UploadFile] = File(None), fast: int = Form(20), slow: int = Form(50),
                  cost_bps: float = Form(5.0), risk_free_rate: float = Form(0.0)):
    return await _run(file, fast, slow, cost_bps, risk_free_rate, register=False)


@app.post("/api/register")
async def api_register(file: Optional[UploadFile] = File(None), fast: int = Form(20), slow: int = Form(50),
                       cost_bps: float = Form(5.0), risk_free_rate: float = Form(0.0),
                       prereg_id: Optional[int] = Form(None)):
    return await _run(file, fast, slow, cost_bps, risk_free_rate, register=True, prereg_id=prereg_id)


@app.post("/api/preregister")
async def api_preregister(file: Optional[UploadFile] = File(None), fast: int = Form(20), slow: int = Form(50),
                          cost_bps: float = Form(5.0), risk_free_rate: float = Form(0.0),
                          hypothesis: str = Form("")):
    with tempfile.TemporaryDirectory() as tmp:
        path = await _resolve_dataset(file, tmp)
        try:
            return preregister(path, fast, slow, cost_bps, risk_free_rate, hypothesis)
        except ValueError as exc:
            raise HTTPException(400, str(exc))


@app.get("/api/chain/status")
def chain_status():
    return {"configured": chainmod.from_env() is not None}


@app.post("/api/experiments/{experiment_id}/anchor")
def anchor(experiment_id: int):
    try:
        return anchor_experiment(experiment_id)
    except KeyError:
        raise HTTPException(404, "Experiment not found")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"Chain error: {str(exc)[:200]}")


@app.get("/api/integrity")
def integrity():
    return LocalRegistry().check_chain()


@app.get("/api/experiments/{experiment_id}/bundle")
def bundle(experiment_id: int):
    out = Path(tempfile.mkdtemp()) / f"veritas_proof_{experiment_id}.zip"
    try:
        export_bundle(experiment_id, out)
    except KeyError:
        raise HTTPException(404, "Experiment not found")
    except ValueError as exc:   # plans/studies have no bundle
        raise HTTPException(400, str(exc))
    return FileResponse(out, media_type="application/zip", filename=out.name,
                        background=BackgroundTask(shutil.rmtree, out.parent, ignore_errors=True))


@app.get("/experiments")
def list_experiments():
    anchors = chainmod.load_anchors()
    return [{**r, "anchor": anchors.get(r["id"])} for r in LocalRegistry().list()]


@app.post("/experiments")
def register_experiment(body: ExperimentIn):
    return LocalRegistry().register({**body.model_dump(), "kind": "hash_only"})


@app.get("/experiments/{experiment_id}")
def get_experiment(experiment_id: int):
    record = LocalRegistry().get(experiment_id)
    if record is None:
        raise HTTPException(404, "Experiment not found")
    return record


@app.post("/experiments/{experiment_id}/verify")
def verify_hashes(experiment_id: int, body: VerifyIn):
    try:
        reg = LocalRegistry()
        result = reg.verify(experiment_id, body.model_dump())
        result["hashes_match"] = result["verified"]
        result["verified"] = False
        result["verification_scope"] = "fingerprint comparison only; no recomputation"
        return result
    except KeyError:
        raise HTTPException(404, "Experiment not found")


@app.post("/api/experiments/{experiment_id}/recompute")
async def recompute(experiment_id: int, file: Optional[UploadFile] = File(None)):
    with tempfile.TemporaryDirectory() as tmp:
        path = None
        if file is not None and file.filename:
            path = await _resolve_dataset(file, tmp)
        try:
            return verify_experiment(experiment_id, path)
        except KeyError:
            raise HTTPException(404, "Experiment not found")
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(400, str(exc))
