from __future__ import annotations

import functools
import re
import typing

from odoo.tools import sql

from .utils import RegistrySetupError, setup_warning

if typing.TYPE_CHECKING:
    from collections.abc import Callable

    import psycopg2.extensions

    from .environments import Environment
    from .models import BaseModel
    from .registry import Registry

    ConstraintMessageType = (
        str
        | Callable[[Environment, psycopg2.extensions.Diagnostics | None], str]
    )
    IndexDefinitionType = (
        str
        | Callable[[Registry], str]
    )


class TableObject:
    """ Declares a SQL object related to the model.

    The identifier of the SQL object will be "{model._table}_{name}".
    """
    name: str
    message: ConstraintMessageType = ''
    _module: str = ''

    def __init__(self):
        """Abstract SQL object"""
        # to avoid confusion: name is unique inside the model, full_name is in the database
        self.name = ''

    def __set_name__(self, owner, name):
        # database objects should be private member fo the class:
        # first of all, you should not need to access them from any model
        # and this avoid having them in the middle of the fields when listing members
        if not name.startswith('_'):
            raise RegistrySetupError(f"{owner.__name__}.{name}: names of SQL objects in a model must start with '_'")
        if name.startswith(f"_{owner.__name__}__"):
            raise RegistrySetupError(f"{owner.__name__}.{name}: names of SQL objects must not be mangled")
        self.name = name[1:]
        if getattr(owner, 'pool', None) is None:  # models.is_model_definition(owner)
            # only for fields on definition classes, not registry classes
            self._module = owner._module
            owner._table_object_definitions.append(self)

    def get_definition(self, registry: Registry) -> str:
        raise NotImplementedError

    def full_name(self, model: BaseModel) -> str:
        assert self.name, f"The table object is not named ({self.get_definition(model.env.registry)})"
        name = f"{model._table}_{self.name}"
        return sql.make_identifier(name)

    def get_error_message(self, model: BaseModel, diagnostics=None) -> str:
        """Build an error message for the object/constraint.

        :param model: Optional model on which the constraint is defined
        :param diagnostics: Optional diagnostics from the raised exception
        :return: Translated error for the user
        """
        message = self.message
        if callable(message):
            return message(model.env, diagnostics)
        return message

    def apply_to_database(self, model: BaseModel):
        raise NotImplementedError

    def matches_database(self, model: BaseModel) -> bool:
        raise NotImplementedError

    def __str__(self) -> str:
        try:
            definition = self.get_definition(None)
        except Exception:  # noqa: BLE001
            # cannot resolve without a registry
            definition = '...'
        return f"({self.name!r}={definition!r}, {self.message!r})"


class Constraint(TableObject):
    """ SQL table constraint.

    The definition of the constraint is used to `ADD CONSTRAINT` on the table.
    """

    def __init__(
        self,
        definition: str,
        message: ConstraintMessageType = '',
    ) -> None:
        """ SQL table constraint.

        The definition is the SQL that will be used to add the constraint.
        If the constraint is violated, we will show the message to the user
        or an empty string to get a default message.

        Examples of constraint definitions:
        - CHECK (x > 0)
        - FOREIGN KEY (abc) REFERENCES some_table(id)
        - UNIQUE (user_id)
        """
        super().__init__()
        self._definition = definition
        if message:
            self.message = message

    def get_definition(self, registry: Registry):
        return self._definition

    @functools.cached_property
    def key(self) -> tuple[tuple[str, bool], ...]:
        """ The fields of a ``UNIQUE`` constraint, see :func:`parse_unique_key`. """
        return parse_unique_key(self.name, self._definition, _UNIQUE_CONSTRAINT_RE)

    def __set_name__(self, owner, name):
        if name.endswith('_not_null'):
            setup_warning(
                f"{owner.__name__}.{name}",
                "constraint name ends with _not_null. In PostgreSQL 18, "
                "this suffix is used automatically for NOT NULL column (required). "
                "To avoid any name clashing, please change the Constraint name.",
            )
        return super().__set_name__(owner, name)

    def apply_to_database(self, model: BaseModel):
        cr = model.env.cr
        conname = self.full_name(model)
        definition = self.get_definition(model.pool)
        current_definition = sql.constraint_definition(cr, model._table, conname)
        if current_definition == definition:
            return

        if current_definition:
            # constraint exists but its definition may have changed
            sql.drop_constraint(cr, model._table, conname)

        model.pool.post_constraint(
            cr, lambda cr: sql.add_constraint(cr, model._table, conname, definition), conname)

    def matches_database(self, model: BaseModel) -> bool:
        cr = model.env.cr
        conname = self.full_name(model)
        definition = self.get_definition(model.pool)
        return sql.constraint_definition(cr, model._table, conname) == definition


