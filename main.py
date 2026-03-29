from __future__ import annotations

from typing import Any, Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from mcp.server.fastmcp import FastMCP
from datetime import datetime, timezone, timedelta 

mcp: FastMCP[Any] = FastMCP("Joseph AWS Observability MCP", json_response=True)


def _aws_error(e: Exception) -> dict[str, Any]:
    # Normalize AWS exceptions into clean JSON for the model/inspector
    if isinstance(e, ClientError):
        err = e.response.get("Error", {})
        return {
            "ok": False,
            "error_type": "ClientError",
            "code": err.get("Code"),
            "message": err.get("Message"),
        }
    if isinstance(e, BotoCoreError):
        return {"ok": False, "error_type": "BotoCoreError", "message": str(e)}
    return {"ok": False, "error_type": type(e).__name__, "message": str(e)}


def _session(profile: Optional[str], region: Optional[str]):
    kwargs = {}
    if profile:
        kwargs["profile_name"] = profile
    sess = boto3.Session(**kwargs)
    # If region is None, boto3 will use env/config defaults.
    return sess, (region or sess.region_name or "us-east-1")


@mcp.tool()
def aws_whoami(profile: Optional[str] = None, region: Optional[str] = None) -> dict[str, Any]:
    """
    Return the current AWS identity (account, arn, user/role).
    Uses STS GetCallerIdentity. Read-only.
    """
    try:
        sess, resolved_region = _session(profile, region)
        sts = sess.client("sts", region_name=resolved_region)
        ident = sts.get_caller_identity()
        return {"ok": True, "region": resolved_region, "identity": ident}
    except Exception as e:
        return _aws_error(e)


@mcp.tool()
def list_lambda_functions(
    prefix: Optional[str] = None,
    max_items: int = 50,
    profile: Optional[str] = None,
    region: Optional[str] = None,
) -> dict[str, Any]:
    """List AWS Lambda functions (name, runtime, last modified).
    Optional prefix filter. Read-only.
    """
    try:
        if max_items < 1 or max_items > 200:
            return {"ok": False, "error": "ValiidationError", "message": "max_items must be 1..200"}
        sess, resolved_region = _session(profile, region)
        lam = sess.client("lambda", region_name=resolved_region)
        
        paginator = lam.get_paginator("list_functions")
        items: list[dict[str, Any]] = []
        
        for page in paginator.paginate(PaginationConfig={"PageSize": 50}):
            for fn in page.get("Functions", []):
                name = fn.get("FunctionName" , "")
                if prefix and not name.startswith(prefix):
                    continue
                items.append(
                    {
                        "function_name": name,
                        "runtime": fn.get("Runtime"),
                        "last_modified": fn.get("LastModified"),
                        "state": fn.get("State"),
                    }
                )
                if len(items) >= max_items:
                    break
            if len(items) >= max_items:
                break
        return {"ok": True, "region": resolved_region, "count": len(items), "functions": items}
    except Exception as e:
        return _aws_error(e)

@mcp.tool()
def cloudwatch_log_tail(
    log_group: str,
    minutes: int = 10,
    limit: int = 50,
    log_stream_prefix: Optional[str] = None,
    profile: Optional[str] = None,
    region: Optional[str] = None,
) -> dict[str, Any]:
    """
    Tail CloudWatch Logs from the last N minutes.
    Uses FilterLogEvents (read-only).
    """
    try:
        if not log_group or not log_group.startswith("/"):
            return {"ok": False, "error_type": "ValidationError", "message": "log_group must start with '/'"}
        if minutes < 1 or minutes > 1440:
            return {"ok": False, "error_type": "ValidationError", "message": "minutes must be 1..1440"}
        if limit < 1 or limit > 200:
            return {"ok": False, "error_type": "ValidationError", "message": "limit must be 1..200"}

        sess, resolved_region = _session(profile, region)
        logs = sess.client("logs", region_name=resolved_region)

        end = datetime.now(timezone.utc)
        start = end - timedelta(minutes=minutes)

        kwargs: dict[str, Any] = {
            "logGroupName": log_group,
            "startTime": int(start.timestamp() * 1000),
            "endTime": int(end.timestamp() * 1000),
            "limit": limit,
        }
        if log_stream_prefix:
            # FilterLogEvents supports logStreamNamePrefix
            kwargs["logStreamNamePrefix"] = log_stream_prefix

        resp = logs.filter_log_events(**kwargs)
        events = resp.get("events", [])

        simplified = [
            {
                "timestamp": e.get("timestamp"),
                "ingestion_time": e.get("ingestionTime"),
                "log_stream": e.get("logStreamName"),
                "message": (e.get("message") or "").rstrip(),
            }
            for e in events
        ]

        return {
            "ok": True,
            "region": resolved_region,
            "log_group": log_group,
            "window_minutes": minutes,
            "returned": len(simplified),
            "events": simplified,
        }
    except Exception as e:
        return _aws_error(e)

@mcp.tool()
def describe_alb_target_health(
    target_group_arn: str,
    profile: Optional[str] = None,
    region: Optional[str] = None,
) -> dict[str, Any]:
    """
      Describe ALB/NLB target health for a target group ARN (ELBv2).
      Read-only.
      """
    try:
        if not target_group_arn.startswith("arn:aws:elasticloadbalancing:"):
            return {"ok": False, "error_type": "ValidationError", "message": "target_group_arn looks invalid"}

        sess, resolved_region = _session(profile, region)
        elb = sess.client("elbv2", region_name=resolved_region)

        resp = elb.describe_target_health(TargetGroupArn=target_group_arn)
        descs = resp.get("TargetHealthDescriptions", [])

        simplified = []
        for d in descs:
            t = d.get("Target", {})
            th = d.get("TargetHealth", {})
            simplified.append(
                {
                    "id": t.get("Id"),
                    "port": t.get("Port"),
                    "availability_zone": t.get("AvailabilityZone"),
                    "state": th.get("State"),
                    "reason": th.get("Reason"),
                    "description": th.get("Description"),
                }
            )

        return {"ok": True, "region": resolved_region, "count": len(simplified), "targets": simplified}
    except Exception as e:
        return _aws_error(e)


if __name__ == "__main__":
    mcp.run(transport="stdio")