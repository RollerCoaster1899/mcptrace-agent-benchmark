# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |

## Reporting a Vulnerability

This project is a research benchmark and does not handle real
infrastructure. If you discover a vulnerability:

1. Do not open a public issue.
2. Contact the maintainers via the repository's security advisory
   feature on GitHub.
3. Provide a description of the vulnerability and steps to reproduce.

## Security Considerations

### Hook Pipeline

The hook pipeline provides client-side safety enforcement for
LLM-based agents. It is not a security boundary for production
deployments. Key limitations:

- The MCP server runs on stdio within the same process boundary
- `simulate_command` is explicitly a dry run and never executes
- Injection detection patterns are not exhaustive
- The pipeline does not protect against MCP server compromise

### API Keys

- DeepSeek API keys are read from the `DEEPSEEK_API_KEY` env var
- Never commit `.env` files or API keys to version control
- Use `.env.example` for placeholder values only

### Synthetic Data

All scenario data is synthetic. No real infrastructure, credentials,
or logs are included in the repository.

### Dependency Management

- Dependencies are pinned in pyproject.toml
- `pip-audit` is run in CI to detect known vulnerabilities
- Lock files should be generated for reproducible builds
