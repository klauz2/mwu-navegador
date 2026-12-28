# Dark Browser: arquivos corrigidos

## Tela preta no app de computador (app.py)

Na sua captura a janela, as guias e a barra de endereços aparecem normais (o título da aba até
mostra "YouTube"), mas a área da página fica toda preta. Isso é problema de **desenho pela placa
de vídeo (GPU)**: o driver falha ao pintar a página. Eu confirmei em teste que o app pinta as
páginas corretamente quando a GPU não é usada. Não consegui reproduzir a tela preta aqui, porque
depende da sua placa de vídeo e do seu driver.

**O que mudou no `app.py`:** agora o padrão é o **modo seguro (sem GPU)**. É um pouco menos
rápido, mas funciona em qualquer computador. Basta rodar como sempre:

```
python app.py
```

Se ainda ficar preto, tente nesta ordem (feche o app antes de cada tentativa):

```
python app.py --software     (desenho 100% por software)
python app.py --opengl       (usa OpenGL no lugar do Direct3D)
```

Para usar a placa de vídeo de novo (mais rápido), rode `python app.py --gpu`.

No menu (⋮) há "Diagnóstico de renderização (tela preta)...": mostra o modo em uso, as versões do
Python, do PyQt6 e do Chromium, e abre `chrome://gpu`. Se continuar preto, me envie esse texto.

Também ajudam: atualizar o driver de vídeo (site da NVIDIA, AMD ou Intel) e ter o Windows atualizado.

## Pesquisar com Google e outros mecanismos dentro do app

Tudo abre dentro do Dark Browser, sem usar outro navegador:

- Botão **Google ▾** ao lado da barra de endereços: troca o mecanismo na hora
  (Google, Bing, DuckDuckGo, Yahoo, Brave, Ecosia, Qwant e Yandex)
- Barra de endereços: texto vira pesquisa no mecanismo escolhido; `youtube.com` abre o site
- Nova guia (Ctrl+T): tem uma caixa de pesquisa e um botão para cada mecanismo

---

## O que estava impedindo de pesquisar (versão site)

O `index.html` chamava `style.css` e `script.js`, mas na sua pasta os arquivos tinham
outros nomes (`style_ad4c4b.css` e `script_f9a21f.js`). Como o nome não bate, o navegador
não acha o JavaScript, e sem ele a barra de pesquisa não faz nada: o formulário só recarrega
a página (o endereço fica `...index.html?q=youtube.com`).

Também havia, na mesma pasta, um `script.js` e um `style.css` ANTIGOS. Quando o nome bate
com o arquivo velho, o site novo carrega o código velho, e a pesquisa falha do mesmo jeito.

Testei os três casos em um navegador de verdade:

| Pasta                                   | JavaScript | Pesquisar "youtube.com" |
|-----------------------------------------|------------|-------------------------|
| Nomes certos (index, style, script)     | carrega    | abre https://youtube.com |
| Como você enviou (nomes com letras)     | não carrega| recarrega a página (?q=) |
| HTML novo + script.js/style.css antigos | código velho | recarrega a página (?q=) |

**Correção:** `dark-browser.html` tem tudo dentro de um arquivo só (HTML, CSS e JavaScript).
Não depende de nenhum outro arquivo, então não tem como errar o nome. Para usar:

1. Apague (ou ignore) os arquivos antigos: index.html, style.css, script.js e as cópias
   com `_1` ou letras no nome.
2. Abra `dark-browser.html` no navegador do celular ou do computador.
3. Digite `youtube.com` (abre o site) ou `receita de bolo` (pesquisa no Google).

Teste feito: com este arquivo, `youtube.com` abre https://youtube.com/ e `gato` abre a
pesquisa do Google.

## Versão para computador (app.py)

Os arquivos que você enviou (app.py, busca.py) estavam iguais aos que eu entreguei, e nos meus
testes eles funcionaram (guias, pesquisa, HTTPS com cookies, histórico, favoritos, downloads).
O arquivo `busca_cpython-314.pyc` mostra que você usa Python 3.14. Não consegui reproduzir
falha de pesquisa no app. Ajustes feitos no `app.py`:

- Clicar numa sugestão da barra de endereços agora abre a página (antes só preenchia o texto)
- Se uma página não carregar, aparece um aviso na barra de baixo, em vez de parecer que nada aconteceu
- Páginas de erro do navegador (chrome-error) liberadas, por segurança contra tela em branco

Se no app o YouTube ainda não abrir, faça este teste:

1. Abra o Prompt de Comando na pasta e rode: `python app.py https://www.youtube.com`
2. Se aparecer uma página de erro do navegador, o problema é a rede: firewall do Windows
   (permita o python.exe quando ele perguntar), antivírus que bloqueia o Python, ou proxy/VPN.
3. Se aparecer texto vermelho no Prompt de Comando, me envie esse texto.
4. Para ver a versão do PyQt6: `pip show PyQt6 PyQt6-WebEngine`. Se a instalação falhar no
   Python 3.14, instale o Python 3.12 ou 3.13.

Pode apagar a pasta `__pycache__` e o arquivo `.pyc`: o Python recria sozinho.
