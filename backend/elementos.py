"""Catalogo de elementos graficos.

Os desenhos sao do Lucide (licenca ISC, uso comercial liberado), guardados
como SVG de TRACO -- a cor e a espessura nao estao fixadas no arquivo, entao
da para recolorir e redimensionar sem perder qualidade. Por isso SVG e nao
PNG pronto.

As categorias sao minhas, montadas a partir dos icones que existem. O pedido
original citava uma skill "elementos-graficos-video" com um catalogo pronto;
ela nao existe nesta maquina, entao este catalogo e uma proposta -- e esta
aqui para ser revista, nao para passar por algo que veio de outro lugar.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import caminhos  # noqa: E402

PASTA = caminhos.ICONES

CATEGORIAS = [
    {
        "id": "identidade",
        "nome": "Identidade",
        "descricao": "Quem fala e onde encontrar.",
        "itens": ["instagram", "youtube", "user", "users", "crown", "award",
                  "shield-check", "star"],
    },
    {
        "id": "impacto",
        "nome": "Texto de impacto",
        "descricao": "Marcam a frase forte. Use pouco, senão perde o efeito.",
        "itens": ["flame", "zap", "sparkles", "rocket", "target",
                  "trending-up", "trending-down"],
    },
    {
        "id": "explicativos",
        "nome": "Explicativos",
        "descricao": "Sinalizam que vem informação.",
        "itens": ["lightbulb", "brain", "book-open", "file-text",
                  "clipboard-check", "info", "search"],
    },
    {
        "id": "ilustrativos",
        "nome": "Ilustrativos",
        "descricao": "Representam o assunto: direito, dinheiro, prazo.",
        "itens": ["scale", "gavel", "shield", "lock", "clock", "timer",
                  "calendar", "coins", "wallet", "credit-card", "banknote",
                  "dollar-sign", "percent", "gift"],
    },
    {
        "id": "engajamento",
        "nome": "Engajamento",
        "descricao": "Pedem a ação: curtir, comentar, compartilhar.",
        "itens": ["heart", "thumbs-up", "bell", "bell-ring", "message-circle",
                  "share-2", "send", "eye", "play", "circle-play", "hand"],
    },
    {
        "id": "composicao",
        "nome": "Composição",
        "descricao": "Setas e sinais que apontam e organizam.",
        "itens": ["arrow-right", "arrow-left", "arrow-up", "arrow-down",
                  "arrow-up-right", "chevron-right", "move-right", "check",
                  "x", "plus", "minus", "circle-x", "quote", "map-pin",
                  "phone", "mail", "pause", "eye-off"],
    },
]

# Nomes em portugues para a busca encontrar pelo que a pessoa pensa, nao pelo
# nome em ingles do arquivo.
BUSCA = {
    "flame": "fogo urgente quente viral", "zap": "raio energia rapido choque",
    "sparkles": "brilho magia novo especial", "rocket": "foguete crescer lancar",
    "target": "alvo meta objetivo foco", "trending-up": "subir crescer alta grafico",
    "trending-down": "cair queda baixa grafico", "lightbulb": "ideia dica luz sacada",
    "brain": "cerebro mente inteligencia", "book-open": "livro estudo ler aprender",
    "file-text": "documento papel processo peticao", "clipboard-check": "checklist conferido",
    "info": "informacao aviso detalhe", "search": "busca procurar pesquisa lupa",
    "scale": "balanca justica direito juridico", "gavel": "martelo juiz tribunal sentenca",
    "shield": "escudo protecao seguranca", "shield-check": "protegido garantido seguro",
    "lock": "cadeado preso trancado seguranca", "clock": "relogio tempo hora prazo",
    "timer": "cronometro contagem prazo urgente", "calendar": "calendario data agenda prazo",
    "coins": "moedas dinheiro grana", "wallet": "carteira dinheiro",
    "credit-card": "cartao pagamento credito", "banknote": "nota dinheiro cedula real",
    "dollar-sign": "dinheiro valor preco reais", "percent": "porcentagem desconto taxa juros",
    "gift": "presente bonus brinde", "heart": "coracao curtir amor gostei",
    "thumbs-up": "curtir joinha gostei like", "bell": "sino notificacao aviso",
    "bell-ring": "notificacao ative sino tocando", "message-circle": "comentario mensagem chat",
    "share-2": "compartilhar enviar", "send": "enviar mandar direct",
    "eye": "olho ver visualizacao assistir", "eye-off": "esconder oculto nao ver",
    "play": "tocar reproduzir assistir", "circle-play": "play botao assistir",
    "hand": "mao clique aponta toque", "user": "pessoa usuario perfil",
    "users": "pessoas grupo publico clientes", "crown": "coroa top melhor premium",
    "award": "premio medalha conquista", "star": "estrela favorito avaliacao",
    "instagram": "instagram rede social perfil", "youtube": "youtube video canal",
    "arrow-right": "seta direita proximo", "arrow-left": "seta esquerda voltar",
    "arrow-up": "seta cima subir", "arrow-down": "seta baixo descer link abaixo",
    "arrow-up-right": "seta diagonal sair link", "chevron-right": "seta avancar",
    "move-right": "seta longa direita", "check": "certo correto confirmado ok",
    "x": "errado nao cancelar fechar", "circle-x": "errado proibido nao",
    "plus": "mais adicionar somar", "minus": "menos tirar subtrair",
    "quote": "aspas citacao frase", "map-pin": "local endereco onde cidade",
    "phone": "telefone ligar contato whatsapp", "mail": "email contato mensagem",
    "pause": "pausar parar",
}

ELEMENTO_PADRAO = {
    "icone": "flame",
    "cor": "FFE600",
    "tamanho": 180,          # lado em px, no canvas 1080x1920
    "x": 0.5,                # centro do elemento, fracao da largura
    "y": 0.30,               # fracao da altura
    "t0": 0.0,
    "t1": 3.0,
    "entrada": "pop",        # pop | fade | subir | nenhuma
    "transicao": 0.25,
    "opacidade": 1.0,
    "espessura": 2.2,
    "sombra": 0.45,
    "rotacao": 0.0,
}


def disponiveis() -> set[str]:
    return {p.stem for p in PASTA.glob("*.svg")}


def catalogo() -> list[dict]:
    """So as categorias e itens que realmente existem em disco."""
    tem = disponiveis()
    out = []
    for c in CATEGORIAS:
        itens = [{"id": i, "busca": BUSCA.get(i, i).replace("-", " ")}
                 for i in c["itens"] if i in tem]
        if itens:
            out.append({**c, "itens": itens})
    # qualquer icone baixado que nao entrou numa categoria ainda aparece
    classificados = {i["id"] for c in out for i in c["itens"]}
    sobra = sorted(tem - classificados)
    if sobra:
        out.append({"id": "outros", "nome": "Outros",
                    "descricao": "Baixados e ainda sem categoria.",
                    "itens": [{"id": i, "busca": BUSCA.get(i, i).replace("-", " ")}
                              for i in sobra]})
    return out
