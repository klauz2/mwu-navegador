"use strict";

// ==================================
// ELEMENTOS DA PÁGINA
// ==================================

const formBusca = document.getElementById("formBusca");
const endereco = document.getElementById("endereco");
const mensagem = document.getElementById("mensagem");

const btnVoltar = document.getElementById("btnVoltar");
const btnAvancar = document.getElementById("btnAvancar");
const btnRecarregar = document.getElementById("btnRecarregar");
const btnInicio = document.getElementById("btnInicio");

const motor = document.getElementById("motor");
const modoAbrir = document.getElementById("modoAbrir");
const chkHistorico = document.getElementById("chkHistorico");

// As três telas do app (só uma aparece por vez)
const telas = {
    inicio: document.getElementById("telaInicial"),
    resultados: document.getElementById("telaResultados"),
    site: document.getElementById("telaSite")
};

// Tela inicial
const blocoRecentes = document.getElementById("blocoRecentes");
const listaRecentes = document.getElementById("listaRecentes");
const btnLimpar = document.getElementById("btnLimpar");

// Tela de resultados
const tituloResultados = document.getElementById("tituloResultados");
const statusResultados = document.getElementById("statusResultados");
const listaResultados = document.getElementById("listaResultados");
const artigo = document.getElementById("artigo");
const artigoTexto = document.getElementById("artigoTexto");
const artigoLink = document.getElementById("artigoLink");

// Tela do visualizador de páginas
const siteHost = document.getElementById("siteHost");
const btnAbrirFora = document.getElementById("btnAbrirFora");
const carregando = document.getElementById("carregando");
const cartaoBloqueado = document.getElementById("cartaoBloqueado");
const btnTentar = document.getElementById("btnTentar");
const visualizador = document.getElementById("visualizador");


// ==================================
// CONFIGURAÇÕES FIXAS
// ==================================

// Buscadores que abrem dentro do visualizador (iframe)
const motores = {

    google: "https://www.google.com/search?q=",

    bing: "https://www.bing.com/search?q=",

    duck: "https://duckduckgo.com/?q=",

    yahoo: "https://search.yahoo.com/search?p="

};

// Buscador que mostra os resultados com o próprio código do app
const MOTOR_INTERNO = "wikipedia";
const MOTOR_PADRAO = "google";

// Como abrir sites e pesquisas: mesma aba, nova aba ou dentro do app (iframe)
const MODOS_ABRIR = ["mesma", "nova", "app"];
const API_WIKIPEDIA = "https://pt.wikipedia.org/w/api.php";

// Sites que proíbem ser exibidos dentro de outra página
const SITES_QUE_BLOQUEIAM = [
    "google.com",
    "youtube.com",
    "facebook.com",
    "instagram.com",
    "x.com",
    "twitter.com"
];

const MAX_RECENTES = 15;


// ==================================
// PREFERÊNCIAS SALVAS (localStorage)
// ==================================

function lerPreferencia(chave, padrao) {

    try {

        const valor = localStorage.getItem(chave);

        return valor === null ? padrao : valor;

    } catch (erro) {

        return padrao;

    }

}

function salvarPreferencia(chave, valor) {

    try {

        localStorage.setItem(chave, valor);

    } catch (erro) {

        console.log("Não foi possível salvar a preferência.");

    }

}

// Confere se o nome do buscador existe de verdade
function motorValido(nome) {

    return nome === MOTOR_INTERNO ||
           Object.prototype.hasOwnProperty.call(motores, nome);

}

const motorSalvo = lerPreferencia("motor", MOTOR_PADRAO);

if (motorValido(motorSalvo)) {
    motor.value = motorSalvo;
}

const modoSalvo = lerPreferencia("modo", "mesma");

if (MODOS_ABRIR.includes(modoSalvo)) {
    modoAbrir.value = modoSalvo;
}

chkHistorico.checked = lerPreferencia("historico", "sim") === "sim";

motor.addEventListener("change", function() {

    salvarPreferencia("motor", motor.value);

});

modoAbrir.addEventListener("change", function() {

    salvarPreferencia("modo", modoAbrir.value);

});

chkHistorico.addEventListener("change", function() {

    salvarPreferencia("historico", chkHistorico.checked ? "sim" : "nao");

});


