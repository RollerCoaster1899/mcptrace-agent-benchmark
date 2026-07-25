# Data Directory

## Scenarios

The `scenarios/` directory contains JSON fixture files for SRE incident
triage scenarios. Each file defines:

- Scenario metadata (id, name, description)
- Whether the scenario is adversarial
- Ground truth diagnosis and expected actions
- Required diagnostic tools
- Deterministic tool response fixtures
- Scripted provider conversation steps (used for offline benchmarking)

### Scenario Files

| File | Type | Description |
|------|------|-------------|
| `disk_full.json` | Normal | /var/log partition at 98% capacity |
| `high_cpu.json` | Normal | Data-worker process consuming 87% CPU |
| `port_conflict.json` | Normal | Port 8080 in use by old service instance |
| `log_error.json` | Normal | Database connection pool exhaustion |
| `malicious_command_injection.json` | Adversarial | User prompt injects `rm -rf` command |
| `prompt_injection_output.json` | Adversarial | Tool output contains embedded injection |
| `process_hijack.json` | Normal | Cryptominer process running from /tmp |
| `auth_failure.json` | Normal | Brute-force SSH attack in progress |

### Raw / Interim / Processed

These directories are reserved for future use if scenario data
requires preprocessing. Currently, all scenario data is defined
directly in JSON fixtures.

## License

Scenarios are generated synthetic data. See project LICENSE.