class Index(TableObject):
    """ Index on the table.

    ``CREATE INDEX ... ON model_table <your definition>``.
    """
    unique: bool = False

    def __init__(self, definition: IndexDefinitionType):
        """ Index in SQL.

        The name of the SQL object will be "{model._table}_{key}". The definition
        is the SQL that will be used to create the constraint.

        Example of definition:
        - (group_id, active) WHERE active IS TRUE
        - USING btree (group_id, user_id)
        """
        super().__init__()
        self._index_definition = definition

    def get_definition(self, registry: Registry):
        if callable(self._index_definition):
            definition = self._index_definition(registry)
        else:
            definition = self._index_definition
        if not definition:
            return ''
        return f"{'UNIQUE ' if self.unique else ''}INDEX {definition}"

    def apply_to_database(self, model: BaseModel):
        cr = model.env.cr
        conname = self.full_name(model)
        definition = self.get_definition(model.pool)
        db_definition, db_comment = sql.index_definition(cr, conname)
        if db_comment == definition or (not db_comment and db_definition):
            # keep when the definition matches the comment in the database
            # or if we have an index without a comment (this is used by support to tweak indexes)
            return

        if db_definition:
            # constraint exists but its definition may have changed
            sql.drop_index(cr, conname, model._table)

        if callable(self._index_definition):
            definition_clause = self._index_definition(model.pool)
        else:
            definition_clause = self._index_definition
        if not definition_clause:
            # Don't create index with an empty definition
            return
        model.pool.post_constraint(cr, lambda cr: sql.add_index(
            cr,
            conname,
            model._table,
            comment=definition,
            definition=definition_clause,
            unique=self.unique,
        ), conname)

    def matches_database(self, model: BaseModel) -> bool:
        definition = self.get_definition(model.pool)
        if not definition:
            # nothing is declared (e.g. a conditional index disabled for this
            # registry), so there is nothing to enforce
            return True
        db_definition, db_comment = sql.index_definition(model.env.cr, self.full_name(model))
        # same "up to date" condition as apply_to_database: the comment matches
        # the declaration, or an uncommented index exists (tweaked by support)
        return db_comment == definition or (not db_comment and bool(db_definition))


class UniqueIndex(Index):
    """ Unique index on the table.

    ``CREATE UNIQUE INDEX ... ON model_table <your definition>``.
    """
    unique = True

    def __init__(
        self,
        definition: IndexDefinitionType,
        message: ConstraintMessageType = '',
        *,
        merge: bool = False,
    ):
        """ Unique index in SQL.

        The name of the SQL object will be "{model._table}_{key}". The definition
        is the SQL that will be used to create the constraint.
        You can also specify a message to be used when constraint is violated.

        When ``merge`` is set, the index is the default key of
        :meth:`~odoo.models.BaseModel._upsert`, and records loaded from data
        files or imports are merged on it instead of being created.

        Example of definition:
        - (group_id, active) WHERE active IS TRUE
        - USING btree (group_id, user_id)
        """
        super().__init__(definition)
        if message:
            self.message = message
        self.merge = merge

    @functools.cached_property
    def key(self) -> tuple[tuple[str, bool], ...]:
        """ The fields of the index, see :func:`parse_unique_key`. """
        return parse_unique_key(self.name, self._index_definition, _UNIQUE_INDEX_RE)


def parse_unique_key(name: str, definition: IndexDefinitionType, pattern: re.Pattern) -> tuple[tuple[str, bool], ...]:
    """ Return the fields of a unique constraint or index, as
    ``(field_name, null_matches)`` pairs.

    ``null_matches`` is true when NULL is a value like any other: for
    ``COALESCE(field, <constant>)``, or with ``NULLS NOT DISTINCT``; otherwise
    NULLs never conflict. Only definitions made of columns and ``COALESCE`` of
    columns, optionally restricted to rows where some of those columns are not
    NULL, can be mapped to fields.

    :raise ValueError: when the definition cannot be mapped to fields
    """
    error = ValueError(f"Cannot determine the fields of unique key {name!r} ({definition!r})")
    if not isinstance(definition, str) or not (match := pattern.fullmatch(definition)):
        raise error
    nulls_not_distinct = bool(match['nulls_not_distinct'])
    items = match['items']
    key = []
    while items:
        if not (item_match := _UNIQUE_KEY_ITEM_RE.match(items)):
            raise error
        if item_match['coalesced']:
            key.append((item_match['coalesced'], True))
        else:
            key.append((item_match['column'], nulls_not_distinct))
        items = items[item_match.end():]
    plain_columns = {fname for fname, null_matches in key if not null_matches}
    if match['where'] and not plain_columns.issuperset(_UNIQUE_KEY_WHERE_RE.findall(match['where'])):
        # rows outside of the predicate are not in the index: we could not
        # tell from the values alone whether a row conflicts
        raise error
    return tuple(key)


_UNIQUE_KEY_ITEMS = r"\((?P<items>[^()]*(?:\([^()]*\)[^()]*)*)\)"
_UNIQUE_KEY_NULLS = r"(?P<nulls_not_distinct>\s+NULLS\s+NOT\s+DISTINCT)?"
_UNIQUE_INDEX_RE = re.compile(
    rf"\s*{_UNIQUE_KEY_ITEMS}{_UNIQUE_KEY_NULLS}"
    r"(?:\s+WHERE\s+(?P<where>\w+\s+IS\s+NOT\s+NULL(?:\s+AND\s+\w+\s+IS\s+NOT\s+NULL)*))?\s*",
    re.IGNORECASE,
)
_UNIQUE_CONSTRAINT_RE = re.compile(
    rf"\s*UNIQUE{_UNIQUE_KEY_NULLS}\s*{_UNIQUE_KEY_ITEMS}(?P<where>)\s*",
    re.IGNORECASE,
)
# one item of the key, with the separator that follows it
_UNIQUE_KEY_ITEM_RE = re.compile(
    r"\s*(?:COALESCE\(\s*(?P<coalesced>\w+)\s*,\s*(?:-?\d+|'[^']*')\s*\)|(?P<column>\w+))\s*(?:,|$)",
    re.IGNORECASE,
)
_UNIQUE_KEY_WHERE_RE = re.compile(r"(\w+)\s+IS\s+NOT\s+NULL", re.IGNORECASE)
