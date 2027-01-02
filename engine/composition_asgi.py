"""Optional in-process ASGI adapter for trusted local callers. No listener or autostart."""
from i18n import tr
import json
import re

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route

import api
from common import status
import composition_contract as contract


async def document(request):
    return JSONResponse(contract.openapi())


async def handle_design(request, *, preview):
    try:
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise ValueError(tr("Content-Type は application/json を指定してください"))
        data = bytearray()
        async for block in request.stream():
            if len(data) + len(block) > 524288:
                raise ValueError(tr("作曲リクエストは512 KiB以下にしてください"))
            data.extend(block)
        payload = json.loads(data.decode("utf-8-sig"))
        contract.validate(payload, preview=preview)
        handler = api.preview_design if preview else api.submit
        result = await run_in_threadpool(handler, **payload)
        return JSONResponse(result, status_code=200 if preview else 202)
    except (ValueError, RecursionError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)


async def preview_design(request):
    return await handle_design(request, preview=True)


async def submit_job(request):
    return await handle_design(request, preview=False)


async def job_status(request):
    job_id = request.path_params["job_id"]
    if re.fullmatch(contract.JOB_ID, job_id):
        try:
            return JSONResponse(await run_in_threadpool(status, job_id))
        except ValueError:
            pass
    return JSONResponse({"error": tr("実行IDが見つかりません")}, status_code=404)


app = Starlette(routes=[
    Route("/openapi.json", document, methods=["GET"]),
    Route("/v2/preview", preview_design, methods=["POST"]),
    Route("/v2/jobs", submit_job, methods=["POST"]),
    Route("/v2/jobs/{job_id}", job_status, methods=["GET"]),
])
