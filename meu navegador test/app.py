# -*- coding: utf-8 -*-
"""
Dark Browser (versão para computador: Windows, macOS e Linux)

Um navegador de verdade, feito com Python e PyQt6. A área de páginas é o
QtWebEngine, que usa o mesmo motor do Google Chrome e do Microsoft Edge
(o Chromium). Por isso abre Google, YouTube e qualquer outro site DENTRO
do app, sem usar outro navegador.

Como rodar:
    pip install -r requirements.txt
    python app.py
"""

import os
import sys

# ---------------------------------------------------------------------
# RENDERIZAÇÃO (corrige a "tela preta" nas páginas)
#
# Em alguns computadores com Windows o desenho das páginas pela placa de vídeo
# (GPU) falha: a janela e a barra aparecem, o título da aba até carrega, mas a
# área do site fica toda preta. Por isso o padrão aqui é o modo seguro (sem GPU).
#
#   python app.py              modo seguro (padrão): Chromium sem GPU
#   python app.py --software   tudo por software (para quando o seguro ainda falha)
#   python app.py --opengl     usa OpenGL em vez do Direct3D
#   python app.py --gpu        com aceleração da placa de vídeo (mais rápido)
#
# Isto precisa rodar ANTES de importar o PyQt6.
# ---------------------------------------------------------------------

def _configurar_renderizacao():
    modo = "seguro"

    for opcao, nome in (("--gpu", "gpu"), ("--software", "software"), ("--opengl", "opengl")):
        while opcao in sys.argv:
            sys.argv.remove(opcao)
            modo = nome

    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")

    if modo != "gpu" and "--disable-gpu" not in flags:
        flags = (flags + " --disable-gpu").strip()

    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = flags

    if modo == "software":
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        os.environ.setdefault("QT_OPENGL", "software")
    elif modo == "opengl":
        os.environ.setdefault("QSG_RHI_BACKEND", "opengl")

    return modo


MODO_RENDERIZACAO = _configurar_renderizacao()

import html
import json
import platform
import re
import time
from pathlib import Path

