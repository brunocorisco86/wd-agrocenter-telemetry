# Roteiro & Prompts no NotebookLM para a Reunião de Segunda-Feira

Suba o arquivo `03-demonstracao-limitacoes-voucher-wikidados-reuniao.md` (junto com `01-arquitetura-e-rotas-api-notebooklm.md`) no **NotebookLM**.

---

## Prompt 1 — Infográfico Comparativo (Principal para a Reunião)
> "Crie um infográfico comparativo em português do Brasil intitulado 'Por que a WikiDados não atende ao Voucher Mobile do Produtor'. Divida em dois lados: à esquerda 'WikiDados Nativo (26 rotas de API)' destacando que não há rota de voucher, não gera link público, exige login corporativo e não funciona em fluxo mobile do produtor; à direita 'Solução PWA C.Vale Agrocenter' destacando link público de 1 clique (/r/token), múltiplos aviários integrados ao MTech, expiração automática (24h / retorno à fábrica), LGPD e custo zero de licença extra (~43 MB RAM)."

## Prompt 2 — Apresentação de Slides (6 Slides para Segunda-Feira)
> "Gere o roteiro de uma apresentação executiva de 6 slides em português do Brasil para reunião de segunda-feira demonstrando: Slide 1 - O Desafio (levar rastreio ao produtor no celular); Slide 2 - Auditoria da API WikiDados v2 (0 rotas de voucher nas 26 existentes); Slide 3 - Limitações do recurso POST /entrega_sequenciada e impossibilidade de uso mobile nativo pelo produtor; Slide 4 - A Solução C.Vale (Webhook + PWA Mobile-First + Multi-Aviários MTech); Slide 5 - Benefícios Operacionais Extras (Balanças, Fila do Pátio, Rodagem, POIs, KMZ); Slide 6 - Segurança, LGPD e Baixíssimo Custo (43 MB RAM)."

## Prompt 3 — Respostas Rápidas para Perguntas da Diretoria (FAQ)
> "Com base nas fontes, liste as 5 perguntas mais prováveis da diretoria na reunião de segunda-feira sobre não usar um voucher direto da WikiDados e forneça respostas curtas, técnicas e objetivas com base nos fatos da auditoria."
