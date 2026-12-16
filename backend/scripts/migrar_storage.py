"""Copia os arquivos do bucket de laudos do Supabase atual para o projeto novo.

Roda DENTRO da máquina do Fly (onde SUPABASE_URL e SUPABASE_SERVICE_KEY do
projeto atual já existem). Pede a URL e a chave do projeto NOVO no terminal
(a chave não aparece na tela). Não apaga nada em nenhum dos dois lados.
Pode rodar mais de uma vez: arquivo que já existe no destino é pulado.

    python /tmp/migrar_storage.py
"""
import getpass
import os
import sys

from supabase import create_client

BUCKET = os.environ.get("SUPABASE_BUCKET", "laudos")


def listar(client, prefixo=""):
    """Lista todos os arquivos do bucket (com subpastas), paginando de 1000 em 1000."""
    arquivos, offset = [], 0
    while True:
        itens = client.storage.from_(BUCKET).list(
            prefixo, {"limit": 1000, "offset": offset, "sortBy": {"column": "name", "order": "asc"}}
        )
        if not itens:
            break
        for it in itens:
            caminho = f"{prefixo}/{it['name']}" if prefixo else it["name"]
            if it.get("id") is None:  # pasta
                arquivos += listar(client, caminho)
            else:
                tipo = (it.get("metadata") or {}).get("mimetype") or "application/octet-stream"
                arquivos.append((caminho, tipo))
        if len(itens) < 1000:
            break
        offset += 1000
    return arquivos


def main():
    url_antiga = os.environ.get("SUPABASE_URL")
    chave_antiga = os.environ.get("SUPABASE_SERVICE_KEY")
    if not url_antiga or not chave_antiga:
        sys.exit("SUPABASE_URL/SUPABASE_SERVICE_KEY do projeto atual não estão nesta máquina.")

    url_nova = input("URL do projeto NOVO (https://xxxx.supabase.co): ").strip().rstrip("/")
    chave_nova = getpass.getpass("Chave secreta (service_role) do projeto NOVO: ").strip()
    if url_nova.rstrip("/") == url_antiga.rstrip("/"):
        sys.exit("A URL nova é igual à atual — abortado.")

    origem = create_client(url_antiga, chave_antiga)
    destino = create_client(url_nova, chave_nova)

    arquivos = listar(origem)
    ja_existiam = set(p for p, _ in listar(destino))
    print(f"Origem: {len(arquivos)} arquivos | já no destino: {len(ja_existiam)}")

    copiados = pulados = 0
    falhas = []
    for i, (caminho, tipo) in enumerate(arquivos, 1):
        if caminho in ja_existiam:
            pulados += 1
            continue
        try:
            dados = origem.storage.from_(BUCKET).download(caminho)
            destino.storage.from_(BUCKET).upload(
                path=caminho, file=dados, file_options={"content-type": tipo, "upsert": "false"}
            )
            copiados += 1
        except Exception as e:  # segue com os outros e relata no fim
            falhas.append((caminho, str(e)[:120]))
        if i % 25 == 0:
            print(f"  {i}/{len(arquivos)}...")

    total_destino = len(listar(destino))
    print(f"\nCopiados: {copiados} | pulados (já existiam): {pulados} | falhas: {len(falhas)}")
    print(f"Arquivos na origem: {len(arquivos)} | no destino agora: {total_destino}")
    for c, e in falhas[:20]:
        print(f"  FALHA {c}: {e}")
    print("OK" if total_destino >= len(arquivos) and not falhas else "ATENÇÃO: conferir as falhas acima")


if __name__ == "__main__":
    main()