from PyQt6.QtCore import (
    PYQT_VERSION_STR,
    QT_VERSION_STR,
    QStandardPaths,
    QStringListModel,
    Qt,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
    QWebEngineUrlRequestInfo,
    QWebEngineUrlRequestInterceptor,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QCompleter,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import busca

NOME = "Dark Browser"
# "chrome-error" é a página de erro do próprio navegador (sem internet, certificado
# inválido, site fora do ar...). Se ela for bloqueada, a tela fica em branco e
# ninguém sabe o que aconteceu.
ESQUEMAS_PERMITIDOS = {"http", "https", "about", "blob", "data", "chrome-error"}
# Única página interna do Chromium liberada: o diagnóstico da placa de vídeo
PAGINAS_INTERNAS_PERMITIDAS = {"chrome://gpu"}
EXTENSOES_PERIGOSAS = {
    ".exe", ".msi", ".bat", ".cmd", ".scr", ".com", ".pif", ".js", ".jse", ".vbs",
    ".vbe", ".wsf", ".ps1", ".jar", ".apk", ".dmg", ".pkg", ".sh", ".lnk", ".reg",
}
MAX_HISTORICO = 2000

ESTILO = """
QMainWindow, QDialog, QWidget#raiz { background: #101116; color: #ececf2; }
QLabel { color: #ececf2; }
QToolButton {
    background: transparent; color: #ececf2; border: none; border-radius: 15px;
    min-width: 30px; min-height: 30px; font-size: 16px;
}
QToolButton:hover { background: #2a2b36; }
QToolButton:disabled { color: #555766; }
QToolButton::menu-indicator { image: none; }
QLineEdit {
    background: #252630; color: #ffffff; border: 1px solid #353644;
    border-radius: 15px; padding: 6px 14px; font-size: 14px;
    selection-background-color: #8b5cf6;
}
QLineEdit:focus { border: 1px solid #8b5cf6; }
QTabBar::tab {
    background: #191a22; color: #bdbdcc; padding: 8px 14px; min-width: 120px;
    max-width: 220px; border-top-left-radius: 10px; border-top-right-radius: 10px;
    margin-right: 2px;
}
QTabBar::tab:selected { background: #252630; color: #ffffff; }
QTabBar::tab:hover { background: #2a2b36; }
QTabBar::close-button { subcontrol-position: right; }
QProgressBar { background: transparent; border: none; max-height: 3px; }
QProgressBar::chunk { background: #8b5cf6; }
QStatusBar { background: #191a22; color: #bdbdcc; }
QMenu { background: #191a22; color: #ececf2; border: 1px solid #353644; padding: 4px; }
QMenu::item { padding: 6px 26px 6px 22px; border-radius: 6px; }
QMenu::item:selected { background: #8b5cf6; }
QMenu::separator { height: 1px; background: #353644; margin: 4px 8px; }
QPushButton {
    background: #8b5cf6; color: white; border: none; border-radius: 8px; padding: 7px 16px;
}
QPushButton:hover { background: #7c4de8; }
QListWidget {
    background: #191a22; color: #ececf2; border: 1px solid #353644; border-radius: 8px;
}
QListWidget::item { padding: 6px; }
QListWidget::item:selected { background: #8b5cf6; }
QMessageBox { background: #191a22; }
"""


# =====================================================================
# DADOS SALVOS (configurações, favoritos, histórico e lista de bloqueio)
# =====================================================================

class Dados:
    """Guarda tudo em arquivos JSON dentro da pasta de dados do usuário."""

    PADRAO = {
        "motor": "google",
        "https_primeiro": True,
        "cookies_terceiros": False,
        "barra_favoritos": True,
        "pagina_inicial": "",
    }

    def __init__(self, pasta):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)

        self.arq_config = self.pasta / "config.json"
        self.arq_favoritos = self.pasta / "favoritos.json"
        self.arq_historico = self.pasta / "historico.json"
        self.arq_bloqueio = self.pasta / "bloqueados.txt"

        self.config = self._ler_config()
        self.favoritos = self._ler_lista(self.arq_favoritos, ("titulo", "url"))
        self.historico = self._ler_lista(self.arq_historico, ("titulo", "url"))
        self.bloqueados = set()
        self.recarregar_bloqueio()

    # ---------- leitura e gravação segura ----------

    def _ler_json(self, caminho, padrao):
        try:
            return json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return padrao

    def _gravar_json(self, caminho, dados):
        # Grava num arquivo temporário e troca, para não corromper o original
        try:
            temporario = caminho.with_suffix(caminho.suffix + ".tmp")
            temporario.write_text(
                json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(temporario, caminho)
        except OSError:
            pass

    def _ler_config(self):
        lido = self._ler_json(self.arq_config, {})
        config = dict(self.PADRAO)

        if isinstance(lido, dict):
            for chave, padrao in self.PADRAO.items():
                # Só aceita valores do mesmo tipo do padrão
                if chave in lido and isinstance(lido[chave], type(padrao)):
                    config[chave] = lido[chave]

        if config["motor"] not in busca.MOTORES:
            config["motor"] = self.PADRAO["motor"]

        return config

    def _ler_lista(self, caminho, campos):
        lido = self._ler_json(caminho, [])
        lista = []

        if isinstance(lido, list):
            for item in lido:
                if isinstance(item, dict) and all(isinstance(item.get(c), str) for c in campos):
                    lista.append(item)

        return lista

    # ---------- configurações ----------

    def definir(self, chave, valor):
        self.config[chave] = valor
        self._gravar_json(self.arq_config, self.config)

    # ---------- favoritos ----------

    def eh_favorito(self, url):
        return any(f["url"] == url for f in self.favoritos)

    def alternar_favorito(self, titulo, url):
        if self.eh_favorito(url):
            self.favoritos = [f for f in self.favoritos if f["url"] != url]
            adicionado = False
        else:
            self.favoritos.append({"titulo": titulo or url, "url": url})
            adicionado = True

        self._gravar_json(self.arq_favoritos, self.favoritos)
        return adicionado

    def remover_favorito(self, url):
        self.favoritos = [f for f in self.favoritos if f["url"] != url]
        self._gravar_json(self.arq_favoritos, self.favoritos)

    # ---------- histórico ----------

    def registrar_historico(self, titulo, url):
        if self.historico and self.historico[-1]["url"] == url:
            self.historico[-1]["titulo"] = titulo or url
            return

        self.historico.append({"titulo": titulo or url, "url": url, "quando": int(time.time())})
        self.historico = self.historico[-MAX_HISTORICO:]
        self._gravar_json(self.arq_historico, self.historico)

    def limpar_historico(self):
        self.historico = []
        self._gravar_json(self.arq_historico, self.historico)

    # ---------- lista de bloqueio ----------

    def recarregar_bloqueio(self):
        if not self.arq_bloqueio.exists():
            try:
                self.arq_bloqueio.write_text(
                    "# Lista de bloqueio do Dark Browser\n"
                    "# Escreva um domínio por linha. Exemplo:\n"
                    "# site-perigoso.com\n",
                    encoding="utf-8",
                )
            except OSError:
                pass

        try:
            texto = self.arq_bloqueio.read_text(encoding="utf-8")
        except OSError:
            texto = ""

        self.bloqueados = busca.ler_lista_bloqueio(texto)


# =====================================================================
# SEGURANÇA: filtro de pedidos de rede
# =====================================================================

class Interceptador(QWebEngineUrlRequestInterceptor):
    """Vê cada pedido de rede antes de ele sair do app."""

    def __init__(self, dados, pai=None):
        super().__init__(pai)
        self.dados = dados

    def interceptRequest(self, info):
        url = info.requestUrl()
        host = url.host().lower()

        # 1) Lista de bloqueio (vale para a página e para tudo que ela carrega)
        if busca.host_bloqueado(host, self.dados.bloqueados):
            info.block(True)
            return

        # 2) HTTPS primeiro: troca http:// por https:// nas páginas
        if (
            self.dados.config["https_primeiro"]
            and url.scheme() == "http"
            and info.resourceType() == QWebEngineUrlRequestInfo.ResourceType.ResourceTypeMainFrame
            and busca.pode_atualizar_para_https(host)
            and url.port(-1) in (-1, 80)
        ):
            novo = QUrl(url)
            novo.setScheme("https")
            novo.setPort(-1)
            info.redirect(novo)


class Pagina(QWebEnginePage):
    """Uma página da web, com regras de segurança na navegação."""

    def acceptNavigationRequest(self, url, tipo, e_principal):
        interna_ok = url.toString().lower().rstrip("/") in PAGINAS_INTERNAS_PERMITIDAS

        if e_principal and url.scheme().lower() not in ESQUEMAS_PERMITIDOS and not interna_ok:
            # file:, ftp:, javascript:, mailto: e outros protocolos são recusados
            self.avisar_bloqueio(url)
            return False

        return True

    def avisar_bloqueio(self, url):
        visualizador = getattr(self, "visualizador", None)

        if visualizador is not None:
            visualizador.mensagem.emit("Endereço bloqueado por segurança: " + url.scheme() + ":")


# =====================================================================
# UMA GUIA (visualizador de páginas)
# =====================================================================

class Visualizador(QWebEngineView):
    mensagem = pyqtSignal(str)

    def __init__(self, perfil, janela):
        super().__init__()
        self.janela = janela
        pagina = Pagina(perfil, self)
        pagina.visualizador = self  # a página precisa saber a quem avisar
        self.setPage(pagina)
        self.carregando = False

        pagina.newWindowRequested.connect(self._nova_janela_pedida)
        pagina.fullScreenRequested.connect(self._tela_cheia_pedida)

        if hasattr(pagina, "permissionRequested"):
            pagina.permissionRequested.connect(self._permissao_pedida)

    # ---------- pop-ups e "abrir em nova guia" ----------

    def _nova_janela_pedida(self, pedido):
        # Pop-ups que a página abre sozinha (sem clique do usuário) são bloqueados
        if not pedido.isUserInitiated():
            self.mensagem.emit("Pop-up bloqueado.")
            return

        aba = self.janela.nova_aba(None, ativar=True, inicial=False)
        pedido.openIn(aba.page())

    # ---------- tela cheia (vídeos) ----------

    def _tela_cheia_pedida(self, pedido):
        pedido.accept()
        self.janela.alternar_tela_cheia_pagina(pedido.toggleOn())

    # ---------- permissões (localização, câmera, microfone...) ----------

    def _permissao_pedida(self, permissao):
        nomes = {
            "Geolocation": "saber sua localização",
            "MediaAudioCapture": "usar o microfone",
            "MediaVideoCapture": "usar a câmera",
            "MediaAudioVideoCapture": "usar a câmera e o microfone",
            "Notifications": "enviar notificações",
            "ClipboardReadWrite": "ler a área de transferência",
            "MouseLock": "prender o cursor do mouse",
            "DesktopVideoCapture": "gravar sua tela",
            "DesktopAudioVideoCapture": "gravar sua tela e o áudio",
        }

        tipo = permissao.permissionType().name
        origem = permissao.origin().host() or "este site"
        acao = nomes.get(tipo, "usar um recurso do seu aparelho")

        resposta = QMessageBox.question(
            self.janela,
            NOME,
            origem + " quer " + acao + ".\n\nPermitir?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if resposta == QMessageBox.StandardButton.Yes:
            permissao.grant()
        else:
            permissao.deny()


# =====================================================================
# JANELAS DE LISTA (histórico e favoritos)
# =====================================================================

class DialogoLista(QDialog):
    def __init__(self, pai, titulo, itens, abrir, texto_limpar=None, limpar=None, remover=None):
        super().__init__(pai)
        self.setWindowTitle(titulo)
        self.resize(620, 480)

        self.itens = itens
        self.abrir = abrir
        self.remover = remover

        layout = QVBoxLayout(self)

        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText("Pesquisar...")
        self.filtro.textChanged.connect(self.preencher)
        layout.addWidget(self.filtro)

        self.lista = QListWidget()
        self.lista.itemActivated.connect(self._abrir_item)
        layout.addWidget(self.lista)

        linha = QHBoxLayout()

        if remover is not None:
            botao_remover = QPushButton("Remover selecionado")
            botao_remover.clicked.connect(self._remover_item)
            linha.addWidget(botao_remover)

        if limpar is not None:
            botao_limpar = QPushButton(texto_limpar or "Limpar tudo")
            botao_limpar.clicked.connect(lambda: self._limpar(limpar))
            linha.addWidget(botao_limpar)

        linha.addStretch()
        botao_fechar = QPushButton("Fechar")
        botao_fechar.clicked.connect(self.accept)
        linha.addWidget(botao_fechar)
        layout.addLayout(linha)

        self.preencher()

    def preencher(self):
        termo = self.filtro.text().strip().lower()
        self.lista.clear()

        for item in reversed(self.itens):
            texto = item["titulo"] + "  —  " + item["url"]

            if termo and termo not in texto.lower():
                continue

            linha = QListWidgetItem(texto)  # texto simples: nada é interpretado como HTML
            linha.setData(Qt.ItemDataRole.UserRole, item["url"])
            self.lista.addItem(linha)

    def _abrir_item(self, linha):
        self.abrir(linha.data(Qt.ItemDataRole.UserRole))
        self.accept()

    def _remover_item(self):
        linha = self.lista.currentItem()

        if linha is None:
            return

        url = linha.data(Qt.ItemDataRole.UserRole)
        self.remover(url)
        self.itens = [i for i in self.itens if i["url"] != url]
        self.preencher()

    def _limpar(self, limpar):
        limpar()
        self.itens = []
        self.preencher()


# =====================================================================
# JANELA PRINCIPAL
# =====================================================================

class Janela(QMainWindow):
    def __init__(self, app, privado=False):
        super().__init__()
        self.app = app
        self.dados = app.dados
        self.privado = privado

        if privado:
            self.perfil = QWebEngineProfile(self)  # sem nome = não grava nada em disco
            app.configurar_perfil(self.perfil, privado=True)
        else:
            self.perfil = app.perfil_normal

        self.views = []
        self.fechadas = []
        self.tela_cheia_pagina = False

        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(NOME + (" (Privado)" if privado else ""))
        self.resize(1200, 800)
        self.setStyleSheet(ESTILO)

        self._montar_interface()
        self._montar_acoes()
        self._montar_menu()
        self.reconstruir_favoritos()
        self.atualizar_completer()

    # =================================================================
    # Montagem da interface
    # =================================================================

    def _botao(self, texto, dica, funcao=None):
        botao = QToolButton()
        botao.setText(texto)
        botao.setToolTip(dica)
        botao.setAccessibleName(dica)

        if funcao is not None:
            botao.clicked.connect(funcao)

        return botao

    def _montar_interface(self):
        raiz = QWidget()
        raiz.setObjectName("raiz")
        self.setCentralWidget(raiz)

        coluna = QVBoxLayout(raiz)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)

        # ----- linha das guias -----
        linha_abas = QHBoxLayout()
        linha_abas.setContentsMargins(8, 6, 8, 0)

        self.barra_abas = QTabBar()
        self.barra_abas.setTabsClosable(True)
        self.barra_abas.setMovable(True)
        self.barra_abas.setExpanding(False)
        self.barra_abas.setDrawBase(False)
        self.barra_abas.currentChanged.connect(self._guia_trocada)
        self.barra_abas.tabCloseRequested.connect(self.fechar_aba)
        self.barra_abas.tabMoved.connect(self._guia_movida)

        self.btn_nova = self._botao("+", "Nova guia (Ctrl+T)", lambda: self.nova_aba())
        linha_abas.addWidget(self.barra_abas)
        linha_abas.addWidget(self.btn_nova)
        linha_abas.addStretch()
        coluna.addLayout(linha_abas)

        # ----- barra de ferramentas -----
        barra = QHBoxLayout()
        barra.setContentsMargins(8, 6, 8, 6)
        barra.setSpacing(4)

        self.btn_voltar = self._botao("←", "Voltar (Alt+Seta esquerda)", lambda: self.aba().back())
        self.btn_avancar = self._botao("→", "Avançar (Alt+Seta direita)", lambda: self.aba().forward())
        self.btn_recarregar = self._botao("↻", "Recarregar (F5)", self.recarregar_ou_parar)
        self.btn_inicio = self._botao("⌂", "Página inicial (Alt+Home)", self.ir_para_inicio)

        self.btn_motor = QToolButton()
        self.btn_motor.setToolTip("Mecanismo de pesquisa (Google, Bing, DuckDuckGo...)")
        self.btn_motor.setAccessibleName("Mecanismo de pesquisa")
        self.btn_motor.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_motor.setStyleSheet(
            "QToolButton { padding: 2px 12px; font-size: 13px; background: #252630; }"
            "QToolButton:hover { background: #30313c; }"
        )

        self.selo = QLabel("")
        self.selo.setMinimumWidth(22)

        self.omnibox = QLineEdit()
        self.omnibox.setPlaceholderText("Pesquise no " + self._nome_motor() + " ou digite um endereço")
        self.omnibox.setClearButtonEnabled(True)
        self.omnibox.returnPressed.connect(self.abrir_do_omnibox)

        self.modelo_completer = QStringListModel([])  # guardado aqui para não ser apagado
        self.completer = QCompleter(self.modelo_completer, self.omnibox)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.activated[str].connect(self._sugestao_escolhida)
        self.omnibox.setCompleter(self.completer)

        self.btn_favorito = self._botao("☆", "Adicionar aos favoritos (Ctrl+D)", self.alternar_favorito)
        self.btn_menu = self._botao("⋮", "Menu")
        self.btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        for widget in (self.btn_voltar, self.btn_avancar, self.btn_recarregar, self.btn_inicio):
            barra.addWidget(widget)

        barra.addWidget(self.btn_motor)
        barra.addWidget(self.selo)
        barra.addWidget(self.omnibox, 1)
        barra.addWidget(self.btn_favorito)
        barra.addWidget(self.btn_menu)
        coluna.addLayout(barra)

        # ----- barra de favoritos -----
        self.barra_favoritos = QWidget()
        self.layout_favoritos = QHBoxLayout(self.barra_favoritos)
        self.layout_favoritos.setContentsMargins(8, 0, 8, 4)
        self.layout_favoritos.setSpacing(2)
        coluna.addWidget(self.barra_favoritos)

        # ----- progresso -----
        self.progresso = QProgressBar()
        self.progresso.setTextVisible(False)
        self.progresso.setRange(0, 100)
        self.progresso.setFixedHeight(3)
        coluna.addWidget(self.progresso)

        # ----- barra de localizar na página -----
        self.barra_busca = QWidget()
        linha_busca = QHBoxLayout(self.barra_busca)
        linha_busca.setContentsMargins(8, 4, 8, 4)

        self.campo_busca = QLineEdit()
        self.campo_busca.setPlaceholderText("Localizar na página")
        self.campo_busca.textChanged.connect(lambda: self.localizar(False))
        self.campo_busca.returnPressed.connect(lambda: self.localizar(False))
        self.resultado_busca = QLabel("")

        btn_ant = self._botao("▲", "Anterior", lambda: self.localizar(True))
        btn_prox = self._botao("▼", "Próximo", lambda: self.localizar(False))
        btn_fechar_busca = self._botao("✕", "Fechar", self.fechar_localizar)

        linha_busca.addWidget(self.campo_busca, 1)
        linha_busca.addWidget(self.resultado_busca)
        linha_busca.addWidget(btn_ant)
        linha_busca.addWidget(btn_prox)
        linha_busca.addWidget(btn_fechar_busca)
        self.barra_busca.hide()
        coluna.addWidget(self.barra_busca)

        # ----- páginas -----
        self.pilha = QStackedWidget()
        coluna.addWidget(self.pilha, 1)

        self.statusBar().setSizeGripEnabled(False)
        self.barra_favoritos.setVisible(self.dados.config["barra_favoritos"])

    def _nome_motor(self):
        return busca.MOTORES[self.dados.config["motor"]][0]

    # =================================================================
    # Ações, atalhos e menu
    # =================================================================

    def _acao(self, texto, atalhos, funcao, marcavel=False):
        acao = QAction(texto, self)

        if atalhos:
            if isinstance(atalhos, str):
                atalhos = [atalhos]
            acao.setShortcuts([QKeySequence(a) for a in atalhos])

        if marcavel:
            acao.setCheckable(True)
            acao.toggled.connect(funcao)
        else:
            acao.triggered.connect(lambda _marcado=False: funcao())

        self.addAction(acao)  # faz o atalho valer em toda a janela
        return acao

    def _montar_acoes(self):
        A = self._acao

        self.a_nova_aba = A("Nova guia", "Ctrl+T", lambda: self.nova_aba())
        self.a_nova_janela = A("Nova janela", "Ctrl+N", lambda: self.app.nova_janela())
        self.a_privada = A("Nova janela privada", "Ctrl+Shift+N", lambda: self.app.nova_janela(privado=True))
        self.a_reabrir = A("Reabrir guia fechada", "Ctrl+Shift+T", self.reabrir_aba)
        self.a_fechar_aba = A("Fechar guia", ["Ctrl+W", "Ctrl+F4"], lambda: self.fechar_aba(self.barra_abas.currentIndex()))

        self.a_foco = A("Barra de endereços", ["Ctrl+L", "Alt+D", "F6"], self.focar_omnibox)
        self.a_recarregar = A("Recarregar", ["F5", "Ctrl+R"], self.recarregar)
        self.a_recarregar_total = A("Recarregar sem cache", ["Ctrl+F5", "Ctrl+Shift+R"], self.recarregar_sem_cache)
        self.a_voltar = A("Voltar", "Alt+Left", lambda: self.aba().back())
        self.a_avancar = A("Avançar", "Alt+Right", lambda: self.aba().forward())
        self.a_inicio = A("Página inicial", "Alt+Home", self.ir_para_inicio)
        self.a_esc = A("Parar / fechar localizar", "Esc", self.escape)

        self.a_proxima = A("Próxima guia", ["Ctrl+Tab", "Ctrl+PgDown"], lambda: self.trocar_aba(1))
        self.a_anterior = A("Guia anterior", ["Ctrl+Shift+Tab", "Ctrl+PgUp"], lambda: self.trocar_aba(-1))

        for n in range(1, 9):
            self.addAction(self._acao("Ir para a guia " + str(n), "Ctrl+" + str(n), lambda n=n: self.ir_para_aba(n - 1)))

        self.addAction(self._acao("Ir para a última guia", "Ctrl+9", lambda: self.ir_para_aba(len(self.views) - 1)))

        self.a_favorito = A("Adicionar/remover favorito", "Ctrl+D", self.alternar_favorito)
        self.a_barra_fav = A("Mostrar barra de favoritos", "Ctrl+Shift+B", self.alternar_barra_favoritos, marcavel=True)
        self.a_barra_fav.setChecked(self.dados.config["barra_favoritos"])
        self.a_gerenciar_fav = A("Gerenciar favoritos", "Ctrl+Shift+O", self.gerenciar_favoritos)
        self.a_historico = A("Histórico", "Ctrl+H", self.mostrar_historico)

        self.a_localizar = A("Localizar na página", "Ctrl+F", self.abrir_localizar)
        self.a_zoom_mais = A("Aumentar zoom", ["Ctrl++", "Ctrl+="], lambda: self.zoom(+0.1))
        self.a_zoom_menos = A("Diminuir zoom", "Ctrl+-", lambda: self.zoom(-0.1))
        self.a_zoom_normal = A("Zoom normal", "Ctrl+0", lambda: self.zoom(0))
        self.a_tela_cheia = A("Tela cheia", "F11", self.alternar_tela_cheia)

        self.a_https = A("Usar sempre HTTPS (recomendado)", None, self.definir_https, marcavel=True)
        self.a_https.setChecked(self.dados.config["https_primeiro"])
        self.a_cookies = A("Bloquear cookies de terceiros", None, self.definir_cookies, marcavel=True)
        self.a_cookies.setChecked(self.dados.config["cookies_terceiros"] or self.privado)
        self.a_cookies.setEnabled(not self.privado)
        self.a_bloqueio = A("Editar lista de bloqueio de sites", None, self.editar_bloqueio)
        self.a_limpar_dados = A("Limpar dados de navegação...", "Ctrl+Shift+Del", self.limpar_dados)
        self.a_pagina_inicial = A("Usar esta página como inicial", None, self.definir_pagina_inicial)
        self.a_diagnostico = A("Diagnóstico de renderização (tela preta)...", None, self.diagnostico)
        self.a_sair = A("Sair", "Ctrl+Shift+Q", self.app.sair)

        self.grupo_motor = QActionGroup(self)
        self.grupo_motor.setExclusive(True)
        self.acoes_motor = {}

        for chave, (nome, _) in busca.MOTORES.items():
            acao = QAction(nome, self)
            acao.setCheckable(True)
            acao.setChecked(chave == self.dados.config["motor"])
            acao.triggered.connect(lambda _m=False, c=chave: self.definir_motor(c))
            self.grupo_motor.addAction(acao)
            self.acoes_motor[chave] = acao

    def _montar_menu(self):
        menu = QMenu(self)

        for acao in (self.a_nova_aba, self.a_nova_janela, self.a_privada, self.a_reabrir):
            menu.addAction(acao)

        menu.addSeparator()

        sub_fav = menu.addMenu("Favoritos")
        sub_fav.addAction(self.a_favorito)
        sub_fav.addAction(self.a_barra_fav)
        sub_fav.addAction(self.a_gerenciar_fav)

        menu.addAction(self.a_historico)
        menu.addSeparator()

        sub_zoom = menu.addMenu("Zoom")
        sub_zoom.addAction(self.a_zoom_mais)
        sub_zoom.addAction(self.a_zoom_menos)
        sub_zoom.addAction(self.a_zoom_normal)

        menu.addAction(self.a_localizar)
        menu.addAction(self.a_tela_cheia)
        menu.addSeparator()

        sub_motor = menu.addMenu("Mecanismo de pesquisa")
        menu_motor = QMenu(self)

        for acao in self.acoes_motor.values():
            sub_motor.addAction(acao)
            menu_motor.addAction(acao)

        self.btn_motor.setMenu(menu_motor)
        self.mostrar_motor()

        sub_seg = menu.addMenu("Privacidade e segurança")
        sub_seg.addAction(self.a_https)
        sub_seg.addAction(self.a_cookies)
        sub_seg.addAction(self.a_bloqueio)
        sub_seg.addAction(self.a_limpar_dados)

        menu.addAction(self.a_pagina_inicial)
        menu.addAction(self.a_diagnostico)
        menu.addSeparator()
        menu.addAction(self.a_sair)

        self.btn_menu.setMenu(menu)

    # =================================================================
    # Guias
    # =================================================================

    def aba(self):
        indice = self.barra_abas.currentIndex()
        return self.views[indice] if 0 <= indice < len(self.views) else None

    def nova_aba(self, url=None, ativar=True, inicial=True):
        view = Visualizador(self.perfil, self)
        self.views.append(view)
        self.pilha.addWidget(view)

        indice = self.barra_abas.addTab("Nova guia")
        self.barra_abas.setTabToolTip(indice, "Nova guia")

        view.titleChanged.connect(lambda titulo, v=view: self._titulo_mudou(v, titulo))
        view.iconChanged.connect(lambda icone, v=view: self._icone_mudou(v, icone))
        view.urlChanged.connect(lambda url, v=view: self._url_mudou(v, url))
        view.loadStarted.connect(lambda v=view: self._carga_iniciada(v))
        view.loadProgress.connect(lambda p, v=view: self._progresso(v, p))
        view.loadFinished.connect(lambda ok, v=view: self._carga_terminada(v, ok))
        view.mensagem.connect(lambda texto: self.statusBar().showMessage(texto, 5000))
        view.page().linkHovered.connect(lambda link: self.statusBar().showMessage(link))
        view.page().findTextFinished.connect(lambda r, v=view: self._resultado_localizar(v, r))

        if ativar:
            self.barra_abas.setCurrentIndex(indice)

        if url:
            view.setUrl(QUrl(url))
        elif inicial:
            self.carregar_pagina_inicial(view)

        if ativar and inicial and not url:
            self.focar_omnibox()

        return view

    def fechar_aba(self, indice):
        if not (0 <= indice < len(self.views)):
            return

        if len(self.views) == 1:
            self.close()
            return

        view = self.views.pop(indice)
        url = view.url().toString()

        if not self.privado and url.startswith(("http://", "https://")):
            self.fechadas.append(url)

        self.barra_abas.removeTab(indice)
        self.pilha.removeWidget(view)
        view.deleteLater()

    def reabrir_aba(self):
        if self.fechadas:
            self.nova_aba(self.fechadas.pop())

    def trocar_aba(self, passo):
        total = self.barra_abas.count()

        if total:
            self.barra_abas.setCurrentIndex((self.barra_abas.currentIndex() + passo) % total)

    def ir_para_aba(self, indice):
        if 0 <= indice < self.barra_abas.count():
            self.barra_abas.setCurrentIndex(indice)

    def _guia_movida(self, origem, destino):
        self.views.insert(destino, self.views.pop(origem))

    def _guia_trocada(self, indice):
        if 0 <= indice < len(self.views):
            view = self.views[indice]
            self.pilha.setCurrentWidget(view)
            self._mostrar_url(view)
            self._atualizar_botoes()
            self._atualizar_titulo_janela(view)
            self.progresso.setVisible(view.carregando)
            self.fechar_localizar()

    # ----- sinais de cada guia -----

    def _indice(self, view):
        return self.views.index(view) if view in self.views else -1

    def _titulo_mudou(self, view, titulo):
        indice = self._indice(view)

        if indice < 0:
            return

        titulo = titulo or "Nova guia"
        curto = titulo if len(titulo) <= 26 else titulo[:25] + "…"
        self.barra_abas.setTabText(indice, curto)
        self.barra_abas.setTabToolTip(indice, titulo)

        if view is self.aba():
            self._atualizar_titulo_janela(view)

    def _icone_mudou(self, view, icone):
        indice = self._indice(view)

        if indice >= 0:
            self.barra_abas.setTabIcon(indice, icone)

    def _url_mudou(self, view, url):
        if view is self.aba():
            self._mostrar_url(view)
            self._atualizar_botoes()

    def _carga_iniciada(self, view):
        view.carregando = True

        if view is self.aba():
            self.progresso.setValue(5)
            self.progresso.setVisible(True)
            self.btn_recarregar.setText("✕")
            self.btn_recarregar.setToolTip("Parar (Esc)")

    def _progresso(self, view, valor):
        if view is self.aba():
            self.progresso.setValue(max(valor, 5))

    def _carga_terminada(self, view, ok):
        view.carregando = False
        url = view.url().toString()

        if not ok and view is self.aba() and not self._eh_pagina_inicial(view.url()):
            self.statusBar().showMessage(
                "Não foi possível carregar a página. Verifique a internet, o firewall "
                "ou o antivírus (ele pode estar bloqueando o Python).",
                10000,
            )

        if ok and not self.privado and url.startswith(("http://", "https://")):
            self.dados.registrar_historico(view.title(), url)
            self.atualizar_completer()

        if view is self.aba():
            self.progresso.setVisible(False)
            self.btn_recarregar.setText("↻")
            self.btn_recarregar.setToolTip("Recarregar (F5)")
            self._atualizar_botoes()
            self._atualizar_favorito()

    # ----- barra de endereços e botões -----

    def _eh_pagina_inicial(self, url):
        return url.isEmpty() or url.scheme() in ("about", "data")

    def _mostrar_url(self, view):
        url = view.url()

        if self._eh_pagina_inicial(url):
            texto = ""
            nivel = "neutro"
        else:
            texto = url.toString()
            nivel = busca.nivel_seguranca(texto)

        if not self.omnibox.hasFocus():
            self.omnibox.setText(texto)
            self.omnibox.setCursorPosition(0)

        if nivel == "seguro":
            self.selo.setText("🔒")
            self.selo.setToolTip("Conexão segura (HTTPS)")
        elif nivel == "inseguro":
            self.selo.setText("⚠")
            self.selo.setToolTip("Não seguro: este site não usa HTTPS")
            self.selo.setStyleSheet("color: #fbbf24;")
        else:
            self.selo.setText("")
            self.selo.setToolTip("")

        if nivel != "inseguro":
            self.selo.setStyleSheet("")

        self._atualizar_favorito()

    def _atualizar_botoes(self):
        view = self.aba()

        if view is None:
            return

        historico = view.history()
        self.btn_voltar.setEnabled(historico.canGoBack())
        self.btn_avancar.setEnabled(historico.canGoForward())

    def _atualizar_titulo_janela(self, view):
        titulo = view.title()
        base = NOME + (" (Privado)" if self.privado else "")
        self.setWindowTitle((titulo + " — " + base) if titulo else base)

    def focar_omnibox(self):
        self.omnibox.setFocus()
        self.omnibox.selectAll()

    def abrir_do_omnibox(self):
        url, erro = busca.resolver_entrada(self.omnibox.text(), self.dados.config["motor"])

        if erro:
            self.statusBar().showMessage(erro, 5000)
            return

        if url and self.aba() is not None:
            self.aba().setUrl(QUrl(url))
            self.aba().setFocus()

    def _sugestao_escolhida(self, texto):
        self.omnibox.setText(texto)
        self.abrir_do_omnibox()

    def abrir_url(self, url):
        if self.aba() is not None:
            self.aba().setUrl(QUrl(url))

    def recarregar_ou_parar(self):
        view = self.aba()

        if view is None:
            return

        if view.carregando:
            view.stop()
        else:
            view.reload()

    def recarregar(self):
        if self.aba() is not None:
            self.aba().reload()

    def recarregar_sem_cache(self):
        if self.aba() is not None:
            self.aba().triggerPageAction(QWebEnginePage.WebAction.ReloadAndBypassCache)

    def escape(self):
        if self.barra_busca.isVisible():
            self.fechar_localizar()
        elif self.aba() is not None and self.aba().carregando:
            self.aba().stop()

    # =================================================================
    # Página inicial e nova guia
    # =================================================================

    def carregar_pagina_inicial(self, view=None):
        view = view or self.aba()

        if view is None:
            return

        inicial = self.dados.config["pagina_inicial"]

        if inicial and busca.validar_endereco(inicial):
            view.setUrl(QUrl(inicial))
        else:
            view.setHtml(self._html_nova_guia(), QUrl("about:blank"))

    def ir_para_inicio(self):
        self.carregar_pagina_inicial()

    def _html_nova_guia(self):
        atalhos = ""

        for fav in self.dados.favoritos[:8]:
            url = fav["url"]

            if not busca.validar_endereco(url):
                continue

            titulo = html.escape(fav["titulo"][:28])
            atalhos += '<a class="atalho" href="' + html.escape(url, quote=True) + '">' + titulo + "</a>"

        if not atalhos:
            atalhos = '<p class="vazio">Seus favoritos aparecem aqui.</p>'

        privado = (
            '<p class="privado">Navegação privada: histórico e cookies desta janela '
            "não são salvos.</p>" if self.privado else ""
        )

        # Um botão por mecanismo. O formulário usa o endereço e o nome do campo de cada um.
        motor_atual = self.dados.config["motor"]
        botoes = ""

        for chave, (nome, base_url) in busca.MOTORES.items():
            acao, _, resto = base_url.partition("?")
            parametro = resto.rstrip("=") or "q"
            ativo = " ativo" if chave == motor_atual else ""
            botoes += (
                '<button type="button" class="motor' + ativo + '" data-acao="' + html.escape(acao, quote=True)
                + '" data-param="' + html.escape(parametro, quote=True)
                + '" data-nome="' + html.escape(nome, quote=True) + '">' + html.escape(nome) + "</button>"
            )

        nome_atual, url_atual = busca.MOTORES[motor_atual]
        acao_atual, _, resto_atual = url_atual.partition("?")
        param_atual = resto_atual.rstrip("=") or "q"

        return (
            "<!DOCTYPE html><html lang='pt-BR'><head><meta charset='UTF-8'>"
            "<title>Nova guia</title><style>"
            "body{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;"
            "justify-content:center;background:#101116;color:#fff;font-family:Arial,sans-serif}"
            "h1{color:#a78bfa;font-size:42px;margin:0 0 6px}"
            "p{color:#999;margin:4px 0 22px}"
            "form{display:flex;gap:8px;width:min(560px,90vw)}"
            "input{flex:1;min-width:0;padding:14px 18px;border:1px solid #353644;border-radius:26px;"
            "background:#252630;color:#fff;font-size:16px;outline:none}"
            "input:focus{border-color:#8b5cf6}"
            "form button{padding:0 22px;border:0;border-radius:26px;background:#8b5cf6;color:#fff;"
            "font-size:15px;cursor:pointer}"
            ".motores{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;max-width:620px;margin:16px 0 30px}"
            ".motor{padding:7px 14px;border:1px solid #353644;border-radius:999px;background:#191a22;"
            "color:#ccc;font-size:13px;cursor:pointer}"
            ".motor.ativo{border-color:#8b5cf6;color:#fff;background:#2a2340}"
            ".grade{display:flex;flex-wrap:wrap;gap:12px;justify-content:center;max-width:640px}"
            ".atalho{background:#252630;border:1px solid #353644;border-radius:12px;color:#fff;"
            "padding:14px 18px;text-decoration:none;min-width:110px;text-align:center}"
            ".atalho:hover{border-color:#8b5cf6}"
            ".vazio{color:#777}.privado{color:#fbbf24}"
            "</style></head><body><h1>Dark Browser</h1><p>Seu navegador, suas regras.</p>"
            + privado +
            "<form id='f' method='get' action='" + html.escape(acao_atual, quote=True) + "'>"
            "<input id='q' name='" + html.escape(param_atual, quote=True) + "' autofocus autocomplete='off' "
            "placeholder='Pesquisar no " + html.escape(nome_atual, quote=True) + "'>"
            "<button type='submit'>Pesquisar</button></form>"
            "<div class='motores'>" + botoes + "</div>"
            "<div class='grade'>" + atalhos + "</div>"
            "<script>"
            "var f=document.getElementById('f'),q=document.getElementById('q');"
            "document.querySelectorAll('.motor').forEach(function(b){b.addEventListener('click',function(){"
            "f.action=b.dataset.acao;q.name=b.dataset.param;q.placeholder='Pesquisar no '+b.dataset.nome;"
            "document.querySelectorAll('.motor').forEach(function(o){o.classList.remove('ativo')});"
            "b.classList.add('ativo');q.focus();});});"
            "</script></body></html>"
        )

    # =================================================================
    # Favoritos
    # =================================================================

    def _url_atual(self):
        view = self.aba()

        if view is None or self._eh_pagina_inicial(view.url()):
            return None

        return view.url().toString()

    def alternar_favorito(self):
        url = self._url_atual()

        if not url:
            self.statusBar().showMessage("Abra uma página para adicionar aos favoritos.", 4000)
            return

        adicionado = self.dados.alternar_favorito(self.aba().title(), url)
        self.statusBar().showMessage("Favorito adicionado." if adicionado else "Favorito removido.", 3000)
        self.app.atualizar_favoritos_em_todas()

    def _atualizar_favorito(self):
        url = self._url_atual()
        marcado = bool(url) and self.dados.eh_favorito(url)
        self.btn_favorito.setText("★" if marcado else "☆")
        self.btn_favorito.setToolTip("Remover dos favoritos (Ctrl+D)" if marcado else "Adicionar aos favoritos (Ctrl+D)")

    def reconstruir_favoritos(self):
        while self.layout_favoritos.count():
            item = self.layout_favoritos.takeAt(0)

            if item.widget():
                item.widget().deleteLater()

        for fav in self.dados.favoritos[:20]:
            titulo = fav["titulo"] if len(fav["titulo"]) <= 18 else fav["titulo"][:17] + "…"
            botao = self._botao(titulo, fav["url"], lambda _c=False, u=fav["url"]: self.abrir_url(u))
            botao.setStyleSheet("QToolButton { font-size: 13px; padding: 2px 10px; border-radius: 12px; }")
            self.layout_favoritos.addWidget(botao)

        self.layout_favoritos.addStretch()
        self._atualizar_favorito()

    def alternar_barra_favoritos(self, visivel):
        self.dados.definir("barra_favoritos", bool(visivel))
        self.barra_favoritos.setVisible(bool(visivel))

    def gerenciar_favoritos(self):
        def remover(url):
            self.dados.remover_favorito(url)
            self.app.atualizar_favoritos_em_todas()

        DialogoLista(
            self, "Favoritos", list(self.dados.favoritos), self.abrir_url, remover=remover
        ).exec()

    # =================================================================
    # Histórico e completar endereços
    # =================================================================

    def atualizar_completer(self):
        vistos = []
        textos = set()

        for item in reversed(self.dados.historico[-500:]):
            if item["url"] not in textos:
                textos.add(item["url"])
                vistos.append(item["url"])

        for fav in self.dados.favoritos:
            if fav["url"] not in textos:
                textos.add(fav["url"])
                vistos.append(fav["url"])

        self.modelo_completer.setStringList(vistos)

    def mostrar_historico(self):
        if self.privado:
            self.statusBar().showMessage("A janela privada não salva histórico.", 4000)
            return

        def limpar():
            self.dados.limpar_historico()
            self.atualizar_completer()

        DialogoLista(
            self, "Histórico", list(self.dados.historico), self.abrir_url,
            texto_limpar="Limpar histórico", limpar=limpar,
        ).exec()

    # =================================================================
    # Localizar na página
    # =================================================================

    def abrir_localizar(self):
        self.barra_busca.show()
        self.campo_busca.setFocus()
        self.campo_busca.selectAll()

    def fechar_localizar(self):
        if self.barra_busca.isVisible():
            self.barra_busca.hide()

        self.resultado_busca.setText("")

        if self.aba() is not None:
            self.aba().findText("")

    def localizar(self, para_tras):
        view = self.aba()

        if view is None:
            return

        texto = self.campo_busca.text()

        if not texto:
            view.findText("")
            self.resultado_busca.setText("")
            return

        opcoes = QWebEnginePage.FindFlag.FindBackward if para_tras else QWebEnginePage.FindFlag(0)
        view.findText(texto, opcoes)

    def _resultado_localizar(self, view, resultado):
        if view is self.aba() and self.campo_busca.text():
            total = resultado.numberOfMatches()
            atual = resultado.activeMatch()
            self.resultado_busca.setText(str(atual) + "/" + str(total) if total else "0/0")

    # =================================================================
    # Zoom e tela cheia
    # =================================================================

    def zoom(self, passo):
        view = self.aba()

        if view is None:
            return

        fator = 1.0 if passo == 0 else min(5.0, max(0.25, view.zoomFactor() + passo))
        view.setZoomFactor(fator)
        self.statusBar().showMessage("Zoom: " + str(round(fator * 100)) + "%", 2000)

    def alternar_tela_cheia(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def alternar_tela_cheia_pagina(self, ligar):
        self.tela_cheia_pagina = ligar

        if ligar:
            self.showFullScreen()
        else:
            self.showNormal()

    # =================================================================
    # Configurações, privacidade e segurança
    # =================================================================

    def mostrar_motor(self):
        """Atualiza o botão, a dica da barra de endereços e o item marcado no menu."""
        nome = self._nome_motor()
        self.btn_motor.setText(nome + " ▾")
        self.omnibox.setPlaceholderText("Pesquise no " + nome + " ou digite um endereço")
        self.acoes_motor[self.dados.config["motor"]].setChecked(True)

    def definir_motor(self, chave):
        self.dados.definir("motor", chave)

        for janela in self.app.janelas:
            janela.mostrar_motor()

        self.statusBar().showMessage("Pesquisa: " + self._nome_motor(), 3000)

    def definir_https(self, ligado):
        self.dados.definir("https_primeiro", bool(ligado))

    def definir_cookies(self, ligado):
        if not self.privado:
            self.dados.definir("cookies_terceiros", bool(ligado))

    def editar_bloqueio(self):
        self.dados.recarregar_bloqueio()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.dados.arq_bloqueio)))
        QMessageBox.information(
            self,
            NOME,
            "O arquivo bloqueados.txt foi aberto no seu editor.\n\n"
            "Escreva um domínio por linha, salve e reinicie o Dark Browser "
            "(ou use esta opção de novo depois de salvar).",
        )
        self.dados.recarregar_bloqueio()

    def definir_pagina_inicial(self):
        url = self._url_atual()

        if not url:
            self.statusBar().showMessage("Abra uma página para defini-la como inicial.", 4000)
            return

        self.dados.definir("pagina_inicial", url)
        self.statusBar().showMessage("Página inicial definida.", 3000)

    def limpar_dados(self):
        resposta = QMessageBox.question(
            self,
            NOME,
            "Limpar histórico, cookies e cache?\n\nOs favoritos serão mantidos.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if resposta != QMessageBox.StandardButton.Yes:
            return

        self.dados.limpar_historico()
        self.atualizar_completer()
        self.perfil.cookieStore().deleteAllCookies()
        self.perfil.clearHttpCache()
        self.perfil.clearAllVisitedLinks()
        self.statusBar().showMessage("Dados de navegação limpos.", 4000)

    def diagnostico(self):
        achou = re.search(r"Chrome/([\d.]+)", self.perfil.httpUserAgent())
        chromium = achou.group(1) if achou else "desconhecido"

        modos = {
            "seguro": "seguro (sem GPU)",
            "gpu": "com GPU",
            "software": "software",
            "opengl": "OpenGL",
        }

        QMessageBox.information(
            self,
            NOME,
            "Modo de renderização: " + modos.get(MODO_RENDERIZACAO, MODO_RENDERIZACAO) + "\n"
            "Python " + platform.python_version() + "\n"
            "PyQt6 " + PYQT_VERSION_STR + "  (Qt " + QT_VERSION_STR + ")\n"
            "Chromium " + chromium + "\n\n"
            "Se as páginas aparecerem pretas, feche o app e abra de novo com:\n"
            "  python app.py --software\n"
            "ou\n"
            "  python app.py --opengl\n\n"
            "Uma nova guia vai abrir com chrome://gpu, que mostra o estado da placa de vídeo.",
        )

        self.nova_aba("chrome://gpu")

    def closeEvent(self, evento):
        self.app.janela_fechada(self)

        # Apaga as guias antes do perfil (evita avisos do Qt na janela privada)
        for view in self.views:
            view.deleteLater()

        super().closeEvent(evento)


# =====================================================================
# O APLICATIVO (junta tudo)
# =====================================================================

class Aplicativo:
    def __init__(self):
        self.qt = QApplication.instance() or QApplication(sys.argv)
        self.qt.setApplicationName("DarkBrowser")
        self.qt.setOrganizationName("DarkBrowser")
        self.qt.setApplicationDisplayName(NOME)

        pasta = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
        self.dados = Dados(pasta or (Path.home() / ".darkbrowser"))

        self.interceptador = Interceptador(self.dados)
        self.janelas = []
        self.perfil_normal = QWebEngineProfile("DarkBrowser", self.qt)
        self.configurar_perfil(self.perfil_normal, privado=False)

    def configurar_perfil(self, perfil, privado):
        perfil.setUrlRequestInterceptor(self.interceptador)

        s = perfil.settings()
        W = QWebEngineSettings.WebAttribute
        s.setAttribute(W.LocalContentCanAccessFileUrls, False)
        s.setAttribute(W.LocalContentCanAccessRemoteUrls, False)
        s.setAttribute(W.JavascriptCanAccessClipboard, False)
        s.setAttribute(W.AllowRunningInsecureContent, False)
        s.setAttribute(W.WebRTCPublicInterfacesOnly, True)
        s.setAttribute(W.DnsPrefetchEnabled, False)
        s.setAttribute(W.PluginsEnabled, False)
        s.setAttribute(W.FullScreenSupportEnabled, True)
        s.setAttribute(W.ScrollAnimatorEnabled, True)

        # Cookies de terceiros: sempre bloqueados na janela privada
        def filtro(pedido):
            if pedido.thirdParty and (privado or self.dados.config["cookies_terceiros"]):
                return False
            return True

        perfil.cookieStore().setCookieFilter(filtro)

        # Pergunta sempre antes de lembrar uma permissão (Qt 6.8 ou mais novo)
        if hasattr(perfil, "setPersistentPermissionsPolicy"):
            perfil.setPersistentPermissionsPolicy(
                QWebEngineProfile.PersistentPermissionsPolicy.AskEveryTime
            )

        perfil.downloadRequested.connect(self.baixar)

    # ----- downloads -----

    def baixar(self, pedido):
        janela = self.qt.activeWindow()
        nome = os.path.basename(pedido.downloadFileName()) or "arquivo"
        extensao = os.path.splitext(nome)[1].lower()
        origem = pedido.url().host() or "este site"

        aviso = ""
        if extensao in EXTENSOES_PERIGOSAS:
            aviso = (
                "\n\nATENÇÃO: este tipo de arquivo (" + extensao + ") pode conter "
                "um programa. Só baixe se você confia no site."
            )

        resposta = QMessageBox.question(
            janela,
            NOME,
            "Baixar \"" + nome + "\" de " + origem + "?" + aviso,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if resposta != QMessageBox.StandardButton.Yes:
            pedido.cancel()
            return

        pasta = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        caminho, _ = QFileDialog.getSaveFileName(janela, "Salvar como", os.path.join(pasta, nome))

        if not caminho:
            pedido.cancel()
            return

        pedido.setDownloadDirectory(os.path.dirname(caminho))
        pedido.setDownloadFileName(os.path.basename(caminho))
        pedido.isFinishedChanged.connect(lambda: self._download_terminou(pedido, janela))
        pedido.accept()

        if isinstance(janela, Janela):
            janela.statusBar().showMessage("Baixando " + nome + "...", 4000)

    def _download_terminou(self, pedido, janela):
        if isinstance(janela, Janela):
            janela.statusBar().showMessage("Download concluído: " + pedido.downloadFileName(), 6000)

    # ----- janelas -----

    def nova_janela(self, privado=False, url=None):
        janela = Janela(self, privado=privado)
        self.janelas.append(janela)
        janela.show()
        janela.nova_aba(url)
        return janela

    def janela_fechada(self, janela):
        if janela in self.janelas:
            self.janelas.remove(janela)

    def atualizar_favoritos_em_todas(self):
        for janela in self.janelas:
            janela.reconstruir_favoritos()
            janela.atualizar_completer()

    def sair(self):
        for janela in list(self.janelas):
            janela.close()

        self.qt.quit()


def principal():
    app = Aplicativo()
    url = None

    if len(sys.argv) > 1:
        url, _ = busca.resolver_entrada(" ".join(sys.argv[1:]), app.dados.config["motor"])

    app.nova_janela(url=url)
    sys.exit(app.qt.exec())


if __name__ == "__main__":
    principal()
