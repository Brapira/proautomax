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

import html as html_lib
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


# ---------------------------------------------------------------------------
# Botões da tela
# ---------------------------------------------------------------------------
# O assistente só usa botões que GERAM ARQUIVO: Visualizar (relatório → CSV/Salvar
# da página do relatório) e botões de exportar da própria tela (Csv, Excel,
# Planilha). Salvar/Excluir/Confirmar de uma tela de cadastro GRAVAM no Promax
# (ex.: Salvar da 03.11.02.01 = opcao 6 lança a saída da portaria) — nunca entram.
_EXPORTA = re.compile(r"csv|excel|planilha|export", re.I)
_GRAVA = re.compile(r"salv|grav|exclu|confirm|inclu|alter|cancel|novo|limpa|adicion|apag|libera|baix|fecha"
                    r"|estorn|envia|import|atualiz|process", re.I)
_RE_BOTAO = re.compile(r"<(button|input)\b([^>]*)>", re.I)
# onclick="GerarCsv()" / onClick='GerarCsv();' / onclick=\"return Visualizar()\" (dentro de string do JS)
_RE_ONCLICK = re.compile(r"""onclick\s*=\s*\\?["']?\s*(?:return\s+)?(\w+)\s*\(""", re.I)


def _atributo(attrs: str, nome: str) -> str:
    m = re.search(rf"""\b{nome}\s*=\s*\\?(?:"([^"\\]*)|'([^'\\]*)|([^\s>"'\\]+))""", attrs, re.I)
    return next((g for g in m.groups() if g is not None), "").strip() if m else ""


def _corpo_funcao(html: str, nome: str) -> str:
    m = re.search(rf"function\s+{re.escape(nome)}\s*\([^)]*\)\s*\{{", html)
    if not m:
        return ""
    resto = html[m.end():m.end() + 4000]
    fim = re.search(r"\bfunction\s+\w+\s*\(", resto)
    return resto[:fim.start()] if fim else resto


