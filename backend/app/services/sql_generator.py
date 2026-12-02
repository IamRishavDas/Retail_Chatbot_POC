
from typing import Optional

import sqlglot
from sqlglot import exp

from app.services.llm_service import LLMService, LLMServiceError


class SQLGenerationError(Exception):
    """Raised when SQL generation or validation fails."""


class SQLGenerator:
    MAX_ROWS = 50

    # Explicitly allow only business tables and their approved columns.
    ALLOWED_SCHEMA = {
        "categories": {
            "id", "name", "description", "created_at"
        },
        "products": {
            "id", "name", "category_id", "description",
            "price", "stock_quantity", "is_available",
            "created_at", "updated_at"
        },
        "orders": {
            "id", "customer_name", "order_date",
            "status", "total_amount"
        },
        "order_items": {
            "id", "order_id", "product_id",
            "quantity", "unit_price"
        },
    }

    # Only functions required for ordinary business queries.
    ALLOWED_FUNCTIONS = {
        "COUNT",
        "SUM",
        "AVG",
        "MIN",
        "MAX",
        "LOWER",
        "UPPER",
        "COALESCE",
        "NULLIF",
        "ROUND",
        "DATE_TRUNC",
    }

    def __init__(self, llm_service: Optional[LLMService] = None):
        self.llm = llm_service or LLMService()

    async def generate_sql(self, question: str) -> str:
        """
        Generate SQL from a natural-language database question.
        The generated SQL is always validated before being returned.
        """

        if not question or not question.strip():
            raise SQLGenerationError("Question cannot be empty.")

        schema_description = """
Database: PostgreSQL

Available tables:

1. categories
   - id
   - name
   - description
   - created_at

2. products
   - id
   - name
   - category_id
   - description
   - price
   - stock_quantity
   - is_available
   - created_at
   - updated_at

3. orders
   - id
   - customer_name
   - order_date
   - status
   - total_amount

4. order_items
   - id
   - order_id
   - product_id
   - quantity
   - unit_price

Relationships:
- products.category_id = categories.id
- order_items.order_id = orders.id
- order_items.product_id = products.id

Important:
- products.is_available is a generated boolean column.
- Use stock_quantity to answer exact inventory questions.
- Use JOINs when information from multiple tables is required.
"""

        system_prompt = f"""
You are a PostgreSQL SQL query generator for NovaMart.

Your task is to convert the user's database question into one SQL SELECT query.

DATABASE SCHEMA:
{schema_description}

STRICT RULES:
1. Generate only SELECT queries.
2. Use only the tables and columns listed in the schema.
3. Never generate INSERT, UPDATE, DELETE, DROP, ALTER,
   CREATE, TRUNCATE, GRANT, or other write operations.
4. Never access system tables, system schemas, or metadata.
5. Never generate multiple SQL statements.
6. Do not use CTEs or subqueries.
7. Use appropriate JOINs when required.
8. Use PostgreSQL syntax.
9. Always qualify ambiguous columns with table names or aliases.
10. Use ILIKE for case-insensitive text matching where appropriate.
11. Never invent table names or columns.
12. Do not generate explanations or Markdown.

Return ONLY the SQL query.
"""

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": question.strip()
            }
        ]

        try:
            generated_sql = await self.llm.chat(
                messages=messages,
                max_tokens=1024
            )

            return self.validate_sql(generated_sql)

        except LLMServiceError as exc:
            raise SQLGenerationError(
                "Unable to generate SQL using the LLM."
            ) from exc

        except Exception as exc:
            raise SQLGenerationError(
                "SQL generation or validation failed."
            ) from exc

    def validate_sql(self, sql: str) -> str:
        """
        Parse and validate generated SQL using SQLGlot.
        Returns normalized SQL only if all checks pass.
        """

        if not sql or not sql.strip():
            raise SQLGenerationError("Generated SQL is empty.")

        sql = sql.strip()

        # Remove optional Markdown code fences.
        if sql.startswith("```"):
            lines = sql.splitlines()

            if lines and lines[-1].strip() == "```":
                lines = lines[1:-1]
            else:
                lines = lines[1:]

            sql = "\n".join(lines).strip()

        if sql.upper().startswith("SQL:"):
            sql = sql[4:].strip()

        try:
            statements = [
                statement
                for statement in sqlglot.parse(sql, read="postgres")
                if statement is not None
            ]

        except sqlglot.errors.ParseError as exc:
            raise SQLGenerationError(
                "Generated SQL has invalid PostgreSQL syntax."
            ) from exc

        # Exactly one statement is allowed.
        if len(statements) != 1:
            raise SQLGenerationError(
                "Only one SQL statement is allowed."
            )

        query = statements[0]

        # Only a SELECT statement is allowed.
        if not isinstance(query, exp.Select):
            raise SQLGenerationError(
                "Only SELECT queries are permitted."
            )

        # Reject nested queries and CTEs for this initial implementation.
        if query.find(exp.Subquery) or query.find(exp.CTE):
            raise SQLGenerationError(
                "Subqueries and CTEs are not permitted."
            )

        # Reject set operations such as UNION, INTERSECT and EXCEPT.
        if any(
            query.find(node_type)
            for node_type in (exp.Union, exp.Intersect, exp.Except)
        ):
            raise SQLGenerationError(
                "Set operations are not permitted."
            )

        # Validate referenced tables and build alias mappings.
        alias_to_table = {}
        referenced_tables = set()

        for table in query.find_all(exp.Table):

            # Reject table-valued functions and unusual table expressions.
            if not isinstance(table.this, exp.Identifier):
                raise SQLGenerationError(
                    "Unsupported table expression."
                )

            table_name = table.name.lower()

            if table_name not in self.ALLOWED_SCHEMA:
                raise SQLGenerationError(
                    f"Table '{table_name}' is not permitted."
                )

            # Only the public schema is accepted.
            if table.db and table.db.lower() != "public":
                raise SQLGenerationError(
                    "Access to non-public schemas is not permitted."
                )

            if table.catalog:
                raise SQLGenerationError(
                    "Cross-database access is not permitted."
                )

            referenced_tables.add(table_name)

            alias = table.alias_or_name.lower()
            alias_to_table[alias] = table_name
            alias_to_table[table_name] = table_name

        if not referenced_tables:
            raise SQLGenerationError(
                "The query must reference an approved business table."
            )

        # Validate every referenced column.
        for column in query.find_all(exp.Column):

            column_name = column.name.lower()

            # SELECT * is intentionally not permitted.
            if column_name == "*":
                raise SQLGenerationError(
                    "Wildcard column selection is not permitted. "
                    "Specify the required columns."
                )

            qualifier = column.table.lower()

            if qualifier:
                table_name = alias_to_table.get(qualifier)

                if not table_name:
                    raise SQLGenerationError(
                        f"Unknown table or alias: '{qualifier}'."
                    )

                if column_name not in self.ALLOWED_SCHEMA[table_name]:
                    raise SQLGenerationError(
                        f"Column '{column_name}' is not allowed "
                        f"for table '{table_name}'."
                    )

            else:
                # An unqualified column must belong to exactly one
                # referenced table. Ambiguous columns must be qualified.
                owners = [
                    table_name
                    for table_name in referenced_tables
                    if column_name in self.ALLOWED_SCHEMA[table_name]
                ]

                if len(owners) != 1:
                    raise SQLGenerationError(
                        f"Column '{column_name}' is unknown or ambiguous. "
                        "Qualify it with a table name or alias."
                    )

        # Restrict function calls to a small allowlist.
        for function in query.find_all(exp.Func):

            function_name = function.sql_name().upper()

            if function_name not in self.ALLOWED_FUNCTIONS:
                raise SQLGenerationError(
                    f"Function '{function_name}' is not permitted."
                )

        # Reject OFFSET to keep result retrieval predictable.
        if query.args.get("offset"):
            raise SQLGenerationError(
                "OFFSET is not permitted."
            )

        # Enforce a maximum result size.
        limit = query.args.get("limit")

        if limit:
            limit_expression = limit.expression

            if not isinstance(limit_expression, exp.Literal):
                raise SQLGenerationError(
                    "LIMIT must be a numeric literal."
                )

            if limit_expression.is_string:
                raise SQLGenerationError(
                    "LIMIT must be numeric."
                )

            try:
                requested_limit = int(limit_expression.this)
            except (ValueError, TypeError):
                raise SQLGenerationError(
                    "Invalid LIMIT value."
                )

            if requested_limit <= 0:
                raise SQLGenerationError(
                    "LIMIT must be greater than zero."
                )

            if requested_limit > self.MAX_ROWS:
                limit.set(
                    "expression",
                    exp.Literal.number(self.MAX_ROWS)
                )

        else:
            query.set(
                "limit",
                exp.Limit(
                    expression=exp.Literal.number(self.MAX_ROWS)
                )
            )

        return query.sql(dialect="postgres")
