import httpx
import asyncio

async def test():
    async with httpx.AsyncClient(timeout=300.0) as client:
        # Тест 1: Полноценный запрос
        print("Testing valid request...")
        r = await client.post("http://localhost:8080/generate", 
                             json={"prompt": "Получи последний элемент из массива emails в wf.vars"})
        print(f"Result: {r.json()['code']}\n")

        # Тест 2: Запрос требующий уточнения
        print("Testing vague request...")
        r = await client.post("http://localhost:8080/generate", 
                             json={"prompt": "Отфильтруй данные"})
        print(f"Result: {r.json()['code']}\n")

if __name__ == "__main__":
    asyncio.run(test())