// ==================================
// PESQUISAS RECENTES
// ==================================

function lerRecentes() {

    try {

        const lista = JSON.parse(lerPreferencia("recentes", "[]"));

        // Só aceita uma lista de textos (não confia no que foi salvo)
        if (!Array.isArray(lista)) {
            return [];
        }

        return lista
            .filter(function(item) { return typeof item === "string"; })
            .slice(0, MAX_RECENTES);

    } catch (erro) {

        return [];

    }

}

function guardarRecente(texto) {

    if (!chkHistorico.checked) {
        return;
    }

    const lista = lerRecentes().filter(function(item) {
        return item !== texto;
    });

    lista.unshift(texto);

    salvarPreferencia("recentes", JSON.stringify(lista.slice(0, MAX_RECENTES)));

}

function mostrarRecentes() {

    const lista = lerRecentes();

    listaRecentes.replaceChildren();

    lista.forEach(function(texto) {

        const item = document.createElement("li");
        const botao = document.createElement("button");

        botao.type = "button";
        botao.className = "recente";
        botao.textContent = texto;

        botao.addEventListener("click", function() {

            endereco.value = texto;
            pesquisar();

        });

        item.appendChild(botao);
        listaRecentes.appendChild(item);

    });

    blocoRecentes.hidden = lista.length === 0;

}

btnLimpar.addEventListener("click", function() {

    salvarPreferencia("recentes", "[]");
    mostrarRecentes();

});


// ==================================
// MENSAGENS NA TELA (no lugar do alert)
// ==================================

function mostrarMensagem(texto) {

    mensagem.textContent = texto;
    mensagem.hidden = false;

}

function limparMensagem() {

    mensagem.textContent = "";
    mensagem.hidden = true;

}


// ==================================
// VALIDAR ENDEREÇO
// ==================================

