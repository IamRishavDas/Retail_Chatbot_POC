
import json
import logging
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.services.llm_service import LLMService, LLMServiceError
from app.services.sql_generator import SQLGenerator, SQLGenerationError
from app.services.sql_executor import SQLExecutor, SQLExecutionError
from app.services.knowledge_service import (
    KnowledgeService,
    KnowledgeServiceError,
)


logger = logging.getLogger(__name__)


class ChatServiceError(Exception):
    """Raised when chatbot orchestration fails."""


class ChatService:

    def __init__(self, db: Session):
        self.db = db

        # Create one shared LLM client for all services.
        self.llm = LLMService()

        self.sql_generator = SQLGenerator(
            llm_service=self.llm
        )

        self.knowledge_service = KnowledgeService(
            llm_service=self.llm
        )

        self.sql_executor = SQLExecutor(db)

    async def process_message(
        self,
        question: str,
        history: Optional[list] = None,
        conversation_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Classify the question and route it to the appropriate service.
        """

        if not question or not question.strip():
            raise ChatServiceError("Question cannot be empty.")

        history = history or []
        conversation_id = conversation_id or str(uuid4())

        try:
            # Step 1: Identify the user's intent.
            intent = await self.llm.classify_intent(
                question=question,
                history=history,
            )

            logger.info(
                "Conversation=%s, Intent=%s",
                conversation_id,
                intent,
            )

            # Step 2: Route according to the classified intent.
            if intent == "DATABASE":
                result = await self._handle_database(
                    question,
                    history,
                )

            elif intent == "KNOWLEDGE":
                result = await self._handle_knowledge(
                    question,
                    history,
                )

            elif intent == "MIXED":
                result = await self._handle_mixed(
                    question,
                    history,
                )

            elif intent == "GENERAL":
                result = await self._handle_general(
                    question,
                    history,
                )

            else:
                raise ChatServiceError(
                    f"Unsupported intent: {intent}"
                )

            return {
                "answer": result["answer"],
                "source": result["source"],
                "conversation_id": conversation_id,
                "sql_query": result.get("sql_query"),
                "data": result.get("data"),
            }

        except (
            LLMServiceError,
            SQLGenerationError,
            SQLExecutionError,
            KnowledgeServiceError,
        ):
            logger.exception(
                "Service failure while processing conversation %s",
                conversation_id,
            )
            raise ChatServiceError(
                "I encountered a problem processing your question. "
                "Please try again."
            )

        except ChatServiceError:
            raise

        except Exception as exc:
            logger.exception(
                "Unexpected chatbot error. Conversation=%s",
                conversation_id,
            )
            raise ChatServiceError(
                "Something went wrong while processing your question."
            ) from exc

    async def _handle_database(
        self,
        question: str,
        history: list,
    ) -> dict[str, Any]:
        """Generate SQL, execute it, and explain the actual results."""

        contextual_question = self._build_contextual_question(
            question,
            history,
        )

        # Generate and validate SQL.
        sql_query = await self.sql_generator.generate_sql(
            contextual_question
        )

        logger.info("Generated SQL: %s", sql_query)

        # Execute only validated SQL.
        data = self.sql_executor.execute(sql_query)

        # Generate a natural-language answer from actual DB results.
        answer = await self._generate_database_answer(
            question=question,
            sql_query=sql_query,
            data=data,
        )

        return {
            "answer": answer,
            "source": "database",
            "sql_query": sql_query,
            "data": data,
        }

    async def _handle_knowledge(
        self,
        question: str,
        history: list,
    ) -> dict[str, Any]:
        """Answer using the static knowledge document."""

        answer = await self.knowledge_service.answer_question(
            question=question,
            history=history,
        )

        return {
            "answer": answer,
            "source": "knowledge",
        }

    async def _handle_mixed(
        self,
        question: str,
        history: list,
    ) -> dict[str, Any]:
        """
        Retrieve both database information and static knowledge,
        then combine them into one answer.
        """

        contextual_question = self._build_contextual_question(
            question,
            history,
        )

        # Retrieve live database information.
        sql_query = await self.sql_generator.generate_sql(
            contextual_question
        )

        data = self.sql_executor.execute(sql_query)

        # Retrieve static business information.
        knowledge_answer = await self.knowledge_service.answer_question(
            question=question,
            history=history,
        )

        # Combine both sources without inventing information.
        answer = await self.llm.chat(
            messages=[
                {
                    "role": "system",
                    "content": """
You are NovaMart's customer support assistant.

Answer the user's question using the database results
and knowledge document answer provided.

Rules:
1. Treat database results as the source of truth for live data.
2. Treat the knowledge answer as the source of truth for policies.
3. Never invent values or business policies.
4. If a source has no relevant information, say so clearly.
5. Do not expose SQL queries to the customer.
6. Give a concise, professional answer.
"""
                },
                {
                    "role": "user",
                    "content": f"""
Customer question:
{question}

Database query results:
{json.dumps(data, default=str)}

Knowledge document answer:
{knowledge_answer}

Prepare one combined answer.
"""
                },
            ],
            max_tokens=1024,
        )

        return {
            "answer": answer,
            "source": "mixed",
            "sql_query": sql_query,
            "data": data,
        }

    async def _handle_general(
        self,
        question: str,
        history: list,
    ) -> dict[str, Any]:
        """Handle general conversation without database access."""

        messages = [
            {
                "role": "system",
                "content": """
You are NovaMart's friendly retail chatbot.

Answer general greetings and conversational questions
professionally and concisely.

For questions about live inventory, product prices,
orders, or store policies, do not invent information.
Those questions should be handled by the appropriate
database or knowledge service.
"""
            }
        ]

        messages.extend(
            self._get_valid_history(history)
        )

        messages.append({
            "role": "user",
            "content": question.strip(),
        })

        answer = await self.llm.chat(
            messages=messages,
            max_tokens=512,
        )

        return {
            "answer": answer,
            "source": "general",
        }

    
async def _generate_database_answer(
    self,
    question: str,
    sql_query: str,
    data: dict,
) -> str:
    """Convert actual SQL results into a customer-friendly answer."""

    rows = data.get("rows", [])

    if not rows:
        return (
            "I couldn't find any matching records in our database."
        )

    messages = [
        {
            "role": "system",
            "content": """
You are NovaMart's retail database assistant.

Answer the user's question using ONLY the supplied
database query results.

Rules:
1. Never invent or assume database values.
2. If the results do not answer the question, say so.
3. Do not expose SQL queries to customers.
4. Keep the answer concise and clear.
5. Format prices and quantities clearly.
"""
        },
        {
            "role": "user",
            "content": f"""
Customer question:
{question}

Actual database results:
{json.dumps(data, default=str)}

Provide the answer based on these results.
"""
        },
    ]

    return await self.llm.chat(
        messages=messages,
        max_tokens=512,
    )

async def _generate_database_answer(
    self,
    question: str,
    sql_query: str,
    data: dict,
) -> str:
    """Convert actual SQL results into a customer-friendly answer."""

    rows = data.get("rows", [])

    if not rows:
        return (
            "I couldn't find any matching records in our database."
        )

    messages = [
        {
            "role": "system",
            "content": """
You are NovaMart's retail database assistant.

Answer the user's question using ONLY the supplied
database query results.

Rules:
1. Never invent or assume database values.
2. If the results do not answer the question, say so.
3. Do not expose SQL queries to customers.
4. Keep the answer concise and clear.
5. Format prices and quantities clearly.
"""
        },
        {
            "role": "user",
            "content": f"""
Customer question:
{question}

Actual database results:
{json.dumps(data, default=str)}

Provide the answer based on these results.
"""
        },
    ]

    return await self.llm.chat(
        messages=messages,
        max_tokens=512,
    )


    @staticmethod
    def _get_valid_history(history: list) -> list:
        """Keep only valid user and assistant messages."""

        valid_messages = []

        for item in history[-6:]:
            if isinstance(item, dict):
                role = item.get("role")
                content = item.get("content")
            else:
                role = getattr(item, "role", None)
                content = getattr(item, "content", None)

            if (
                role in {"user", "assistant"}
                and isinstance(content, str)
                and content.strip()
            ):
                valid_messages.append({
                    "role": role,
                    "content": content.strip(),
                })

        return valid_messages

    def _build_contextual_question(
        self,
        question: str,
        history: list,
    ) -> str:
        """
        Include recent conversation context for database follow-ups.
        """

        valid_history = self._get_valid_history(history)

        if not valid_history:
            return question.strip()

        context = "\n".join(
            f"{item['role']}: {item['content']}"
            for item in valid_history[-4:]
        )

        return f"""
Previous conversation:
{context}

Current question:
{question.strip()}

Use the previous conversation only to resolve references
in the current question. Answer the current question.
"""
