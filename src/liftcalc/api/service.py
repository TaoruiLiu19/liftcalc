"""Window-independent calculation, drawings and engineering reports."""
import base64
import re
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock

from liftcalc.core.version import engine_version, digest
from .contracts import API_VERSION, PROJECT_VERSION, calculation_input, migrate_case
from liftcalc.data.repo import Repo
from liftcalc.drawing.dxf import to_dxf
from liftcalc.drawing.figures import elevation_figure
from liftcalc.drawing.svg import to_svg
from liftcalc.report.content import design_report, performance_citation, transfer_report
from liftcalc.report.render import report_html, write_report
from liftcalc.services.calc import run_case
from liftcalc.services.cases import CapabilityCase, CaseMeta

REPORT_FORMATS = ("html", "docx")
FORMATS = ("dxf", "svg", "png", *REPORT_FORMATS)

_INVALID_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _file_stem(text: str | None) -> str:
    """工程名/图纸名转安全文件名主干；空值给统一兜底。"""
    stem = _INVALID_FILE_CHARS.sub("", text or "").strip().rstrip(". ")
    return stem[:60] or "未命名项目"


class LiftApi:
    def __init__(self, repo: Repo):
        self._repo = repo
        self._lock = RLock()
        self._snapshot = None
        self._transfer_sheets = {}
        self._transfer_report = None
        self._names: dict[str, str] = {}
        self._provenance = {}

    def get_version(self):
        return {"engine": engine_version(), "data": self._repo.meta().get("data_version", ""),
                "api": API_VERSION, "project": PROJECT_VERSION}

    migrate_case = staticmethod(migrate_case)

    def get_models(self):
        return self.models()

    @staticmethod
    def validate_case(case):
        """Validate schema and static feasibility before invoking the route planner."""
        case = calculation_input(case)
        if case.get("kind") == "rail.transfer":
            from liftcalc.crane.transfer import Transfer
            t = Transfer.model_validate(case["transfer"])
            t.shares()
            CaseMeta.model_validate(case.get("meta") or {})
        else:
            from liftcalc.services.calc import _load_summary
            c = CapabilityCase.model_validate(case)
            if c.mode != "single" or c.payload <= 0:
                raise ValueError("请选择单机并提供正的吊物质量")
            _load_summary(c)
        return {"valid": True}

    def get_drawings(self, token):
        with self._lock:
            if self._transfer_report and token == self._transfer_report[0]:
                return [{"id": key, "title": fig.title, "kind": fig.meta["kind"]}
                        for key,fig in self._transfer_sheets.items()]
            _, fig = self._get(token)
            return [{"id": token, "title": fig.title, "kind": "elevation"}] if fig else []

    def export_drawing(self, token, fmt):
        if fmt not in FORMATS or fmt in REPORT_FORMATS:
            raise ValueError("不支持该图纸格式")
        return self.render(token, fmt)

    def export_report(self, token, fmt):
        if fmt not in REPORT_FORMATS:
            raise ValueError("不支持该计算书格式")
        return self.render(token, fmt)

    def models(self):
        return self._repo.workbench_models()

    def calculate(self, case):
        with self._lock:
            result = self._calculate(case)
            versions = self.get_version()
            key = result.get("report_id") or result["id"]
            self._provenance[key] = [("计算内核", "LiftCalc " + versions["engine"]),
                                     ("数据版本", versions["data"]), ("输入指纹", digest(calculation_input(case))[:16])]
            return {**result, "versions": versions, "input_digest": digest(calculation_input(case))}

    def _calculate(self, case):
        case = calculation_input(case)
        if case.get("kind") == "rail.transfer":
            from liftcalc.crane.transfer import (
                DUAL_LIMIT, RouteTooLong, Transfer, TransferSearchError, chart_rows, plan_transfer,
            )
            from liftcalc.drawing.transfer import sheets

            inputs = Transfer.model_validate(case["transfer"])
            meta = CaseMeta.model_validate(case.get("meta") or {})
            report_id = uuid.uuid4().hex
            self._names[report_id] = _file_stem(meta.project)
            try:
                inputs, result = plan_transfer(inputs, self._repo, diagnostics=True)
            except (TransferSearchError, RouteTooLong) as exc:
                result = {"status": "unplanned", "report_id": report_id, "summary": str(exc),
                          "reasons": list(exc.reasons) if isinstance(exc, TransferSearchError) else []}
                report = transfer_report(inputs, result, (), meta.model_dump())
                with self._lock:
                    self._transfer_sheets = {}
                    self._transfer_report = report_id, report
                return result
            drawings = sheets(inputs, result, meta=meta)
            tokens = [uuid.uuid4().hex for _ in drawings]
            for token in tokens:
                self._names[token] = self._names[report_id]
            previews = [dict(id=token, title=sheet.title, kind=sheet.meta["kind"], svg=to_svg(sheet, margin=0))
                        for token, sheet in zip(tokens, drawings, strict=True)]
            tables = {}
            catalog = {(c.brand, c.model) for c in inputs.cranes}
            documents = {key: self._repo.crane_model(*key).get("source_doc") for key in catalog}
            sources = ["、".join(dict.fromkeys(
                performance_citation(row["source_ref"], documents[c.brand, c.model])
                for row in chart_rows(c, self._repo, tables) if row.get("source_ref")
            )) for c in inputs.cranes]
            report = transfer_report(inputs, result, drawings, meta.model_dump(), sources)
            with self._lock:
                self._transfer_sheets = dict(zip(tokens, drawings, strict=True))
                self._transfer_report = report_id, report
            return {**result, "status": "planned", "report_id": report_id, "poses": inputs.route,
                    "required_clearance": inputs.plan_clearance, "load_limit": DUAL_LIMIT,
                    "stations": [dict(center=c.center, heading=c.heading) for c in inputs.cranes],
                    "configurations": [dict(brand=c.brand, model=c.model, config=c.config, boom=c.boom)
                                       for c in inputs.cranes],
                    "drawings": previews}
        if case.get("kind") != "crane.capability" or case.get("mode", "single") != "single":
            raise ValueError("此工作台仅支持单机")
        if not 0 < float(.9 if case.get('limit') is None else case['limit']) <= 1 or not float(case["payload"]) > 0:
            raise ValueError("吊物质量须为正，负荷率上限须在 (0, 1] 内")
        result = run_case(case, self._repo)
        sheet = elevation_figure(result)
        token = uuid.uuid4().hex
        self._names[token] = _file_stem((case.get("meta") or {}).get("project"))
        with self._lock:
            self._snapshot = token, result, sheet
        return {"id": token, "cap": result.aux["capability"], "warnings": result.warnings,
                "load": result.aux.get("load"),
                "svg": to_svg(sheet, margin=0) if sheet else None,
                "scale": sheet.meta["scale_denom"] if sheet else None}

    def _get(self, token):
        with self._lock:
            if token in self._transfer_sheets:
                return None, self._transfer_sheets[token]
            if not self._snapshot or token != self._snapshot[0]:
                raise ValueError("结果已变更，请重新计算")
            return self._snapshot[1:]

    def dxf(self, token):
        _, sheet = self._get(token)
        if not sheet:
            raise ValueError("无可供核图的表档")
        with TemporaryDirectory() as tmp:
            data = to_dxf(sheet, Path(tmp) / "result.dxf").read_bytes()
        return base64.b64encode(data).decode("ascii")

    def _get_report(self, token):
        from dataclasses import replace
        report = self._original_report(token)
        return replace(report, information=[*report.information, *self._provenance.get(token, [])])

    def _original_report(self, token):
        with self._lock:
            if self._transfer_report and self._transfer_report[0] == token:
                return self._transfer_report[1]
            result, sheet = self._get(token)
        if result is None:
            raise ValueError("请从校核结果打开计算书。")
        return design_report(result, figure=sheet)

    def report(self, token):
        return report_html(self._get_report(token))

    def render(self, token: str, fmt: str) -> tuple[bytes, str]:
        """导出文件的字节内容（原生保存对话框和浏览器下载共用）。"""
        if fmt not in FORMATS:
            raise ValueError("不支持该导出")
        project = self._names.get(token) or "未命名项目"
        if fmt in REPORT_FORMATS:
            name = f"{project}计算书.{fmt}"
        if fmt == "html":
            return self.report(token).encode("utf-8"), name
        if fmt == "docx":
            with TemporaryDirectory() as tmp:
                path = write_report(self._get_report(token), Path(tmp) / "result.docx")
                return path.read_bytes(), name
        _, sheet = self._get(token)
        if not sheet:
            raise ValueError("无可导出的图纸。")
        title = _INVALID_FILE_CHARS.sub("", sheet.title or "").strip().rstrip(". ")[:60]
        name = f"{project}{title or '图'}.{fmt}"
        if fmt == "svg":
            return to_svg(sheet, margin=0).encode("utf-8"), name
        if fmt == "dxf":
            with TemporaryDirectory() as tmp:
                path = to_dxf(sheet, Path(tmp) / "result.dxf")
                return path.read_bytes(), name
        from liftcalc.drawing.png import to_png

        with TemporaryDirectory() as tmp:
            path = to_png(sheet, Path(tmp) / "result.png")
            return path.read_bytes(), name
