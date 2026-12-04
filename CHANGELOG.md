# Changelog

Todas as mudanças notáveis deste projeto serão documentadas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Added
- Bootstrap do repositório Git com `.gitignore` protegendo `.env`, `.venv/` e `.agents/`.
- Migração das credenciais WikiDados para `.env` e criação de `.env.example`.
- Cliente Python minimalista (`src/wikidados/client.py`, stdlib `urllib.request`) seguindo disciplina Ponytail.
- Logs estruturados em JSON com mascaramento automático de credenciais (`src/wikidados/logging_config.py`).
- Smoke test gentil de leitura única (`python -m wikidados.probe`) e suíte de testes unitários (`tests/`).
- Documentação para agentes (`AGENTS.md`, `README.md`), catálogo aditivo de regras de negócio (`docs/REGRAS_NEGOCIO_ROTAS.md`), MER/DER (`docs/MER_DER.md`), ADRs (`0001`, `0002`) e planejamento Superpowers (`docs/superpowers/`).
- Base Docker enxuta (`Dockerfile` Alpine + `docker-compose.yml` com limite de 128 MB RAM).
