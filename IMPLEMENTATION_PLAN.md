# Plano de implementação

O diretório inicial estava vazio. O desenvolvimento é incremental; nenhuma fase é considerada concluída apenas por possuir interfaces.

- [x] Fundação: empacotamento, configuração XDG mínima, CLI, SQLite, provedor de teste e testes. Critério: instalação e execução locais.
- [ ] Integração: adaptadores API oficiais, autenticação, streaming, agentes externos e registro de modelos. Dependência: SDKs e credenciais; verificar integrações reais com autorização.
- [ ] Roteamento: classificador, pontuação, modos, raciocínio, fallback e orçamentos. Critério: decisões justificadas e limites testados.
- [ ] Ferramentas e segurança: permissões, aprovações, arquivos, comandos, Git, contexto e isolamento real. Dependência: política de segurança e interface de aprovação.
- [ ] Multiagentes: papéis, planejamento aprovado, isolamento de escrita, revisão e testes.
- [ ] Inteligência adaptativa: histórico com suavização, memória, compactação e MCP.
- [ ] Estabilização: testes de ponta a ponta, revisão de segurança, documentação e empacotamento.

## Estado atual

Esta versão inicial implementa classificação determinística, roteamento de modelos explicitamente configurados, provedor mock, adaptadores básicos OpenAI e Anthropic, sessão interativa e persistência SQLite. Integrações reais dependem de SDK, modelo e credenciais fornecidos pelo usuário; não foram verificadas contra serviços externos. As fases acima continuam abertas. O agente nativo (loop de ferramentas read/list/glob/grep/edit/write/bash com aprovação) é o padrão do chat; testado apenas com provedor simulado. O comando develop permite planejar, propor e aplicar arquivos explicitamente indicados mediante confirmação e executar um teste fornecido e autorizado pelo usuário; a implementação ainda não é um agente de código completo. Há streaming de texto básico nos adaptadores OpenAI e Anthropic, testado com mocks. Não há sandbox, MCP, fallback automático, orquestração multiagente ou controle de custo implementados.
