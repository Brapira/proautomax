"""
Assistente de rotinas do painel ("emulador do Promax"): lê a tela de parâmetros
de uma rotina e testa um relatório, sem Fiddler e sem código.

Só LEITURA: o teste usa sempre o botão Visualizar (opcao 1) e o CSV da página
do relatório — nenhum botão que grave no Promax é usado, venha o que vier no pedido.

O agente chama como subprocesso, com o pedido em JSON no stdin:
    {"tipo": "ler",    "atalho": "03.11.29"}
    {"tipo": "testar", "atalho": "03.11.29", "alteracoes": {"opcaoRel": "3", "dataInicial": "{HOJE}", "mapaInicial": null}}
e responde UMA linha JSON no stdout: {"ok": true, ...} ou {"ok": false, "erro": "..."}.

alteracoes: o que muda em relação à tela (mesma convenção de promax_http/rotinas.py):
    "texto" = valor   true/false = marca/desmarca checkbox   null = não envia o campo
Valores podem ter datas relativas, trocadas na hora: ver TOKENS.

    python -m promax_http.assistente < pedido.json
"""

import json
import logging
import os
import re
import sys
from datetime import date, timedelta
from html.parser import HTMLParser

from function.data_func import ontem_sem_domingo
from function.envio_api import csv_para_linhas
from promax_http.cliente import PromaxHTTP, alertas, defaults_js
from promax_http.contas import contas_http

LINHAS_PREVIA = 50


# ---------------------------------------------------------------------------
# Datas relativas
# ---------------------------------------------------------------------------

def _tokens() -> dict[str, str]:
    hoje = date.today()
    ontem = hoje - timedelta(days=1)
    br = lambda d: d.strftime("%d/%m/%Y")
    return {
        "HOJE": br(hoje),
        "ONTEM": br(ontem),
        "ONTEM_UTIL": br(ontem_sem_domingo()),          # segunda → sábado
        "PRIMEIRO_DIA_MES": br(hoje.replace(day=1)),
        "PRIMEIRO_DIA_MES_ONTEM": br(ontem.replace(day=1)),   # dia 1 → mês anterior inteiro
        "ULTIMO_DIA_MES": br((hoje.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)),
        "PRIMEIRO_DIA_ANO": br(hoje.replace(month=1, day=1)),
        "MES": hoje.strftime("%m"),
        "ANO": hoje.strftime("%Y"),
    }


def resolver_valores(alteracoes: dict) -> dict:
    """Troca {HOJE}, {ONTEM}... nos valores de texto; o resto passa igual."""
    tokens = _tokens()

    def troca(v):
        if not isinstance(v, str):
            return v
        return re.sub(r"\{(\w+)\}", lambda m: tokens.get(m.group(1), m.group(0)), v)

    return {k: troca(v) for k, v in (alteracoes or {}).items()}


# ---------------------------------------------------------------------------
# Descrição da tela (o que o painel desenha)
# ---------------------------------------------------------------------------

def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip(" :")


