"""Versioned interchange. Drafts may contain blank fields; calculations must be complete."""
from copy import deepcopy
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from liftcalc.crane.transfer import Transfer
from liftcalc.services.cases import CapabilityCase, CaseMeta

API_VERSION = 1
PROJECT_VERSION = 1


class RailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["rail.transfer"]
    transfer: Transfer
    meta: CaseMeta = Field(default_factory=CaseMeta)


class SingleInput(CapabilityCase):
    mode: Literal["single"] = "single"


class Editor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["home", "single", "dual"]
    meta: CaseMeta = Field(default_factory=CaseMeta)
    single: dict = Field(default_factory=dict)
    dual: dict | None = None


class Project(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["liftcalc-project"] = "liftcalc-project"
    version: Literal[1] = PROJECT_VERSION
    editor: Editor | None = None
    case: RailInput | SingleInput | None = Field(default=None, discriminator="kind")
    sources: dict = Field(default_factory=dict)
    fromSample: bool = False

    @model_validator(mode="after")
    def one_content(self):
        if (self.editor is None) == (self.case is None):
            raise ValueError("工程须包含一份草稿或一份计算输入")
        return self


def migrate_case(data: dict) -> dict:
    """Wrap legacy input without filling in optional engineering values or mutating it."""
    obj = deepcopy(data)
    if obj.get("format") == "cosco-hoist-1":
        obj.update(format="liftcalc-project", version=PROJECT_VERSION)
        dual = obj.get("editor", {}).get("dual")
        if isinstance(dual, dict) and not dual.get("mode"):
            dual["mode"] = "direct"
    elif "format" not in obj:
        obj = dict(format="liftcalc-project", version=PROJECT_VERSION, case=obj)
    elif obj.get("format") != "liftcalc-project" or obj.get("version") != PROJECT_VERSION:
        raise ValueError("工程文件版本不受支持，请使用匹配的软件打开。")
    Project.model_validate(obj)
    return obj


def calculation_input(data: dict) -> dict:
    if "format" not in data:
        return data
    obj = migrate_case(data)
    if not obj.get("case"):
        raise ValueError("这是编辑草稿，请先在工作台确认参数后计算。")
    return obj["case"]
