Eu preciso conferir se nas rotas de api da wikidados tem algo que se relacione ao envio de voucher de rastreio.

Minha ideia era que a agrocenter tivesse uma tela em que a expedição de ração registraria o destino dos caminhoes, a agrocenter indicaria qual o destino (geocercas cadastradas no sistema de rastreamento de caminhoes WikiDados) e ela devolveria o voucher. Que a Agrocenter iria enviar ao produtor por pubsub

Quero ver se na rota de API indicada tem essa feature ou nao

---
URL="https://api-v2.wikidados.com.br/doc/"
# Credenciais movidas para .env (ver .env.example)
WIKIDADOS_API_KEY="<MOVIDO_PARA_.ENV>"
WIKIDADOS_API_SECRET="<MOVIDO_PARA_.ENV>"

Mova essas credenciais e coloque em uma variavel de ambiente .env e crie um .env.example
Organize essa pasta em um repositorio git
Utilize a skill ponytail neste repositorio
---

Organize uma arquitetura viavel para esse teste com um agente especializado
Trabalhe com testes e Logs estruturados
Controle de Versao git robusto
Construa uma MER/DER dos dados

---
Trabalhe com ambiente de desenvolvimento virtual local (venv)
Construa documentacao rica para que os agentes possam trabalhar da melhor forma (readme, changelogs, ADR)
Construa as regras de negocio que as rotas trabalham aditivamente em um arquivo
---
Construa relatorios executivos, estatisticos descritivos e analiticos, utilize o ELI5 para construir relatorios para a gerencia

---
Esse projeto pode evoluir para outras vertentes
- telemetria
- conferencia de visita em granjas
- SLA
- uptime

---
para o planejamento use a skills de Superpowers, criando backlog e roadmap robusto

---
Temos uma VPS na hostinger
Pouco recurso (1 core e 4gb ram com 50% usado)
Faça tudo pra rodar o deploy em containeres e temos um container de banco Postgres que podemos utilizar. Use o minimo de recurso possivel para ser performatico.
Podemos ao final desse teste fazer uma aplicacao que pode virar um PWA.


