# Termos de uso — VOX Videos

Ao instalar e usar o VOX Videos você concorda com o que está escrito aqui.
É curto de propósito.

---

## 1. O que você recebe

Uma licença de uso do editor, pessoal e não exclusiva, para o número de
computadores combinado na sua compra.

Você **pode**:

- usar o editor para trabalho pago, de clientes, ou para o seu próprio
  conteúdo, sem limite de vídeos e sem pagar nada por vídeo exportado;
- instalar em outro computador seu, dentro do número contratado;
- fazer cópia de segurança da pasta.

Você **não pode**:

- revender, alugar, sublicenciar ou redistribuir o editor;
- repassar a sua chave de licença a terceiros;
- tentar remover a verificação de licença.

## 2. Os vídeos são seus

Tudo que você produz com o editor é seu. Não reivindicamos nenhum direito
sobre o seu conteúdo, e não cobramos participação sobre o que você fizer
com ele.

## 3. Seus arquivos não saem do seu computador

O editor roda inteiramente na sua máquina. Transcrição, recorte, legenda e
renderização são locais. **Nenhum quadro do seu vídeo é enviado para a
internet.**

Não coletamos dados de uso, não há telemetria, não há conta para criar.

### Quando você usa a inteligência artificial

O chat e a edição automática são opcionais e exigem uma chave de API **sua**.
Quando você os usa, saem do seu computador para o provedor de IA:

- a transcrição do áudio, em texto;
- a duração do vídeo e o estado da edição (estilo, cortes, elementos).

**O arquivo de vídeo e o áudio nunca são enviados.**

Essa comunicação é entre você e o provedor, sob os termos e a política de
privacidade **dele**. Não intermediamos, não vemos o conteúdo, e o uso é
cobrado diretamente na sua conta. Não temos servidor nessa conversa.

Sua chave fica no cofre de credenciais do sistema operacional e nunca é
transmitida para nós.

O modo **Editar com IA** (powered by Claude) é um agente que roda no seu
computador com essa mesma chave. Além do que vai ao provedor de IA, ele pode,
a seu pedido, pesquisar na internet e baixar imagens para a pasta do projeto;
cada imagem fica registrada com origem, endereço, licença informada e data em
`midia/assets.json`. O agente não executa comandos no seu computador e só lê
a pasta do projeto aberto e a pasta de skills do editor. Não há login em
conta de terceiros: a única credencial é a sua chave de API.

Os **motion graphics** (títulos animados, lower thirds, contadores, cards)
usam o Remotion, um software de terceiros que **não vem com o VOX**. Se você
quiser esses efeitos, ative-os em Configuração → Motion graphics: o VOX
mostra o aviso de licença da Remotion (gratuita para pessoa física e empresa
de até 3 pessoas; empresas maiores compram o plano "Remotion for Automators"
direto da Remotion, cobrado por render) e, só depois do seu aceite, baixa e
instala no seu computador o Node.js, os pacotes do Remotion e o Chrome
Headless Shell (cerca de 220 MB de download). A licença é sua, com a
Remotion; o VOX não a paga nem a revende. Se tiver uma chave do plano pago,
cole-a ali: cada render a envia ao remotion.pro junto com o tipo do evento e
se deu certo, e nada do seu vídeo. Sem chave, os renders vão como licença
gratuita. "Desativar e remover" apaga tudo o que foi baixado. Sem ativar, ou
se o download ou o render falhar, o VOX funciona normalmente: os efeitos não
aparecem, o chat não os oferece e a exportação avisa o que ficou de fora.

## 4. O que o editor não faz

Software livre de defeitos não existe. O editor é fornecido **como está**.

Em especial, estas funções **não existem** nesta versão, e dizemos isso antes
da compra:

- reiluminação da pessoa conforme o cenário (exige placa NVIDIA);
- trilha musical de fundo;
- kit de marca;
- zoom aplicado a um trecho específico (o zoom é do vídeo inteiro);
- marcação manual de uma palavra para destaque (o destaque é automático).

A qualidade e a velocidade da exportação dependem do seu computador. Sem
placa de vídeo dedicada, o recorte do fundo pode levar vários minutos por
minuto de vídeo.

## 5. Limite de responsabilidade

Na medida permitida em lei, nossa responsabilidade total por qualquer
reclamação relacionada ao editor fica limitada ao valor que você pagou por
ele.

Não respondemos por perda de arquivos, prejuízo indireto, lucro cessante ou
prazo perdido. **Mantenha cópia de segurança dos seus vídeos originais.** O
editor nunca altera o arquivo de origem — ele sempre escreve em `renders/` —
mas cópia de segurança é responsabilidade sua de qualquer forma.

## 6. Componentes de terceiros

O editor acompanha software livre de outras pessoas, cada um sob a própria
licença. Veja [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md). Esses
componentes seguem as licenças deles, não estas condições.

## 7. Suporte e atualizações

Suporte e atualizações são os combinados na sua compra. Correções de defeito
não custam a mais dentro do período contratado.

## 8. Encerramento

A licença termina se estas condições forem descumpridas. Ao terminar, apague
a pasta do editor. Os vídeos que você já produziu continuam seus.

## 9. Lei aplicável

Lei brasileira. Foro da comarca do fornecedor, salvo disposição legal em
contrário aplicável a consumidores.

---

Dúvida sobre qualquer ponto: fale com quem lhe forneceu o editor **antes** de
instalar.