def acoes_tela(html: str) -> list[dict]:
    """
    Botões da tela com o que fazem: {funcao, rotulo, tipo, opcao, via_quadro, permitido, motivo}.
    tipo: visualizar | arquivo | outro. Só os permitidos podem ser usados no teste.
    Os botões também aparecem dentro de strings do JS (innerHTML), por isso regex e não o parser.
    """
    acoes: dict[str, dict] = {}
    for m in _RE_BOTAO.finditer(html):
        tag, attrs = m.group(1).lower(), m.group(2)
        clique = _RE_ONCLICK.search(attrs)
        if not clique:
            continue
        funcao = clique.group(1)
        if funcao in acoes or funcao.lower() in ("reset", "history", "window"):
            continue
        nome = _atributo(attrs, "name")
        if tag == "button":
            fim = re.search(r"</button>", html[m.end():m.end() + 400], re.I)
            rotulo = _texto(re.sub(r"<[^>]+>", "", html[m.end():m.end() + fim.start()])) if fim else ""
        else:
            if _atributo(attrs, "type").lower() not in ("button", "submit"):
                continue   # checkbox/rádio com onclick não é botão
            rotulo = _texto(_atributo(attrs, "value"))
        rotulo = _texto(html_lib.unescape(rotulo)) or _atributo(attrs, "title") or nome or funcao
        corpo = _corpo_funcao(html, funcao)
        opcoes = re.findall(r"opcao\.value\s*=\s*['\"]?(\d+)", corpo)
        via_quadro = bool(re.search(r"EnviarFormulario|SendForm", corpo))
        texto = f"{nome} {funcao} {rotulo}"

        if nome.lower() == "botvisualizar" or funcao == "Visualizar" or rotulo.lower().startswith("visualiz"):
            acao = {"tipo": "visualizar", "opcao": "1", "via_quadro": False, "permitido": True, "motivo": ""}
        elif _EXPORTA.search(texto) and not _GRAVA.search(f"{funcao} {rotulo}"):
            if len(set(opcoes)) == 1:
                acao = {"tipo": "arquivo", "opcao": opcoes[0], "via_quadro": via_quadro, "permitido": True, "motivo": ""}
            else:
                acao = {"tipo": "arquivo", "opcao": None, "via_quadro": via_quadro, "permitido": False,
                        "motivo": "não deu para saber o que o botão envia" if not opcoes else
                                  f"o botão envia opções diferentes conforme a tela ({', '.join(opcoes)})"}
        else:
            acao = {"tipo": "outro", "opcao": opcoes[0] if opcoes else None, "via_quadro": via_quadro,
                    "permitido": False, "motivo": "pode gravar no Promax" if _GRAVA.search(texto) else "não gera arquivo"}
        acoes[funcao] = {"funcao": funcao, "rotulo": rotulo, **acao}
    # Visualizar primeiro, depois os de arquivo, depois os bloqueados
    ordem = {"visualizar": 0, "arquivo": 1, "outro": 2}
    return sorted(acoes.values(), key=lambda a: ordem[a["tipo"]])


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

    acoes = acoes_tela(html)
    return {
        "campos": campos,
        "acoes": acoes,
        "tem_visualizar": any(a["tipo"] == "visualizar" for a in acoes),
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


def _escolher_acao(html: str, funcao: str | None) -> dict:
    """O botão vem do pedido, mas o que ele faz é relido da tela: nunca se confia no painel."""
    acoes = acoes_tela(html)
    if not funcao:
        acao = next((a for a in acoes if a["tipo"] == "visualizar"), None)
        if not acao:
            raise ValueError("A tela não tem o botão Visualizar: escolha um botão de arquivo")
        return acao
    acao = next((a for a in acoes if a["funcao"] == funcao), None)
    if not acao:
        raise ValueError(f"Botão {funcao} não encontrado na tela")
    if not acao["permitido"]:
        raise ValueError(f"O assistente não usa o botão '{acao['rotulo']}': {acao['motivo']}")
    return acao


def _linhas(conteudo: bytes) -> list[dict]:
    """CSV vira linhas com colunas; outro texto (ex.: 'Salvar' da página do relatório) vira uma coluna só."""
    if b";" in conteudo.split(b"\n", 1)[0]:
        return csv_para_linhas(conteudo)
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = conteudo.decode("cp1252", "replace")
    return [{"Linha": l.rstrip()} for l in texto.splitlines() if l.strip()]


def _baixar(promax: PromaxHTTP, atalho: str, alteracoes: dict, acao: str | None, formato: str | None):
    """Abre a tela, confere o botão e gera o arquivo. Devolve (conteudo, tela, botão, valores)."""
    mid = menu_id(atalho)
    if formato not in (None, "", "csv", "salvar"):
        raise ValueError(f"Formato inválido: {formato!r}")
    if not isinstance(alteracoes, dict):
        raise ValueError("alteracoes precisa ser um objeto {campo: valor}")
    tela = promax.abrir_rotina(mid)
    escolhida = _escolher_acao(tela.html, acao)
    valores = resolver_valores(alteracoes)
    # Só Visualizar (+ CSV/Salvar da página do relatório) ou um botão de exportar
    conteudo = promax.executar(tela, valores, opcao=escolhida["opcao"], formato=formato or "csv",
                               via_quadro=escolhida["via_quadro"])
    return conteudo, tela, escolhida, valores


def baixar_definicao(promax: PromaxHTTP, definicao: dict) -> bytes:
    """
    Rotina criada pelo assistente do painel (routines.definicao):
        {"atalho": "03.11.29", "alteracoes": {...}, "acao": "Visualizar", "formato": "csv"}
    Usada pelo main_http. O botão é conferido na tela a cada execução, igual ao teste.
    """
    conteudo, *_ = _baixar(promax, definicao.get("atalho"), definicao.get("alteracoes") or {},
                           definicao.get("acao"), definicao.get("formato"))
    return conteudo


def testar(atalho: str, alteracoes: dict, acao: str | None = None, formato: str | None = None) -> dict:
    menu_id(atalho)   # valida antes de logar
    promax = _promax()
    conteudo, tela, escolhida, valores = _baixar(promax, atalho, alteracoes, acao, formato)
    enviados = {k: v for k, v in promax.montar_parametros(tela, valores).items()
                if k.lower() not in _CONTROLE}
    linhas = _linhas(conteudo)
    return {
        "programa": tela.programa,
        "acao": escolhida["funcao"],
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
            resultado = testar(pedido.get("atalho"), pedido.get("alteracoes") or {},
                               pedido.get("acao"), pedido.get("formato"))
        else:
            raise ValueError(f"Tipo de pedido desconhecido: {tipo!r}")
        saida = {"ok": True, **resultado}
    except Exception as e:
        logging.exception("pedido falhou")
        saida = {"ok": False, "erro": str(e) or type(e).__name__}
    sys.stdout.write(json.dumps(saida, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