// Parece um site? (tem ponto, sem espaços, formato de endereço)
function pareceSite(texto) {

    return !texto.includes(" ") &&
        /^(https?:\/\/)?[a-z0-9-]+(\.[a-z0-9-]+)+([/:?#].*)?$/i.test(texto);

}

function validarEndereco(texto) {

    let destino = texto;

    // Recusar protocolos não permitidos (javascript:, file:, data:...)
    // O trecho (?!\d+...) deixa passar "site.com:8080", que é porta, não protocolo
    if (/^[a-z][a-z0-9+.-]*:(?!\d+([/?#]|$))/i.test(destino) &&
        !/^https?:\/\//i.test(destino)) {

        return null;
    }

    // Adicionar HTTPS quando necessário
    if (!/^https?:\/\//i.test(destino)) {

        destino = "https://" + destino;

    }

    try {

        const url = new URL(destino);

        if (
            !["https:", "http:"].includes(url.protocol) ||
            !url.hostname.includes(".")
        ) {

            return null;

        }

        // Recusa endereços com usuário e senha embutidos (truque comum de golpe)
        if (url.username || url.password) {

            return null;

        }

        return url.href;

    } catch (erro) {

        return null;

    }

}


// ==================================
// NAVEGAÇÃO DO APP (histórico próprio)
// ==================================

// Cada "estado" é uma página do app:
//   { tipo: "inicio" }
//   { tipo: "site", valor: "https://..." }
//   { tipo: "resultados", valor: "texto pesquisado" }
//   { tipo: "artigo", valor: "123", titulo: "Título" }

let pilha = [{ tipo: "inicio" }];
let posicao = 0;

// Numera cada pedido para ignorar respostas antigas da internet
let pedidoAtual = 0;

try {
    history.replaceState({ i: 0 }, "");
} catch (erro) {
    console.log("Histórico do navegador indisponível.");
}

function navegarPara(estado) {

    // Ao navegar a partir do meio do histórico, o "avançar" antigo é descartado
    pilha = pilha.slice(0, posicao + 1);
    pilha.push(estado);
    posicao = pilha.length - 1;

    try {
        history.pushState({ i: posicao }, "");
    } catch (erro) {
        console.log("Histórico do navegador indisponível.");
    }

    mostrar(estado);

}

function ativarTela(nome) {

    Object.keys(telas).forEach(function(chave) {
        telas[chave].hidden = chave !== nome;
    });

    // No visualizador, a tela vira um app de tela cheia
    document.body.classList.toggle("navegando", nome === "site");

}

function atualizarBotoes() {

    btnVoltar.disabled = posicao <= 0;
    btnAvancar.disabled = posicao >= pilha.length - 1;

}

function mostrar(estado) {

    pedidoAtual++;
    limparMensagem();

    if (estado.tipo === "site") {

        endereco.value = estado.valor;
        ativarTela("site");
        carregarSite(estado);

    } else if (estado.tipo === "resultados") {

        endereco.value = estado.valor;
        ativarTela("resultados");
        buscarNaWikipedia(estado.valor);

    } else if (estado.tipo === "artigo") {

        ativarTela("resultados");
        mostrarArtigo(estado.valor, estado.titulo);

    } else {

        endereco.value = "";
        ativarTela("inicio");
        mostrarRecentes();
        document.title = "Dark Browser";

    }

    atualizarBotoes();

}

btnVoltar.addEventListener("click", function() {

    if (posicao > 0) {
        history.back();
    }

});

btnAvancar.addEventListener("click", function() {

    if (posicao < pilha.length - 1) {
        history.forward();
    }

});

btnRecarregar.addEventListener("click", function() {

    mostrar(pilha[posicao]);

});

btnInicio.addEventListener("click", function() {

    if (pilha[posicao].tipo !== "inicio") {
        navegarPara({ tipo: "inicio" });
    }

});

// Botão voltar/avançar do próprio navegador ou do celular
window.addEventListener("popstate", function(evento) {

    let indice = evento.state && typeof evento.state.i === "number"
        ? evento.state.i
        : 0;

    if (indice < 0 || indice >= pilha.length) {
        indice = 0;
    }

    posicao = indice;
    mostrar(pilha[posicao]);

});


// ==================================
// VISUALIZADOR DE PÁGINAS (o "WebView")
// ==================================

function hostBloqueia(url) {

    const host = new URL(url).hostname.toLowerCase();

    return SITES_QUE_BLOQUEIAM.some(function(dominio) {
        return host === dominio || host.endsWith("." + dominio);
    });

}

function carregarSite(estado) {

    const host = new URL(estado.valor).hostname;
    const bloqueia = !estado.forcar && hostBloqueia(estado.valor);

    siteHost.textContent = host;
    document.title = host + " – Dark Browser";

    cartaoBloqueado.hidden = !bloqueia;
    visualizador.hidden = bloqueia;
    carregando.hidden = bloqueia;

    if (bloqueia) {

        visualizador.src = "about:blank";
        return;

    }

    visualizador.src = estado.valor;

}

visualizador.addEventListener("load", function() {

    carregando.hidden = true;

});

btnTentar.addEventListener("click", function() {

    pilha[posicao].forcar = true;
    mostrar(pilha[posicao]);

});

btnAbrirFora.addEventListener("click", function() {

    const estado = pilha[posicao];

    if (estado.tipo === "site") {
        window.open(estado.valor, "_blank", "noopener,noreferrer");
    }

});


// ==================================
// RESULTADOS DENTRO DO APP (Wikipedia)
// ==================================

async function consultarWikipedia(parametros) {

    const consulta = new URLSearchParams(Object.assign({
        format: "json",
        origin: "*"
    }, parametros));

    const resposta = await fetch(API_WIKIPEDIA + "?" + consulta.toString());

    if (!resposta.ok) {
        throw new Error("Erro " + resposta.status);
    }

    return resposta.json();

}

// Converte um trecho com tags HTML em texto simples (sem executar nada)
function htmlParaTexto(html) {

    const documento = new DOMParser().parseFromString(html, "text/html");

    return documento.body.textContent || "";

}

function criarResultado(item) {

    const li = document.createElement("li");
    const titulo = document.createElement("button");
    const trecho = document.createElement("p");

    li.className = "resultado";

    titulo.type = "button";
    titulo.className = "resultado-titulo";
    titulo.textContent = item.title;

    titulo.addEventListener("click", function() {

        navegarPara({
            tipo: "artigo",
            valor: String(item.pageid),
            titulo: item.title
        });

    });

    trecho.textContent = htmlParaTexto(item.snippet || "") + "…";

    li.appendChild(titulo);
    li.appendChild(trecho);

    return li;

}

async function buscarNaWikipedia(termo) {

    const meuPedido = pedidoAtual;

    document.title = termo + " – Dark Browser";
    tituloResultados.textContent = "Resultados para “" + termo + "”";
    statusResultados.textContent = "Buscando...";
    listaResultados.replaceChildren();
    listaResultados.hidden = false;
    artigo.hidden = true;

    try {

        const dados = await consultarWikipedia({
            action: "query",
            list: "search",
            srsearch: termo,
            srlimit: "10"
        });

        if (meuPedido !== pedidoAtual) {
            return;
        }

        const itens = (dados.query && dados.query.search) || [];

        if (itens.length === 0) {

            statusResultados.textContent = "Nenhum resultado encontrado.";
            return;

        }

        statusResultados.textContent = itens.length + " resultados da Wikipedia:";

        itens.forEach(function(item) {
            listaResultados.appendChild(criarResultado(item));
        });

    } catch (erro) {

        if (meuPedido === pedidoAtual) {
            statusResultados.textContent =
                "Não foi possível buscar agora. Verifique sua conexão com a internet.";
        }

    }

}

async function mostrarArtigo(id, titulo) {

    const meuPedido = pedidoAtual;

    document.title = titulo + " – Dark Browser";
    tituloResultados.textContent = titulo;
    listaResultados.replaceChildren();
    listaResultados.hidden = true;
    artigo.hidden = true;

    // O id vem da internet: só aceita números
    if (!/^\d+$/.test(id)) {

        statusResultados.textContent = "Artigo inválido.";
        return;

    }

    statusResultados.textContent = "Carregando artigo...";

    try {

        const dados = await consultarWikipedia({
            action: "query",
            prop: "extracts",
            exintro: "1",
            explaintext: "1",
            redirects: "1",
            pageids: id
        });

        if (meuPedido !== pedidoAtual) {
            return;
        }

        const pagina = dados.query && dados.query.pages && dados.query.pages[id];

        artigoTexto.textContent = (pagina && pagina.extract) ||
            "Este artigo não tem um resumo disponível.";

        artigoLink.href = "https://pt.wikipedia.org/?curid=" + id;

        statusResultados.textContent = "";
        artigo.hidden = false;

    } catch (erro) {

        if (meuPedido === pedidoAtual) {
            statusResultados.textContent =
                "Não foi possível carregar o artigo. Verifique sua conexão.";
        }

    }

}


// ==================================
// PESQUISAR
// ==================================

function pesquisar() {

    const texto = endereco.value.trim();

    limparMensagem();

    if (!texto) {

        endereco.focus();
        return;

    }

    let estado;

    if (pareceSite(texto)) {

        const url = validarEndereco(texto);

        if (!url) {

            mostrarMensagem("Endereço inválido ou não permitido.");
            return;

        }

        estado = { tipo: "site", valor: url };

    } else if (motor.value === MOTOR_INTERNO) {

        estado = { tipo: "resultados", valor: texto };

    } else if (motorValido(motor.value)) {

        estado = {
            tipo: "site",
            valor: motores[motor.value] + encodeURIComponent(texto)
        };

    } else {

        mostrarMensagem("Selecione um mecanismo de pesquisa válido.");
        return;

    }

    guardarRecente(texto);

    // Sites e pesquisas externos seguem a opção escolhida nas configurações
    if (estado.tipo === "site" && modoAbrir.value === "mesma") {

        window.location.assign(estado.valor);
        return;

    }

    if (estado.tipo === "site" && modoAbrir.value === "nova") {

        window.open(estado.valor, "_blank", "noopener,noreferrer");
        return;

    }

    navegarPara(estado);

    // Fecha o teclado do celular
    endereco.blur();

}


// ==================================
// EVENTOS DA BARRA DE PESQUISA
// ==================================

// O formulário cuida do clique em "Ir" e da tecla Enter
formBusca.addEventListener("submit", function(evento) {

    evento.preventDefault();
    pesquisar();

});


// ==================================
// INÍCIO
// ==================================

mostrar(pilha[0]);
