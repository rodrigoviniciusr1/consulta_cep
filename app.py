"""Aplicação web (Flask) para consulta de CEP e CNPJ com Autenticação, Cache, CRUD e Histórico.

Estrutura de funcionamento:
    - Autenticação e Gestão de Sessões (Login / Logout)
    - Gestão de Usuários com Permissões (RBAC: ADMIN vs USUARIO)
    - Banco de Dados SQLite via SQLAlchemy (Tabelas: Usuario, CacheEmpresa, HistoricoConsulta)
    - Cache Inteligente de CNPJ com expiração de 15 dias
    - Registo de Histórico de Consultas / Auditoria
    - Endpoints protegidos por login (@login_required) e por perfil (@admin_required)

Para rodar:
    python app.py
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    session,
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

from services import (
    CepError,
    CnpjError,
    consultar_cep,
    consultar_cnpj_completo,
    consultar_varios_ceps,
)

# ---------------------------------------------------------------------------
# ETAPA 1: INICIALIZAÇÃO E CONFIGURAÇÃO
# ---------------------------------------------------------------------------
import os

app = Flask(__name__)

# Pega a chave das variáveis de ambiente do Render em produção, ou usa valor local para dev
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "chave-secreta-desenvolvimento-local")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///database.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Segurança extra nos cookies de sessão
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = True

db = SQLAlchemy(app)


# ---------------------------------------------------------------------------
# ETAPA 2: MODELOS DO BANCO DE DADOS (ORM)
# ---------------------------------------------------------------------------

class CacheEmpresa(db.Model):
    """Tabela de cache para consultas de CNPJ com validade de 15 dias."""
    id = db.Column(db.Integer, primary_key=True)
    cnpj = db.Column(db.String(14), unique=True, nullable=False)
    razao_social = db.Column(db.String(200))
    inscricao_estadual = db.Column(db.String(50))
    endereco_completo = db.Column(db.String(250))
    dados_json = db.Column(db.Text, nullable=False)  # Guarda o payload completo retornado da API
    data_consulta = db.Column(db.DateTime, default=datetime.utcnow)


class Usuario(db.Model):
    """Tabela para gestão de acesso e perfis de permissão."""
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)
    perfil = db.Column(db.String(20), default="USUARIO")  # ADMIN ou USUARIO
    ativo = db.Column(db.Boolean, default=True)
    data_criacao = db.Column(db.DateTime, default=datetime.utcnow)

    def set_senha(self, senha_plana: str):
        self.senha_hash = generate_password_hash(senha_plana)

    def checar_senha(self, senha_plana: str) -> bool:
        return check_password_hash(self.senha_hash, senha_plana)

    def to_dict(self):
        return {
            "id": self.id,
            "nome": self.nome,
            "email": self.email,
            "perfil": self.perfil,
            "ativo": self.ativo,
            "data_criacao": self.data_criacao.strftime("%d/%m/%Y %H:%M") if self.data_criacao else "",
        }


class HistoricoConsulta(db.Model):
    """Tabela de auditoria para registrar todas as buscas efetuadas no sistema."""
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), nullable=False)
    tipo_consulta = db.Column(db.String(10), nullable=False)  # 'CEP' ou 'CNPJ'
    termo_buscado = db.Column(db.String(50), nullable=False)
    detalhe_resultado = db.Column(db.String(250), nullable=True)
    origem = db.Column(db.String(50), default="API")
    data_hora = db.Column(db.DateTime, default=datetime.utcnow)

    usuario = db.relationship("Usuario", backref=db.backref("historico", lazy=True))

    def to_dict(self):
        return {
            "id": self.id,
            "usuario_nome": self.usuario.nome if self.usuario else "Desconhecido",
            "usuario_email": self.usuario.email if self.usuario else "",
            "tipo_consulta": self.tipo_consulta,
            "termo_buscado": self.termo_buscado,
            "detalhe_resultado": self.detalhe_resultado,
            "origem": self.origem,
            "data_hora": self.data_hora.strftime("%d/%m/%Y %H:%M:%S") if self.data_hora else "",
        }


# ---------------------------------------------------------------------------
# ETAPA 3: INICIALIZAÇÃO DO BANCO E USUÁRIO ADMIN
# ---------------------------------------------------------------------------
with app.app_context():
    db.create_all()

    if not Usuario.query.filter_by(email="admin@admin.com").first():
        admin_padrao = Usuario(
            nome="Administrador",
            email="admin@admin.com",
            perfil="ADMIN",
        )
        admin_padrao.set_senha("admin123")
        db.session.add(admin_padrao)
        db.session.commit()
        print("👤 Usuário Administrador criado: admin@admin.com / admin123")


# ---------------------------------------------------------------------------
# ETAPA 4: DECORADORES DE AUTENTICAÇÃO E PERMISSÃO
# ---------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "usuario_id" not in session:
            return jsonify({
                "sucesso": False,
                "erro": "Acesso não autorizado. Faça login primeiro.",
            }), 401
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "usuario_id" not in session:
            return jsonify({"sucesso": False, "erro": "Faça login primeiro."}), 401
        if session.get("usuario_perfil") != "ADMIN":
            return jsonify({
                "sucesso": False,
                "erro": "Acesso negado. Requer perfil de Administrador.",
            }), 403
        return f(*args, **kwargs)
    return decorated_function


# ---------------------------------------------------------------------------
# ETAPA 5: ROTAS DE AUTENTICAÇÃO
# ---------------------------------------------------------------------------
@app.route("/api/login", methods=["POST"])
def login():
    dados = request.get_json(silent=True) or {}
    email = dados.get("email", "").strip()
    senha = dados.get("senha", "")

    if not email or not senha:
        return jsonify({"sucesso": False, "erro": "Informe e-mail e senha."}), 400

    usuario = Usuario.query.filter_by(email=email).first()

    if not usuario or not usuario.checar_senha(senha):
        return jsonify({"sucesso": False, "erro": "E-mail ou senha incorretos."}), 401

    if not usuario.ativo:
        return jsonify({"sucesso": False, "erro": "Usuário desativado pelo administrador."}), 403

    session["usuario_id"] = usuario.id
    session["usuario_nome"] = usuario.nome
    session["usuario_perfil"] = usuario.perfil

    return jsonify({
        "sucesso": True,
        "mensagem": f"Bem-vindo(a), {usuario.nome}!",
        "usuario": usuario.to_dict(),
    }), 200


@app.route("/api/logout", methods=["POST", "GET"])
def logout():
    session.clear()
    return jsonify({"sucesso": True, "mensagem": "Sessão encerrada com sucesso."}), 200


# ---------------------------------------------------------------------------
# ETAPA 6: ROTAS DE GERENCIAMENTO DE USUÁRIOS E HISTÓRICO (ADMIN)
# ---------------------------------------------------------------------------
@app.route("/api/usuarios", methods=["GET"])
@admin_required
def listar_usuarios():
    usuarios = Usuario.query.all()
    return jsonify({
        "sucesso": True,
        "usuarios": [u.to_dict() for u in usuarios],
    }), 200


@app.route("/api/usuarios", methods=["POST"])
@admin_required
def criar_usuario():
    dados = request.get_json(silent=True) or {}
    nome = dados.get("nome", "").strip()
    email = dados.get("email", "").strip().lower()
    senha = dados.get("senha", "").strip()
    perfil = dados.get("perfil", "USUARIO").upper()

    if not nome or not email or not senha:
        return jsonify({"sucesso": False, "erro": "Nome, e-mail e senha são obrigatórios."}), 400

    if Usuario.query.filter_by(email=email).first():
        return jsonify({"sucesso": False, "erro": "Já existe um usuário com este e-mail."}), 400

    if perfil not in ["ADMIN", "USUARIO"]:
        perfil = "USUARIO"

    novo_usuario = Usuario(nome=nome, email=email, perfil=perfil)
    novo_usuario.set_senha(senha)

    db.session.add(novo_usuario)
    db.session.commit()

    return jsonify({
        "sucesso": True,
        "mensagem": "Usuário cadastrado com sucesso!",
        "usuario": novo_usuario.to_dict(),
    }), 201


@app.route("/api/usuarios/<int:usuario_id>/status", methods=["PUT"])
@admin_required
def alternar_status_usuario(usuario_id: int):
    if usuario_id == session.get("usuario_id"):
        return jsonify({"sucesso": False, "erro": "Não é possível desativar o seu próprio usuário."}), 400

    usuario = Usuario.query.get(usuario_id)
    if not usuario:
        return jsonify({"sucesso": False, "erro": "Usuário não encontrado."}), 404

    usuario.ativo = not usuario.ativo
    db.session.commit()

    status_str = "ativado" if usuario.ativo else "desativado"
    return jsonify({
        "sucesso": True,
        "mensagem": f"Usuário {usuario.nome} {status_str} com sucesso.",
        "usuario": usuario.to_dict(),
    }), 200


@app.route("/api/historico", methods=["GET"])
@admin_required
def listar_historico():
    logs = HistoricoConsulta.query.order_by(HistoricoConsulta.data_hora.desc()).limit(100).all()
    return jsonify({
        "sucesso": True,
        "historico": [log.to_dict() for log in logs],
    }), 200


# ---------------------------------------------------------------------------
# ETAPA 7: ROTAS DE CONSULTA CEP E CNPJ (COM CACHE DE 15 DIAS E AUDITORIA)
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/cep/<cep>", methods=["GET"])
@login_required
def api_cep(cep: str):
    try:
        dados = consultar_cep(cep)

        # Regista no histórico
        log = HistoricoConsulta(
            usuario_id=session["usuario_id"],
            tipo_consulta="CEP",
            termo_buscado=cep,
            detalhe_resultado=f"{dados.get('localidade', '')}/{dados.get('uf', '')} - {dados.get('logradouro', '')}",
            origem=dados.get("fonte", "ViaCEP/BrasilAPI")
        )
        db.session.add(log)
        db.session.commit()

        return jsonify({"sucesso": True, "dados": dados}), 200
    except CepError as exc:
        return jsonify({"sucesso": False, "erro": str(exc)}), 400


@app.route("/api/cnpj-completo/<cnpj>", methods=["GET"])
@login_required
def api_cnpj_completo(cnpj: str):
    cnpj_limpo = "".join(filter(str.isdigit, cnpj))

    if not cnpj_limpo or len(cnpj_limpo) != 14:
        return jsonify({"sucesso": False, "erro": "CNPJ inválido. Deve conter 14 dígitos."}), 400

    # Define o limite de validade do cache (15 dias)
    limite_cache = datetime.utcnow() - timedelta(days=15)

    # 1. Verifica se existe um cache válido (efetuado há menos de 15 dias)
    empresa_cache = CacheEmpresa.query.filter(
        CacheEmpresa.cnpj == cnpj_limpo,
        CacheEmpresa.data_consulta >= limite_cache
    ).first()

    if empresa_cache:
        dados = json.loads(empresa_cache.dados_json)
        if "empresa" in dados:
            dados["empresa"]["fonte"] = f"{dados['empresa'].get('fonte', '')} (Cache Local - Válido)"

        # Regista no histórico de auditoria
        log = HistoricoConsulta(
            usuario_id=session["usuario_id"],
            tipo_consulta="CNPJ",
            termo_buscado=cnpj_limpo,
            detalhe_resultado=empresa_cache.razao_social,
            origem="Cache Local"
        )
        db.session.add(log)
        db.session.commit()

        return jsonify({"sucesso": True, "dados": dados, "origem": "cache"}), 200

    # 2. Se não encontrou no cache ou o cache tiver mais de 15 dias, consulta a API externa
    try:
        dados = consultar_cnpj_completo(cnpj_limpo)
        empresa_dados = dados.get("empresa", {})
        razao = empresa_dados.get("razao_social", "")
        endereco = f"{empresa_dados.get('logradouro', '')}, {empresa_dados.get('numero', '')} - {empresa_dados.get('municipio', '')}/{empresa_dados.get('uf', '')}"

        # Verifica se já existia um registo antigo para atualizar ou criar um novo
        cache_existente = CacheEmpresa.query.filter_by(cnpj=cnpj_limpo).first()

        if cache_existente:
            cache_existente.razao_social = razao
            cache_existente.endereco_completo = endereco
            cache_existente.dados_json = json.dumps(dados, ensure_ascii=False)
            cache_existente.data_consulta = datetime.utcnow()
            origem_log = "API Externa (Cache Atualizado)"
        else:
            novo_cache = CacheEmpresa(
                cnpj=cnpj_limpo,
                razao_social=razao,
                endereco_completo=endereco,
                dados_json=json.dumps(dados, ensure_ascii=False),
                data_consulta=datetime.utcnow()
            )
            db.session.add(novo_cache)
            origem_log = "API Externa"

        # Regista no histórico de auditoria
        log = HistoricoConsulta(
            usuario_id=session["usuario_id"],
            tipo_consulta="CNPJ",
            termo_buscado=cnpj_limpo,
            detalhe_resultado=razao,
            origem=origem_log
        )
        db.session.add(log)
        db.session.commit()

        return jsonify({"sucesso": True, "dados": dados, "origem": "api_externa"}), 200

    except CnpjError as exc:
        return jsonify({"sucesso": False, "erro": str(exc)}), 400


# ---------------------------------------------------------------------------
# ETAPA 8: TRATAMENTO DE ERROS E EXECUÇÃO
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def nao_encontrado(_):
    return jsonify({"sucesso": False, "erro": "Rota não encontrada."}), 404


@app.errorhandler(500)
def erro_interno(_):
    return jsonify({"sucesso": False, "erro": "Erro interno do servidor."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)