class _DescritorForm(HTMLParser):
    """
    Lista os campos do form1 na ordem da tela, com um rótulo aproximado:
    texto/lista → último texto antes do campo; checkbox/rádio → texto logo depois.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.dentro = False
        self.campos: list[dict] = []
        self.ultimo_texto = ""
        self._esperando_rotulo: list[dict] = []
        self._select = None
        self._option = None
        self.legenda = ""          # título do FIELDSET atual (grupos de rádio)
        self._na_legenda = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if tag == "form":
            self.dentro = a.get("name", "").lower() == "form1"
            return
        if not self.dentro:
            return
        if tag == "legend":
            self._na_legenda, self.legenda = True, ""
            return
        nome = a.get("name")
        base = {"nome": nome, "desabilitado": "disabled" in a}
        if tag == "input" and nome:
            tipo = a.get("type", "text").lower()
            if tipo in ("submit", "button", "image", "reset", "file"):
                return
            if tipo == "hidden":
                self.campos.append({**base, "tipo": "oculto", "valor": a.get("value", "").strip()})
            elif tipo in ("checkbox", "radio"):
                campo = {**base, "tipo": "caixa" if tipo == "checkbox" else "radio",
                         "valor": a.get("value", "on").strip(), "marcado": "checked" in a, "rotulo": "",
                         "titulo": self.legenda or self.ultimo_texto}
                self.campos.append(campo)
                self._esperando_rotulo.append(campo)
            else:
                self.campos.append({**base, "tipo": "texto", "valor": a.get("value", "").strip(),
                                    "rotulo": self.ultimo_texto,
                                    "tamanho": int(a["maxlength"]) if a.get("maxlength", "").isdigit() else None,
                                    "data": a.get("data") == "1" or "99/99/9999" in a.get("onblur", "")})
        elif tag == "select" and nome:
            self._select = {**base, "tipo": "lista", "rotulo": self.ultimo_texto, "opcoes": [], "valor": None}
            self.campos.append(self._select)
        elif tag == "option" and self._select is not None:
            self._option = {"valor": a.get("value", "").strip(), "texto": ""}
            self._select["opcoes"].append(self._option)
            if "selected" in a and self._select["valor"] is None:
                self._select["valor"] = self._option["valor"]
        elif tag == "textarea" and nome:
            self.campos.append({**base, "tipo": "texto", "valor": "", "rotulo": self.ultimo_texto,
                                "tamanho": None, "data": False})

    def handle_data(self, data):
        if not self.dentro:
            return
        if self._option is not None:
            self._option["texto"] += data
            return
        t = _texto(data)
        if not t:
            return
        if self._na_legenda:
            self.legenda = _texto(self.legenda + " " + t)
            return
        for campo in self._esperando_rotulo:
            campo["rotulo"] = t
        self._esperando_rotulo = []
        self.ultimo_texto = t

    def handle_endtag(self, tag):
        if tag == "form":
            self.dentro = False
        elif tag == "legend":
            self._na_legenda = False
        elif tag == "fieldset":
            self.legenda = ""
        elif tag == "option":
            self._option = None
        elif tag == "select" and self._select is not None:
            for o in self._select["opcoes"]:
                o["texto"] = _texto(o["texto"])
            if self._select["valor"] is None and self._select["opcoes"]:
                self._select["valor"] = self._select["opcoes"][0]["valor"]
            self._select = None
            self._option = None


# Campos que o próprio robô preenche (sessão, programa, botão)
_CONTROLE = {"sessionid", "subsessionid", "opcao", "ppopcao", "call", "frame", "geraexcel"}


def descrever_tela(html: str) -> dict:
    leitor = _DescritorForm()
    leitor.feed(html)
    js = defaults_js(html)

    campos, radios = [], {}
    for c in leitor.campos:
        if c["nome"].lower() in _CONTROLE:
            continue
        # Valor que a página põe por JavaScript ao carregar (datas do dia etc.)
        if c["tipo"] in ("texto", "lista", "oculto") and c["nome"] in js:
            c["valor"] = js[c["nome"]]
        if c["nome"].endswith(("Inicial", "Final")) and c.get("rotulo"):
            c["rotulo"] += " (inicial)" if c["nome"].endswith("Inicial") else " (final)"
        if c["tipo"] == "radio":
            # Rádios com o mesmo nome viram um campo só, com as opções
            grupo = radios.get(c["nome"])
            if grupo is None:
                grupo = radios[c["nome"]] = {"nome": c["nome"], "tipo": "radio", "opcoes": [], "valor": None,
                                             "desabilitado": True, "rotulo": c["titulo"]}
                campos.append(grupo)
            grupo["opcoes"].append({"valor": c["valor"], "texto": c["rotulo"] or c["valor"]})
            grupo["desabilitado"] &= c["desabilitado"]
            if c["marcado"] and grupo["valor"] is None:
                grupo["valor"] = c["valor"]
        else:
            campos.append(c)

    return {
        "campos": campos,
        "tem_visualizar": bool(re.search(r"name=['\"]?BotVisualizar", html, re.I)),
        "alertas": alertas(html)[:20],
        "tokens": _tokens(),
    }


# ---------------------------------------------------------------------------
# Pedidos
# ---------------------------------------------------------------------------

def menu_id(atalho: str) -> str:
    digitos = re.sub(r"\D", "", atalho or "")
    if not 2 <= len(digitos) <= 12:
        raise ValueError(f"Código de rotina inválido: {atalho!r}")
    return digitos.ljust(12, "0")


def _promax() -> PromaxHTTP:
    usuario, senha = contas_http()[0]
    promax = PromaxHTTP(usuario, senha, unidade=os.getenv("PROMAX_UNIDADE"))
    promax.login()
    return promax


def ler(atalho: str) -> dict:
    mid = menu_id(atalho)   # valida antes de logar
    tela = _promax().abrir_rotina(mid)
    return {"programa": tela.programa, **descrever_tela(tela.html)}


def testar(atalho: str, alteracoes: dict) -> dict:
    mid = menu_id(atalho)
    promax = _promax()
    tela = promax.abrir_rotina(mid)
    valores = resolver_valores(alteracoes)
    enviados = {k: v for k, v in promax.montar_parametros(tela, valores).items()
                if k.lower() not in _CONTROLE}
    # Sempre Visualizar + CSV: nada que grave no Promax
    conteudo = promax.executar(tela, valores, opcao="1", formato="csv")
    linhas = csv_para_linhas(conteudo)
    return {
        "programa": tela.programa,
        "bytes": len(conteudo),
        "total_linhas": len(linhas),
        "colunas": list(linhas[0].keys()) if linhas else [],
        "linhas": linhas[:LINHAS_PREVIA],
        "enviados": enviados,
    }


def main():
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    try:
        pedido = json.loads(sys.stdin.read() or "{}")
        tipo = pedido.get("tipo")
        if tipo == "ler":
            resultado = ler(pedido.get("atalho"))
        elif tipo == "testar":
            resultado = testar(pedido.get("atalho"), pedido.get("alteracoes") or {})
        else:
            raise ValueError(f"Tipo de pedido desconhecido: {tipo!r}")
        saida = {"ok": True, **resultado}
    except Exception as e:
        logging.exception("pedido falhou")
        saida = {"ok": False, "erro": str(e) or type(e).__name__}
    sys.stdout.write(json.dumps(saida, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
