# 📮 Consulta CEP, CNPJ & Inscrição Estadual (IE)

Projeto em **Python** para consulta de dados cadastrais de **CEP**, **CNPJ** e **Inscrição Estadual (IE)** no Brasil. Conta com **interface web interativa**, **API REST** e **bot do Telegram**, consumindo exclusivamente APIs **gratuitas e sem necessidade de cadastro/chaves**.

---

## 🌟 Fontes de Dados Utilizadas

- 📮 **CEP:**
  - [ViaCEP](https://viacep.com.br/) *(Fonte principal)*
  - [BrasilAPI](https://brasilapi.com.br/) *(Fallback automático)*
- 🏢 **CNPJ (Dados Cadastrais, CNAE, Quadro Societário):**
  - [BrasilAPI](https://brasilapi.com.br/)
- 📑 **Inscrição Estadual (IE / SINTEGRA):**
  - [cnpj.ws](https://cnpj.ws/) *(API pública consolidada dos estados)*

---

## 📁 Estrutura do Projeto

```text
consulta_cep/
├── app.py                      # Servidor Web (Flask) e API REST
├── bot_telegram.py             # Bot interativo do Telegram
├── requirements.txt            # Dependências da aplicação
├── .env.example                # Arquivo modelo para variáveis de ambiente
├── .gitignore
├── services/
│   ├── __init__.py
│   ├── cep_service.py          # Lógica e Fallback de CEP (ViaCEP + BrasilAPI)
│   └── cnpj_service.py         # Lógica e Enriquecimento de CNPJ + IE (BrasilAPI + cnpj.ws)
└── templates/
    └── index.html              # Interface do Usuário (HTML5, CSS3, JS Vanilla)