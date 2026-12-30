"""JSON request bridge for short-lived local workers. No GUI or executable cache data."""
import base64
import gzip
import json
import os
from dataclasses import fields
from pathlib import Path
from tempfile import NamedTemporaryFile

from liftcalc.core.version import digest
from liftcalc.drawing.primitives import Circle, Figure, Line, Polyline, Text
from liftcalc.report.content import Report, Section, Table

from .service import LiftApi

_TYPES = {cls.__name__: cls for cls in (Circle, Figure, Line, Polyline, Text, Report, Section, Table)}


def _encode(value):
    if type(value) not in _TYPES.values():
        raise TypeError(type(value).__name__)
    attrs = {f.name: getattr(value, f.name) for f in fields(value)}
    if isinstance(value, Figure):
        # No runtime layout objects or paths are needed to render the finalized primitives.
        attrs["meta"] = {k: value.meta[k] for k in ("kind","scale","scale_denom") if k in value.meta}
    return {"$type": type(value).__name__, "fields": attrs}


def _decode(value):
    if "$type" not in value:
        return value
    return _TYPES[value["$type"]](**value["fields"])


def _save(api, result, dest):
    root = result.get("report_id") or result["id"]
    sheets = {d["id"]: api._get(d["id"])[1] for d in api.get_drawings(root)}
    record = dict(root=root, project=api._names[root], sheets=sheets, report=api._get_report(root))
    data = gzip.compress(json.dumps(record, default=_encode, ensure_ascii=False).encode(), compresslevel=1)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
    try:
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)


def _load(api, source):
    with gzip.open(source, "rt", encoding="utf8") as f:
        record = json.load(f, object_hook=_decode)
    root = record["root"]
    api._transfer_report = root, record["report"]
    api._transfer_sheets = record["sheets"]
    api._names = dict.fromkeys([root, *record["sheets"]], record["project"])
    return root, list(record["sheets"])


def dispatch(request, repo, cache_dir=None):
    """The host owns the per-project private cache directory and its lifetime."""
    api = LiftApi(repo)
    action = request["action"]
    if action == "models":
        return {"models": api.models()}
    if action == "version":
        return api.get_version()
    case = request["case"]
    if action == "migrate":
        return api.migrate_case(case)
    if action == "validate":
        return api.validate_case(case)
    if action not in ("calculate", "export"):
        raise ValueError("未知的吊装任务")
    cache = None
    if cache_dir is not None:
        key = digest([1, api.get_version(), case])
        cache = Path(cache_dir) / (key + ".json.gz")
    if action == "export" and cache and cache.is_file():
        root, ids = _load(api, cache)
    else:
        result = api.calculate(case)
        if cache:
            _save(api, result, cache)
        if action == "calculate":
            return result
        root = result.get("report_id") or result["id"]
        ids = [d["id"] for d in api.get_drawings(root)]
    fmt, index = request["format"], request.get("index")
    if index is not None:
        if type(index) is not int or not 0 <= index < len(ids):
            raise ValueError("图纸序号无效")
        blob, name = api.export_drawing(ids[index], fmt)
    else:
        blob, name = api.render(root, fmt)
    return {"name": name, "content": base64.b64encode(blob).decode("ascii")}
