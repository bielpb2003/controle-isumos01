import os
import sqlite3
from datetime import datetime

from flask import Flask, render_template, request, redirect, session
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "chave-local-provisoria-nao-usar-em-producao"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BANCO = os.path.join(BASE_DIR, "insumos.db")

UNIDADES = [
    "Santo Antonio",
    "Dionysia",
    "Salem Bechara"
]

PRODUTOS_INICIAIS = [
    "Luvas P", "Luvas M", "Luvas G",
    "Máscaras descartáveis", "Cera", "Cotonete",
    "Gel Shaving", "Lâminas", "Gola Higiênica",
    "Papel entre folha", "Pós-Barba", "Essência",
    "Progressiva", "Botox", "Selagem", "Shampoo",
    "Shampoo Anti-Resíduo", "Água Natural",
    "Água com Gás", "Coca-Cola", "Coca-Cola Zero",
    "Red Bull", "Red Bull Light", "Suco", "Café",
    "Colher de Café", "Copo de Café", "Copo de Água",
    "Adoçante", "Algodão", "Álcool",
    "Protetor Assento", "Água Micelar", "Açúcar",
    "Sabonete Líquido", "Detergente", "Entre folhas",
    "Papel Higiênico", "Álcool em Gel"
]


def conectar():
    conexao = sqlite3.connect(BANCO)
    conexao.row_factory = sqlite3.Row
    return conexao


