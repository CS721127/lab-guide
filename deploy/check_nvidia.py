"""一次小规模真实连通检查；同一天的重试复用请求编号。"""
from datetime import datetime, timezone
import json
from uuid import NAMESPACE_URL, uuid5

from labguide_api.database import ROOT
from labguide_api.learning import LOCAL_OWNER_ID
from labguide_api.model_budget import call_model
from labguide_api.nvidia import ModelError

if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    identifier = uuid5(NAMESPACE_URL, f"labguide:nvidia-connectivity:{now.date()}")
    report = {"checked_at": now.isoformat(), "request_id": str(identifier), "provider": "NVIDIA"}
    try:
        result = call_model(LOCAL_OWNER_ID, [{"role":"user", "content":"请只输出 OK。"}],
                            request_id=identifier, max_tokens=256)
        report.update(status="completed", model=result["model"], content=result["content"],
                      usage=result["usage"], duration_ms=result["duration_ms"])
    except ModelError as error:
        report.update(status="failed", error_code=error.code)
    target = ROOT / "docs/reports" / f"nvidia-connectivity-{now.date()}.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
