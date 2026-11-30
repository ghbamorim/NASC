import asyncio
from pathlib import Path
from time import perf_counter

from app.clients.gemini_tts import gemini_tts_client


async def main():
    text = "Olá! Eu sou o NASC, seu assistente virtual."

    start = perf_counter()

    audio = await gemini_tts_client.synthesize(text)

    elapsed = perf_counter() - start

    Path("test_tts.wav").write_bytes(audio)

    print(f"Tempo: {elapsed:.2f}s")
    print(f"Tamanho: {len(audio) / 1024:.2f} KiB")
    print(f"Cabeçalho: {audio[:12]!r}")


if __name__ == "__main__":
    asyncio.run(main())
