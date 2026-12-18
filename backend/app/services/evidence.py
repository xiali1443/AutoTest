"""Immutable execution provenance and canonical report semantics."""
from __future__ import annotations
import hashlib
import json
from copy import deepcopy
from collections import Counter
from sqlalchemy import select
from app.models.entities import Result

ASSERTION={"passed","failed"}
RESULT_STATUSES=ASSERTION|{"error","cancelled"}

def canonical_hash(value):
    text=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def identity(snapshot):
    if not snapshot: return None
    script=snapshot.get("script_ref");rev=snapshot.get("assertion_revision")
    if not isinstance(script,str) or not script or not isinstance(rev,str) or len(rev)!=64 or any(c not in "0123456789abcdef" for c in rev): return None
    return script,rev

def registered_snapshot(case,catalogue):
    metadata=catalogue.get(case["script_ref"])
    if not metadata or not identity(metadata): raise ValueError("注册脚本缺失断言版本标识")
    return dict(deepcopy(case),assertion_revision=metadata["assertion_revision"],assertion_version=metadata.get("assertion_version"),assertion_expected=deepcopy(metadata.get("expected")),engine_semantics_version=metadata.get("engine_semantics_version"))

def validate_snapshot(snapshot,catalogue):
    original=identity(snapshot);actual=identity(catalogue.get(snapshot.get("script_ref")))
    if not original or original!=actual: raise ValueError(f"用例 {snapshot.get('id','?')} 的原始断言版本不可用；请显式选择最新版本执行。")

def snapshot_map(run):
    return {case["id"]:case for case in run.snapshots or []}

def report_stats(planned,rows):
    counts=Counter(row["status"] for row in rows)
    executed=len(rows); asserted=counts["passed"]+counts["failed"]
    return {"planned":planned,"executed":executed,"asserted":asserted,"passed":counts["passed"],"failed":counts["failed"],"cancelled":counts["cancelled"],"error":counts["error"],"not_run":max(0,planned-executed),"pass_rate":round(100*counts["passed"]/asserted,2) if asserted else None,"completion_rate":round(100*executed/planned,2) if planned else 0.0}

def result_map(session,run_id):
    from app.repositories.database import serialize
    return {row.case_id:serialize(row,("id",)) for row in session.scalars(select(Result).where(Result.run_id==run_id).order_by(Result.id))}

def compare_identity(left_snapshot,right_snapshot,left_result=None,right_result=None):
    left=identity(left_snapshot);right=identity(right_snapshot)
    if not left or not right: return False,"缺少可核实的历史断言版本"
    if left[0]!=right[0]: return False,"注册脚本不同"
    if left[1]!=right[1]: return False,"断言版本不同"
    for snap,result in ((left,left_result),(right,right_result)):
        if result is not None and identity(result)!=snap: return False,"执行结果未验证与任务快照的断言身份一致"
    return True,"相同注册脚本及断言版本"

def compare_item(cid,ls,rs,a,b):
    lstatus=a["status"] if a else ("not_run" if ls else "not_selected")
    rstatus=b["status"] if b else ("not_run" if rs else "not_selected")
    comparable=False
    if ls is None or rs is None:
        change="added" if ls is None else "removed"
        reason="用例未进入左侧执行计划" if ls is None else "用例未进入右侧执行计划"
    else:
        comparable,reason=compare_identity(ls,rs,a,b)
        if not comparable: change="not_comparable"
        elif "not_run" in {lstatus,rstatus}: change="not_run";reason+="；至少一侧未执行"
        elif "error" in {lstatus,rstatus}: change="error";reason+="；至少一侧为基础设施错误"
        elif "cancelled" in {lstatus,rstatus}: change="cancelled";reason+="；至少一侧已取消"
        elif lstatus=="failed" and rstatus=="passed": change="fixed"
        elif lstatus=="passed" and rstatus=="failed": change="regression"
        elif lstatus==rstatus: change="unchanged"
        else: change="changed"
    return {"case_id":cid,"left":a,"right":b,"left_snapshot":ls,"right_snapshot":rs,"left_status":lstatus,"right_status":rstatus,"comparable":comparable,"reason":reason,"change":change}
