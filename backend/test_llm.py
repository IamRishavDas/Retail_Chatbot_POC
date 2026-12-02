
import asyncio

from app.services.llm_service import LLMService


async def main():

    llm = LLMService()

    try:

        question = "How many Smartphone X12 units are in stock?"

        intent = await llm.classify_intent(question)

        print("Question:", question)
        print("Classified Intent:", intent)

    except Exception as exc:

        print("LLM Test Failed:", str(exc))

    finally:

        await llm.close()


if __name__ == "__main__":
    asyncio.run(main())
