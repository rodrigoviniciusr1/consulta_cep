"""Verifica a codificação real dos textos vindos do cnpj.ws."""
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

r = requests.get(
    "https://publica.cnpj.ws/cnpj/47960950000121", headers=HEADERS, timeout=20
)

print("Encoding declarado:", r.encoding)
print("Content-Type:", r.headers.get("Content-Type"))

# Tenta com encoding utf-8
r.encoding = "utf-8"
d = r.json()
nome_utf8 = d.get("estabelecimento", {}).get("estado", {}).get("nome")
print("Nome (utf-8):", repr(nome_utf8))
print("Codepoints:", [hex(ord(c)) for c in (nome_utf8 or "")])
print("Igual a 'São Paulo'?", nome_utf8 == "São Paulo")

# Comparação com BrasilAPI (que sabemos estar certa)
rb = requests.get(
    "https://brasilapi.com.br/api/cnpj/v1/47960950000121", timeout=20
)
rb.encoding = "utf-8"
razao = rb.json().get("razao_social")
print()
print("BrasilAPI razão:", repr(razao))
print("Codepoints:", [hex(ord(c)) for c in (razao or "")][:15])