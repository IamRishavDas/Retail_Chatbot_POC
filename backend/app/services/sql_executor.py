
import logging
from typing import Any

import sqlglot
from sqlglot import exp
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from fastapi.encoders import jsonable_encoder

from app.database import engine


logger = logging.getLogger(__name__)


class SQLExecutionError(Exception):
    """Raised when a database query cannot be safely executed."""


class SQLExecutor:
    MAX_ROWS = 50
    STATEMENT_TIMEOUT_MS = 5000

    def execute(self, sql: str) -> dict[str, Any]:
        """
        Execute an already validated, read-only SQL query.

        Returns:
            {
                "columns": ["name", "stock_quantity"],
                "rows": [
                    {
                        "name": "Smartphone X12",
                        "stock_quantity": 12
                    }
                ],
                "row_count": 1,
                "truncated": False
            }
        """

        if not sql or not sql.strip():
            raise SQLExecutionError("SQL query cannot be empty.")

        # Defense-in-depth: verify that the supplied SQL is a
        # single SELECT statement before sending it to PostgreSQL.
        self._check_read_only_sql(sql)

        try:
            with engine.connect() as connection:

                # Start an explicit transaction.
                with connection.begin():

                    # PostgreSQL enforces read-only behavior at
                    # the transaction level.
                    connection.exec_driver_sql(
                        "SET TRANSACTION READ ONLY"
                    )

                    # Prevent queries from running indefinitely.
                    connection.exec_driver_sql(
                        f"SET LOCAL statement_timeout = "
                        f"'{self.STATEMENT_TIMEOUT_MS}ms'"
                    )

                    result = connection.execute(text(sql))

                    columns = list(result.keys())

                    # Fetch at most MAX_ROWS + 1 to detect truncation.
                    raw_rows = result.mappings().fetchmany(
                        self.MAX_ROWS + 1
                    )

                    truncated = len(raw_rows) > self.MAX_ROWS
                    raw_rows = raw_rows[:self.MAX_ROWS]

                    rows = [
                        dict(row)
                        for row in raw_rows
                    ]

                    # Convert Decimal, datetime and other values
                    # into JSON-compatible representations.
                    rows = jsonable_encoder(rows)

                    return {
                        "columns": columns,
                        "rows": rows,
                        "row_count": len(rows),
                        "truncated": truncated
                    }

        except SQLAlchemyError as exc:
            logger.exception("Database query execution failed.")

            raise SQLExecutionError(
                "Unable to execute the database query."
            ) from exc

    @staticmethod
    def _check_read_only_sql(sql: str) -> None:
        """
        Perform a basic second-level SQL safety check.

        Full table and column validation is performed by
        SQLGenerator before this service is called.
        """

        try:
            statements = [
                statement
                for statement in sqlglot.parse(
                    sql,
                    read="postgres"
                )
                if statement is not None
            ]

        except sqlglot.errors.ParseError as exc:
            raise SQLExecutionError(
                "Invalid SQL syntax."
            ) from exc

        if len(statements) != 1:
            raise SQLExecutionError(
                "Only one SQL statement can be executed."
            )

        query = statements[0]

        if not isinstance(query, exp.Select):
            raise SQLExecutionError(
                "Only SELECT queries can be executed."
            )

        # SELECT INTO creates a table, so it is not allowed.
        if query.args.get("into"):
            raise SQLExecutionError(
                "SELECT INTO is not permitted."
            )

        # Prevent row-locking clauses.
        if query.args.get("locks"):
            raise SQLExecutionError(
                "Locking clauses are not permitted."
            )
