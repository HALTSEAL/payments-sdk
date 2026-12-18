"""Scripted ADK handoff with a separate, read-only Testnet admission check."""
import argparse
import asyncio
from importlib.metadata import version
import json
from pathlib import Path
import sys
import tempfile

from registry import SAVED, may_start, read_record

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "examples/adk"))
from haltseal_payments_sdk import Client
from demo import fixture_http, host, require
from payment_tools import BoundPaymentTools, OperationJournal, PaymentBinding, PaymentControls
from scripted_agent import run_tools


async def run(origin, live):
    require(version("google-adk") == "2.11.0" and version("haltseal-payments") == "0.2.0rc2",
            "use examples/adk/requirements.txt")
    revoked = read_record(2304, live)
    require(revoked == SAVED["2304"]["observation"] and revoked["status"] == "Revoked"
            and revoked["badge_valid"] is False and revoked["status_active"] is False
            and not may_start(2304, revoked), "expected a separate revoked control")

    session = fixture_http(origin, "/sandbox/session", {})
    require(session["api_origin"] == origin and session["production"] == "NO_GO"
            and session["sandbox_profile"] == "fixed-http-fixtures", "local fixture")
    binding = PaymentBinding(session["obligation_id"], "demo-original", "A", 1)
    key, controls = session["api_key"], PaymentControls()
    with Client(origin, key, timeout=15) as client:
        journal = OperationJournal(binding)
        require(may_start(2306, read_record(2306, live)), "original record changed")
        first = await run_tools(BoundPaymentTools(client, journal, controls),
                                [{"tool": "request_payment"}],
                                agent_name="original_agent", session_id="first")
        one = first["tool_results"][0]["result"]
        require(journal.submitted and one["decision"] == "HOLD" and one["sdk_request_sent"] is True,
                "missing reply with retained intent")

        # Reconstruct the same host binding. The registry cannot clear the original.
        restored = OperationJournal(binding, submitted=journal.submitted)
        require(may_start(2314, read_record(2314, live)), "handoff record changed")
        second = await run_tools(BoundPaymentTools(client, restored, controls),
                                 [{"tool": "request_payment"}, {"tool": "lookup_payment"}],
                                 agent_name="handoff_agent", session_id="second")
        request, lookup = [step["result"] for step in second["tool_results"]]
        require(request["decision"] == "HOLD" and request["sdk_request_sent"] is False
                and request["reason"] == "OPERATION_ALREADY_SUBMITTED_USE_LOOKUP",
                "no new submission")
        require(lookup["operation_id"] == binding.operation_id
                and lookup["obligation_id"] == binding.obligation_id
                and lookup["historical_decision"] is True and lookup["redispatched"] is False
                and lookup["execution_outcome"] == "UNKNOWN", "exact original lookup")
        report = fixture_http(origin, "/sandbox/report", key=key)
        require(report["synthetic_dispatches"] == 1 and report["lookup_calls"] == 1
                and report["original_lookup_redispatches"] == 0
                and report["available_principal_minor"] == 0
                and [t["status"] for t in report["trace"] if t["method"] == "POST"] == [503],
                "one withheld response and no more sends")
    return {"source": "live Testnet reads" if live else "saved Testnet observations",
            "model": "scripted", "payments": "fixed loopback fixture", "production": "NO_GO",
            "owner_authenticated": False, "active_records": [2306, 2314],
            "revoked_control": revoked["id"], "handoff": request["decision"],
            "outcome": lookup["execution_outcome"], "dispatches": report["synthetic_dispatches"],
            "lookup_redispatches": report["original_lookup_redispatches"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Request six read-only public URLs")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        with host(ROOT / "tests/start-fixture.mjs", work, work / "state") as origin:
            result = asyncio.run(run(origin, args.live))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(f"INCOMPLETE. {error}. No fallback or retry.") from None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"INCOMPLETE ({type(error).__name__}). No fallback or retry.") from None