def criar_banco():
    conexao = conectar()
    conexao.execute("PRAGMA foreign_keys = ON")

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            usuario TEXT UNIQUE NOT NULL,
            senha TEXT NOT NULL,
            unidade TEXT NOT NULL,
            tipo TEXT NOT NULL
        )
    """)

    colunas_usuarios = [
        coluna["name"]
        for coluna in conexao.execute(
            "PRAGMA table_info(usuarios)"
        ).fetchall()
    ]

    if "nome" not in colunas_usuarios:
        conexao.execute(
            "ALTER TABLE usuarios ADD COLUMN nome TEXT"
        )

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS produtos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            categoria TEXT,
            unidade_medida TEXT,
            ativo INTEGER DEFAULT 1
        )
    """)

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS estoques (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            produto_id INTEGER NOT NULL,
            unidade TEXT NOT NULL,
            quantidade_atual INTEGER NOT NULL DEFAULT 0,
            quantidade_minima INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (produto_id) REFERENCES produtos(id),
            UNIQUE (produto_id, unidade)
        )
    """)

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS solicitacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            nome_funcionario TEXT NOT NULL,
            unidade TEXT NOT NULL,
            data_hora TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pendente',
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        )
    """)

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS itens_solicitacao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            solicitacao_id INTEGER NOT NULL,
            produto_id INTEGER NOT NULL,
            quantidade_solicitada INTEGER NOT NULL,
            estoque_no_momento INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (solicitacao_id) REFERENCES solicitacoes(id),
            FOREIGN KEY (produto_id) REFERENCES produtos(id)
        )
    """)

    contas = [
        ("Patrick", "patrick", "Patrick123!", "Santo Antonio", "funcionario"),
        ("Gabriel", "gabriel", "Gabriel123!", "Dionysia", "funcionario"),
        ("Guilherme", "guilherme", "Guilherme123!", "Salem Bechara", "funcionario"),
        ("William", "william", "William123!", "Todas as unidades", "proprietario")
    ]

    for nome, usuario, senha, unidade, tipo in contas:
        existe = conexao.execute(
            "SELECT id FROM usuarios WHERE usuario = ?",
            (usuario,)
        ).fetchone()

        if existe is None:
            senha_protegida = generate_password_hash(senha)

            conexao.execute("""
                INSERT INTO usuarios
                (nome, usuario, senha, unidade, tipo)
                VALUES (?, ?, ?, ?, ?)
            """, (nome, usuario, senha_protegida, unidade, tipo))

    for nome_produto in PRODUTOS_INICIAIS:
        conexao.execute("""
            INSERT INTO produtos (nome)
            SELECT ?
            WHERE NOT EXISTS (
                SELECT 1 FROM produtos WHERE nome = ?
            )
        """, (nome_produto, nome_produto))

    produtos = conexao.execute(
        "SELECT id FROM produtos"
    ).fetchall()

    for produto in produtos:
        for unidade in UNIDADES:
            conexao.execute("""
                INSERT OR IGNORE INTO estoques
                (produto_id, unidade, quantidade_atual)
                VALUES (?, ?, 0)
            """, (produto["id"], unidade))

    conexao.commit()
    conexao.close()


# Cria e prepara o banco também quando o Gunicorn importa o aplicativo.
criar_banco()


@app.route("/")
def inicio():
    if "usuario" in session:
        return redirect("/painel")
    return redirect("/login")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario = request.form.get("usuario", "").strip().lower()
        senha = request.form.get("senha", "")

        conexao = conectar()
        conta = conexao.execute("""
            SELECT * FROM usuarios WHERE usuario = ?
        """, (usuario,)).fetchone()
        conexao.close()

        if conta and check_password_hash(conta["senha"], senha):
            session.clear()
            session["usuario"] = conta["usuario"]
            session["nome"] = conta["nome"]
            session["usuario_id"] = conta["id"]
            session["unidade"] = conta["unidade"]
            session["tipo"] = conta["tipo"]
            return redirect("/painel")

        return render_template(
            "login.html",
            erro="Usuário ou senha incorretos."
        )

    return render_template("login.html")


@app.route("/painel")
def painel():
    if "usuario" not in session:
        return redirect("/login")

    return render_template(
        "dashboard.html",
        nome=session["nome"],
        usuario=session["usuario"],
        unidade=session["unidade"],
        tipo=session["tipo"]
    )


@app.route("/produtos", methods=["GET", "POST"])
def produtos():
    if "usuario" not in session:
        return redirect("/login")

    conexao = conectar()

    if request.method == "POST":
        if session["tipo"] != "proprietario":
            conexao.close()
            return "Acesso não autorizado", 403

        nome = request.form.get("nome", "").strip()
        categoria = request.form.get("categoria", "").strip()
        unidade_medida = request.form.get(
            "unidade_medida", ""
        ).strip()

        if nome:
            conexao.execute("""
                INSERT INTO produtos
                (nome, categoria, unidade_medida)
                VALUES (?, ?, ?)
            """, (nome, categoria, unidade_medida))

            novo_produto = conexao.execute("""
                SELECT id FROM produtos
                WHERE nome = ?
                ORDER BY id DESC LIMIT 1
            """, (nome,)).fetchone()

            for unidade in UNIDADES:
                conexao.execute("""
                    INSERT OR IGNORE INTO estoques
                    (produto_id, unidade, quantidade_atual)
                    VALUES (?, ?, 0)
                """, (novo_produto["id"], unidade))

            conexao.commit()

        conexao.close()
        return redirect("/produtos")

    lista_produtos = conexao.execute("""
        SELECT * FROM produtos
        WHERE ativo = 1
        ORDER BY nome
    """).fetchall()

    conexao.close()

    return render_template(
        "produtos.html",
        tipo=session["tipo"],
        produtos=lista_produtos
    )


@app.route("/estoque", methods=["GET", "POST"])
def estoque():
    if "usuario" not in session:
        return redirect("/login")

    conexao = conectar()

    if session["tipo"] == "proprietario":
        unidade = request.args.get("unidade", UNIDADES[0])

        if request.method == "POST":
            unidade = request.form.get("unidade", "")

        if unidade not in UNIDADES:
            conexao.close()
            return "Unidade inválida", 400
    else:
        unidade = session["unidade"]

    if request.method == "POST":
        if session["tipo"] == "proprietario":
            unidade = request.form.get("unidade", unidade)

            if unidade not in UNIDADES:
                conexao.close()
                return "Unidade inválida", 400

        produtos = conexao.execute("""
            SELECT id FROM produtos WHERE ativo = 1
        """).fetchall()

        for produto in produtos:
            campo = f"estoque_{produto['id']}"

            try:
                quantidade = int(request.form.get(campo, "0"))
            except (ValueError, TypeError):
                quantidade = -1

            if quantidade < 0:
                conexao.close()
                return "Quantidade inválida", 400

            conexao.execute("""
                UPDATE estoques
                SET quantidade_atual = ?
                WHERE produto_id = ? AND unidade = ?
            """, (quantidade, produto["id"], unidade))

        conexao.commit()
        conexao.close()
        return redirect(f"/estoque?unidade={unidade}")

    lista_estoque = conexao.execute("""
        SELECT
            produtos.id,
            produtos.nome,
            produtos.categoria,
            produtos.unidade_medida,
            estoques.quantidade_atual
        FROM produtos
        LEFT JOIN estoques
            ON produtos.id = estoques.produto_id
            AND estoques.unidade = ?
        WHERE produtos.ativo = 1
        ORDER BY produtos.nome
    """, (unidade,)).fetchall()

    conexao.close()

    return render_template(
        "estoque.html",
        produtos=lista_estoque,
        unidade=unidade,
        unidades=UNIDADES,
        tipo=session["tipo"]
    )


@app.route("/solicitar", methods=["GET", "POST"])
def solicitar():
    if "usuario" not in session:
        return redirect("/login")

    if session["tipo"] != "funcionario":
        return "Somente funcionários podem acessar esta página.", 403

    unidade = session["unidade"]

    if request.method == "GET":
        conexao = conectar()

        lista_produtos = conexao.execute("""
            SELECT
                produtos.id,
                produtos.nome,
                produtos.unidade_medida,
                estoques.quantidade_atual
            FROM produtos
            LEFT JOIN estoques
                ON produtos.id = estoques.produto_id
                AND estoques.unidade = ?
            WHERE produtos.ativo = 1
            ORDER BY produtos.nome
        """, (unidade,)).fetchall()

        conexao.close()

        return render_template(
            "solicitar.html",
            produtos=lista_produtos,
            unidade=unidade
        )

    conexao = conectar()

    produtos = conexao.execute("""
        SELECT id FROM produtos WHERE ativo = 1
    """).fetchall()

    itens = []

    for produto in produtos:
        produto_id = produto["id"]

        try:
            quantidade = int(
                request.form.get(f"quantidade_{produto_id}", "0")
            )
        except (ValueError, TypeError):
            quantidade = 0

        if quantidade < 0:
            conexao.close()
            return "Quantidade inválida.", 400

        if quantidade > 0:
            estoque_atual = conexao.execute("""
                SELECT quantidade_atual
                FROM estoques
                WHERE produto_id = ? AND unidade = ?
            """, (produto_id, unidade)).fetchone()

            quantidade_em_estoque = (
                estoque_atual["quantidade_atual"]
                if estoque_atual else 0
            )

            itens.append((
                produto_id,
                quantidade,
                quantidade_em_estoque
            ))

    if not itens:
        conexao.close()
        return "Selecione pelo menos um produto para solicitar.", 400

    data_hora = datetime.now().strftime("%d/%m/%Y %H:%M")

    cursor = conexao.execute("""
        INSERT INTO solicitacoes
        (usuario_id, nome_funcionario, unidade, data_hora, status)
        VALUES (?, ?, ?, ?, 'Pendente')
    """, (
        session["usuario_id"],
        session["nome"],
        unidade,
        data_hora
    ))

    solicitacao_id = cursor.lastrowid

    for produto_id, quantidade, estoque_atual in itens:
        conexao.execute("""
            INSERT INTO itens_solicitacao
            (solicitacao_id, produto_id,
             quantidade_solicitada, estoque_no_momento)
            VALUES (?, ?, ?, ?)
        """, (
            solicitacao_id,
            produto_id,
            quantidade,
            estoque_atual
        ))

    conexao.commit()
    conexao.close()

    return redirect("/historico")


@app.route("/historico")
def historico():
    if "usuario" not in session:
        return redirect("/login")

    conexao = conectar()

    if session["tipo"] == "proprietario":
        solicitacoes = conexao.execute("""
            SELECT * FROM solicitacoes ORDER BY id DESC
        """).fetchall()
    else:
        solicitacoes = conexao.execute("""
            SELECT * FROM solicitacoes
            WHERE usuario_id = ?
            ORDER BY id DESC
        """, (session["usuario_id"],)).fetchall()

    lista = []

    for solicitacao in solicitacoes:
        itens = conexao.execute("""
            SELECT
                produtos.nome,
                itens_solicitacao.quantidade_solicitada,
                itens_solicitacao.estoque_no_momento
            FROM itens_solicitacao
            JOIN produtos
                ON produtos.id = itens_solicitacao.produto_id
            WHERE itens_solicitacao.solicitacao_id = ?
        """, (solicitacao["id"],)).fetchall()

        lista.append({
            "solicitacao": solicitacao,
            "itens": itens
        })

    conexao.close()

    return render_template(
        "historico.html",
        solicitacoes=lista,
        tipo=session["tipo"]
    )


@app.route("/solicitacoes")
def solicitacoes():
    if "usuario" not in session:
        return redirect("/login")

    if session["tipo"] != "proprietario":
        return "Acesso não autorizado", 403

    return redirect("/historico")


@app.route("/solicitacao/<int:solicitacao_id>/status", methods=["POST"])
def atualizar_status(solicitacao_id):
    if "usuario" not in session:
        return redirect("/login")

    if session["tipo"] != "proprietario":
        return "Acesso não autorizado", 403

    status = request.form.get("status", "")

    status_validos = ["Pendente", "Comprado", "Entregue"]

    if status not in status_validos:
        return "Status inválido", 400

    conexao = conectar()

    conexao.execute("""
        UPDATE solicitacoes
        SET status = ?
        WHERE id = ?
    """, (status, solicitacao_id))

    conexao.commit()
    conexao.close()

    return redirect("/historico")


@app.route("/sair")
def sair():
    session.clear()
    return redirect("/login")


if __name__ == "__main__":
    app.run(debug=True)
    