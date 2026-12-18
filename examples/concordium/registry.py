"""Read three public examples or replay their recorded fields. No owner authentication."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from http.client import HTTPException
from urllib.request import HTTPRedirectHandler, build_opener

SAVED = json.loads(Path(__file__).with_name("observations.json").read_text(encoding="utf-8"))
CHAIN = "ccd:4221332d34e1694168c2a0c0b3fd0f27"
CONTRACTS = {"cis8004": "12802,0", "cis8": "12801,0"}
REQUIRED = (
    "on_chain_agent_found", "has_agent_uri", "card_fetched", "hash_matches_on_chain",
    "badge_present", "badge_well_formed", "token_address_matches", "owner_matches",
    "contracts_match", "verify_present", "extension_conformant", "verification_present",
    "verify_url_matches",
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read_json(url):
    with build_opener(NoRedirect).open(url, timeout=15) as response:
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError("Expected a JSON response")
        return json.loads(response.read(262144))


def project(badge, index):
    """Require two agreeing service responses. Keep no raw account or card URL."""
    agent, chain = index["agent"], badge["on_chain"]
    checks, expected = badge["checks"], badge["expected"]
    if not all((
        badge["network"] == index["network"] == agent["network"] == "testnet",
        expected["chain"] == CHAIN, expected["contracts"] == CONTRACTS,
        type(badge["token_id"]) is int, badge["token_id"] == agent["token_id"],
        badge["http_status"] == 200, agent["status"] == chain["status"],
        chain["owner_account"] == agent["owner_account"],
        badge["agent_uri"] == chain["agent_uri"] == agent["agent_uri"],
        badge["card_sha256"] == chain["metadata_hash_hex"] == agent["metadata_hash_hex"],
        all(checks[k] is True for k in REQUIRED),
    )):
        raise ValueError("Unexpected registry evidence")
    return {
        "id": badge["token_id"], "badge": badge["token_address"],
        "owner_digest": hashlib.sha256(agent["owner_account"].encode()).hexdigest(),
        "uri_digest": hashlib.sha256(agent["agent_uri"].encode()).hexdigest(),
        "card_digest": badge["card_sha256"], "status": agent["status"],
        "status_active": checks["status_active"], "badge_valid": badge["badge_valid"],
        "issue_fields": [issue["field"] for issue in badge["issues"]],
    }


def read_record(token, live=False):
    expected = SAVED[str(token)]["observation"]
    if not live:
        return deepcopy(expected)
    urls = ("https://agent-registry-mcp.concordium.com/v1/check-badge/"
            + expected["badge"] + "?network=testnet",
            f"https://agent-registry-indexer.concordium.com/agents/{token}?network=testnet")
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            badge, index = pool.map(read_json, urls)
        return project(badge, index)
    except (OSError, HTTPException, TypeError, ValueError, KeyError, AttributeError) as exc:
        raise RuntimeError(f"Cannot verify Testnet record {token} ({type(exc).__name__})") from exc


def may_start(token, observation):
    """Example admission to a scripted session only. No payment rights follow."""
    expected = SAVED[str(token)]["observation"]
    return (isinstance(observation, dict)
            and observation.get("status") == "Active"
            and observation.get("status_active") is True
            and observation.get("badge_valid") is True
            and observation.get("issue_fields") == []
            and observation == expected)
