# Can a registered agent pay again?

Two scripted Google ADK sessions share one simulated payment. Both public
registration records pass. The second session still gets `HOLD`. The host
retained the original submission and looks it up without resending it.

## Replay the handoff

Use a source checkout, Python 3.12 and Node 22 or later. The dependencies are
the same as the [base ADK example](../adk/README.md). From the repository root,
with a virtual environment active, run these commands.

```sh
python -m pip install -r examples/adk/requirements.txt
python -m unittest discover -s examples/concordium -v
python examples/concordium/handoff.py
```

After installation, the default run reads the saved observations and sends
HTTP requests only to the local SDK fixture. It needs no model key or wallet.
The expected output includes `handoff: HOLD`, `outcome: UNKNOWN`,
`dispatches: 1` and `lookup_redispatches: 0`. The example stops before closure.
It does not replay the separate replacement race in the full ADK example.

## Optional live checks

```sh
python examples/concordium/handoff.py --live
```

This reads the [badge service and registry index](https://docs.concordium.com/en/mainnet/technical-reference/agent-registry/mcp-service.html)
for three fixed third-party Testnet examples, two public queries per record.
No invoice, wallet credentials or payment instructions go to those services.
If a check fails, a response is incomplete or an observation changes, the
live run stops. It never switches back to the saved data.

## What to inspect

| Input | Result in the 18 December 2026 observations |
| --- | --- |
| [#2304](https://agent-registry-indexer.concordium.com/agents/2304/history?network=testnet) | The card hash matched but the registration was revoked. This control stops before session entry. |
| [#2306](https://agent-registry-indexer.concordium.com/agents/2306?network=testnet) | Active. The local fixture records one synthetic USD 10 dispatch and withholds the reply. |
| [#2314](https://agent-registry-indexer.concordium.com/agents/2314?network=testnet) | Active. A new session restores the host journal for the same operation. The original is still unresolved. |

These are three different registrations. The local test that changes only
the status of #2314 is a hypothetical control. The recorded fields include
digests for comparing owner and card references. They cannot establish who
controls a caller, prove live status offline or grant spending authority.

The registry check determines whether the scripted session may start.
The host journal determines whether it can request another send. The public
records are test inputs. No endorsement, owner participation or adoption
is claimed. No on-chain writes, external payments or production qualification.
Production remains `NO_GO`.
