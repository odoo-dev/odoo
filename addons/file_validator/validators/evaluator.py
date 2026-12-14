# Part of Odoo. See LICENSE file for full copyright and licensing details.
import datetime as dt
import math
import operator
import re
from decimal import ROUND_FLOOR, Decimal

from lxml import etree

XML_WHITESPACE = ' \t\r\n'
_XML_WHITESPACE_RE = re.compile(r'[ \t\r\n]+')
_DECIMAL_RE = re.compile(r'[+-]?(\d+(\.\d*)?|\.\d+)', re.ASCII)
_DOUBLE_RE = re.compile(r'[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?|[+-]?INF|NaN', re.ASCII)
_INTEGER_RE = re.compile(r'[+-]?\d+', re.ASCII)
_DATE_RE = re.compile(r'(-?(?:[1-9][0-9]{4,}|[0-9]{4}))-([0-9]{2})-([0-9]{2})(Z|([+-])([0-9]{2}):([0-9]{2}))?')
_NAME_RE = re.compile(r'(?:[A-Za-z_][\w.-]*:)?[A-Za-z_][\w.-]*')


# Default value of the ``node`` parameters: the context node of the rule. Not None, so that passing None (an empty
# sequence) raises an error instead of silently using the context node.
CONTEXT_NODE = object()


class XPathDynamicError(Exception):
    """ The XPath 2.0 expression being ported raises a dynamic error. """


class _Variables(dict):
    """ The global variables of the Schematron: {name: value}. A variable whose evaluation raised a dynamic error has
    no value: reading it raises that error again, as XPath does each time the variable is used.
    """

    def __init__(self):
        super().__init__()
        self.errors = {}  # {name: exception}

    def __missing__(self, name):
        if name in self.errors:
            raise self.errors[name]
        raise KeyError(name)

    def all(self, *names):
        """ ``$name1 and $name2 and ...`` as Saxon, the reference implementation, evaluates it: false when one of the
        variables is false, even if another one raised an error; else the error, if any.
        """
        if not all(self[name] for name in names if name not in self.errors):
            return False
        for name in names:
            if name in self.errors:
                raise self.errors[name]
        return True


class XsDate:
    """ The result of ``xs:date(value)``: a date, or the empty sequence for ``xs:date(())``.

    The dates are compared like in XPath 2.0: the timezone is taken into account, a date without timezone being in the
    implicit timezone of the reference implementation (UTC), and any comparison with the empty sequence is false
    (``!=`` included), so that ``ev.date(a) >= ev.date(b)`` behaves like ``xs:date(a) >= xs:date(b)``.
    """

    __slots__ = ('minutes',)

    def __init__(self, minutes):
        self.minutes = minutes  # The start of the date in minutes (UTC), None for the empty sequence.

    def _compare(self, other, comparator):
        if not isinstance(other, XsDate):
            return NotImplemented
        return self.minutes is not None and other.minutes is not None and comparator(self.minutes, other.minutes)

    def __eq__(self, other):
        return self._compare(other, operator.eq)

    def __ne__(self, other):
        return self._compare(other, operator.ne)

    def __lt__(self, other):
        return self._compare(other, operator.lt)

    def __le__(self, other):
        return self._compare(other, operator.le)

    def __gt__(self, other):
        return self._compare(other, operator.gt)

    def __ge__(self, other):
        return self._compare(other, operator.ge)

    __hash__ = None

    def __repr__(self):
        return f'XsDate({self.minutes!r})'


class Evaluator:
    """ Utilities to evaluate the tests of the rules on a tree, passed to every rule as ``rule(self, ev)``.

    One evaluator is created for each validation. It gives access to the tree (``root``), to the global variables of
    the Schematron (``variables``, filled by the ``_prepare`` of the validator), and offers:

    - a fast navigation in the tree (``nodes``, ``attr``, ``present``, ``elements``, ``xpath``), relative to the
      context node of the rule (``node``) by default;
    - the Python equivalents of the XPath 2.0 functions used by the Schematron tests (``normalize_space``,
      ``to_decimal``, ...). They accept an lxml element, an attribute value (str) or None (the empty sequence), so that
      ``ev.normalize_space(ev.only(ev.nodes('cbc:ID')))`` behaves like ``normalize-space(cbc:ID)``. They don't
      depend on the tree: they can also be called on the class (``Evaluator.normalize_space(value)``).

    The tree doesn't change during the validation: the evaluator caches what the rules look up repeatedly, so that
    the rules don't have to (no pre-computation, no cache in the rules). The children of each element by tag, the
    elements of each tag, the results of the absolute paths and the normalized values of the elements are computed the
    first time a rule needs them, then shared by all the rules.
    """

    def __init__(self, root, namespaces, xpath_cache=None, path_cache=None):
        """
        :param root: The root element of the validated tree.
        :param namespaces: The prefixes usable in the paths and XPath expressions.
        :param xpath_cache: Dict caching the compiled XPath expressions, shared by the evaluators of a validator.
        :param path_cache: Dict caching the compiled paths of ``nodes``, shared by the evaluators of a validator.
        """
        self.root = root
        self.namespaces = namespaces
        self.variables = _Variables()  # The global variables of the Schematron, defined with ``let``.
        self.node = None  # The context node of the rule being evaluated, set by the validator.
        self._xpath_cache = {} if xpath_cache is None else xpath_cache
        self._path_cache = {} if path_cache is None else path_cache
        self._presence = {}  # {tag: bool}
        self._elements = {}  # {tag: [element]}
        self._child_indexes = {}  # {element: {tag: [child]}}
        self._attribute_names = None  # {name}, the names of the attributes of the tree, collected on first use.
        self._absolute_paths = {}  # {path: result} for the paths starting with '/': they don't depend on the node.
        self._normalized = {}  # {element: normalize-space(element)}
        # normalize_space() is static, but called on an evaluator (ev.normalize_space), it caches its result for each
        # element: the rules normalize the same identifiers and codes many times.
        self.normalize_space = self._cached_normalize_space

    # -------------------------------------------------------------------------
    # Navigation in the tree
    # -------------------------------------------------------------------------

    def present(self, tag):
        """ Whether an element with this (Clark notation) tag is in the tree. Most of the time, ``root.iter(tag)`` tells
        it immediately when the tag is absent: libxml2 knows that the name is not in the document.
        """
        present = self._presence.get(tag)
        if present is None:
            present = self._presence[tag] = next(self.root.iter(tag), None) is not None
        return present

    def present_attribute(self, name):
        """ Whether an attribute with this name is in the tree. """
        if self._attribute_names is None:
            self._attribute_names = {name for element in self.root.iter(etree.Element) for name in element.attrib}
        return name in self._attribute_names

    def elements(self, tag):
        """ The elements with this (Clark notation) tag, in document order. """
        elements = self._elements.get(tag)
        if elements is None:
            elements = self._elements[tag] = list(self.root.iter(tag)) if self.present(tag) else []
        return elements

    def nodes(self, path='.', node=CONTEXT_NODE):
        """ The sequence selected by an XPath path, like in the Schematron tests: ``ev.nodes('../cbc:ID/text()')``.

        The elements are returned as lxml elements, the text nodes (``text()``) and attributes (``@name``) as strings,
        which all the XPath functions of the evaluator accept.

        The paths made of element names, ``.``, ``..`` and a last ``text()`` or ``@name`` step, and ``//name``, are
        evaluated in Python, several times faster than lxml: the children of each node are indexed by tag the first
        time they are looked up, and the index is shared by all the rules during the validation. The other paths
        (predicates, axes, ``//`` in a path, ...) are evaluated by lxml in XPath 1.0, once per validation for the
        absolute ones: the paths are the same in XPath 1.0 and 2.0, as long as they don't call XPath 2.0 functions.

        :param path: The path, relative to the node.
        :param node: The node the path starts from, by default the context node of the rule (``ev.node``).
        """
        if node is CONTEXT_NODE:
            node = self.node
        compiled = self._path_cache.get(path)
        if compiled is None:
            compiled = self._path_cache[path] = self._compile_path(path)
        kind, steps = compiled
        if kind == 'children':
            # Element names only, the most frequent paths.
            nodes = [node]
            for tag in steps:
                nodes = [child for current in nodes for child in self._children(current).get(tag, ())]
                if not nodes:
                    break
            return nodes
        if kind == 'xpath':
            if path[0] == '/':
                result = self._absolute_paths.get(path)
                if result is None:
                    result = self._absolute_paths[path] = self.xpath(self.root, path)
                return list(result)
            return self.xpath(node, path)
        if kind == 'descendants':
            return list(self.elements(steps))
        nodes = [node]
        for step, name in steps:
            if step == 'child':
                nodes = [child for current in nodes for child in self._children(current).get(name, ())]
            elif step == 'parent':
                parent = nodes[0].getparent()
                if len(nodes) > 1 or parent is None:
                    # Several nodes (the duplicates must be removed in document order) or the parent of the root (the
                    # document node, which lxml doesn't expose as an element): let libxml2 evaluate the path.
                    return self.xpath(node, path)
                nodes = [parent]
            elif step == 'text':
                nodes = [text for current in nodes for text in self.text_nodes(current)]
            elif step == 'attribute':
                nodes = [value for value in (current.get(name) for current in nodes) if value is not None]
            if not nodes:
                break
        return nodes

    def attr(self, name, node=CONTEXT_NODE):
        """ ``@name``: the value of the attribute of the node, None when the node doesn't have it (or is None, the empty
        sequence). Same as ``ev.only(ev.nodes('@name', node))``.

        :param name: The name of the attribute, without prefix.
        :param node: The element, by default the context node of the rule (``ev.node``).
        """
        if node is CONTEXT_NODE:
            node = self.node
        return None if node is None else node.get(name)

    def let(self, name, value):
        """ Define the global variable ``$name`` of the Schematron (``<let name="name" value="..."/>``) as
        ``value(ev)``, evaluated now: the variables defined before can be used.

        When the evaluation raises a dynamic error, the variable has no value. As in XSLT, where an error in a pattern
        makes it not match, the rule contexts using the variable select nothing; the rules reading it
        (``ev.variables[name]``) raise the error.
        """
        try:
            self.variables[name] = value(self)
        except (XPathDynamicError, ValueError) as error:
            self.variables.errors[name] = error

    def xpath(self, node, expression, **variables):
        """ Evaluate an XPath 1.0 expression on the node. The expression is compiled once. """
        compiled = self._xpath_cache.get(expression)
        if compiled is None:
            compiled = self._xpath_cache[expression] = etree.XPath(expression, namespaces=self.namespaces)
        return compiled(node, **variables)

    def _children(self, node):
        """ The children of the node by tag: {tag: [child]}. """
        index = self._child_indexes.get(node)
        if index is None:
            index = self._child_indexes[node] = {}
            for child in node:
                index.setdefault(child.tag, []).append(child)
        return index

    def _compile_path(self, path):
        """ The compiled path for ``nodes``: ('children', (Clark tag, ...)) for a path of element names,
        ('descendants', Clark tag) for ``//name``, ('steps', [(step, Clark name or None)]) for a path that can be walked
        in Python, ('xpath', None) otherwise.
        """
        if path.startswith('//') and _NAME_RE.fullmatch(path[2:]):
            prefix, _sep, local_name = path[2:].rpartition(':')
            if not prefix or prefix in self.namespaces:
                return 'descendants', f'{{{self.namespaces[prefix]}}}{local_name}' if prefix else local_name
        steps = []
        parts = path.split('/')
        for index, part in enumerate(parts):
            last = index == len(parts) - 1
            if part == '.':
                continue
            if part == '..':
                steps.append(('parent', None))
            elif part == 'text()' and last:
                steps.append(('text', None))
            elif _NAME_RE.fullmatch(part.removeprefix('@')) and (last or not part.startswith('@')):
                prefix, _sep, local_name = part.removeprefix('@').rpartition(':')
                if prefix and prefix not in self.namespaces:
                    return 'xpath', None
                name = f'{{{self.namespaces[prefix]}}}{local_name}' if prefix else local_name
                steps.append(('attribute' if part.startswith('@') else 'child', name))
            else:
                return 'xpath', None  # '' (from '//' or a leading '/'), predicates, axes, functions, wildcards...
        if all(step == 'child' for step, _name in steps):
            return 'children', tuple(name for _step, name in steps)
        return 'steps', steps

    # -------------------------------------------------------------------------
    # XPath 2.0 functions
    # -------------------------------------------------------------------------

    @staticmethod
    def string_value(value):
        """ ``string(value)``: the text of the node and its descendants, '' for an empty sequence. """
        if value is None:
            return ''
        if isinstance(value, str):
            return value
        if not len(value):
            return value.text or ''  # No children (not even comments): the text is the whole string value.
        return ''.join(value.itertext())

    def _cached_normalize_space(self, value):
        """ ``normalize_space(value)``, cached for the elements. """
        if value is None or isinstance(value, str):
            return Evaluator.normalize_space(value)
        result = self._normalized.get(value)
        if result is None:
            result = self._normalized[value] = Evaluator.normalize_space(value)
        return result

    @staticmethod
    def normalize_space(value):
        """ ``normalize-space(value)`` """
        return _XML_WHITESPACE_RE.sub(' ', Evaluator.string_value(value)).strip(XML_WHITESPACE)

    @staticmethod
    def concat(*values):
        """ ``concat(values...)``: the string values, '' for the empty sequences (None). """
        return ''.join(Evaluator.string_value(value) for value in values)

    @staticmethod
    def only_digits(value):
        """ ``string-length(translate(value, '1234567890', '')) = 0`` """
        return all(char in '0123456789' for char in value)

    @staticmethod
    def to_decimal(value):
        """ ``xs:decimal(value)``, raising ValueError when the value is not a valid decimal. """
        text = Evaluator.string_value(value).strip(XML_WHITESPACE)
        if not _DECIMAL_RE.fullmatch(text):
            raise ValueError(f"{text!r} is not a valid xs:decimal")
        return Decimal(text)

    @staticmethod
    def to_double(value):
        """ ``xs:double(value)``, raising ValueError when the value is not a valid double. """
        text = Evaluator.string_value(value).strip(XML_WHITESPACE)
        if not _DOUBLE_RE.fullmatch(text):
            raise ValueError(f"{text!r} is not a valid xs:double")
        number = float(text)  # Python accepts the same special values: 'INF', '+INF', '-INF' and 'NaN'.
        if number == 0 and _INTEGER_RE.fullmatch(text):
            return 0.0  # Saxon casts '-0' as an integer: it is not the negative zero.
        return number

    @staticmethod
    def number(value):
        """ ``number(value)``: the xs:double value, NaN when the value is not a valid double (or None). """
        text = Evaluator.string_value(value).strip(XML_WHITESPACE)
        return float(text) if _DOUBLE_RE.fullmatch(text) else math.nan

    @staticmethod
    def castable_as_integer(value):
        """ ``value castable as xs:integer`` """
        return bool(_INTEGER_RE.fullmatch(Evaluator.string_value(value).strip(XML_WHITESPACE)))

    @staticmethod
    def to_integer(value):
        """ ``xs:integer(value)``: a string is parsed, a double is truncated. Raises XPathDynamicError when the value is
        not castable as an integer (NaN and the infinites included).
        """
        if isinstance(value, float):
            if not math.isfinite(value):
                raise XPathDynamicError(f"{value!r} cannot be converted to xs:integer")
            return int(value)
        text = Evaluator.string_value(value).strip(XML_WHITESPACE)
        if not _INTEGER_RE.fullmatch(text):
            raise XPathDynamicError(f"{text!r} is not a valid xs:integer")
        return int(text)

    @staticmethod
    def mod(dividend, divisor):
        """ ``dividend mod divisor``: the remainder has the sign of the dividend (in Python, of the divisor). """
        if isinstance(dividend, int) and isinstance(divisor, int):
            remainder = abs(dividend) % abs(divisor)
            return remainder if dividend >= 0 else -remainder
        return math.fmod(dividend, divisor)

    @staticmethod
    def idiv(dividend, divisor):
        """ ``dividend idiv divisor``: the quotient truncated towards zero, an error for NaN and the infinites. """
        if not (math.isfinite(dividend) and math.isfinite(divisor)):
            raise XPathDynamicError(f"{dividend!r} idiv {divisor!r} is not an integer")
        return int(dividend / divisor) if isinstance(dividend, float) or isinstance(divisor, float) else (
            abs(dividend) // abs(divisor) * (1 if (dividend >= 0) == (divisor > 0) else -1)
        )

    @staticmethod
    def translate(value, from_chars, to_chars):
        """ ``translate(value, from_chars, to_chars)``: the characters of ``from_chars`` are replaced by the character
        at the same position in ``to_chars``, or removed when there is none.
        """
        table = {}
        for index, char in enumerate(from_chars):
            table.setdefault(ord(char), to_chars[index] if index < len(to_chars) else None)
        return Evaluator.string_value(value).translate(table)

    @staticmethod
    def tokenize(value, pattern):
        """ ``tokenize(value, pattern)``, the regular expression being written for Python. """
        text = Evaluator.string_value(value)
        return re.split(pattern, text) if text else []

    @staticmethod
    def to_boolean(value):
        """ ``xs:boolean(value)``, raising ValueError when the value is not a valid boolean. """
        text = Evaluator.string_value(value).strip(XML_WHITESPACE)
        if text in ('true', '1'):
            return True
        if text in ('false', '0'):
            return False
        raise ValueError(f"{text!r} is not a valid xs:boolean")

    @staticmethod
    def date(value):
        """ ``xs:date(value)``: an ``XsDate``, to compare like XPath does (``ev.date(a) >= ev.date(b)``), empty for
        None (the empty sequence). Year 0 and negative years are valid. Raises ValueError when the value is not
        castable as ``xs:date``.
        """
        if value is None:
            return XsDate(None)
        text = Evaluator.string_value(value).strip(XML_WHITESPACE)
        if not (match := _DATE_RE.fullmatch(text)):
            raise ValueError(f"{text!r} is not a valid xs:date")
        year, month, day = int(match[1]), int(match[2]), int(match[3])
        # The Gregorian calendar repeats every 400 years (146097 days).
        days = dt.date(2000 + year % 400, month, day).toordinal() + year // 400 * 146097
        offset = 0
        if match[5]:
            hours, minutes = int(match[6]), int(match[7])
            if hours > 14 or minutes > 59:
                raise ValueError(f"{text!r} is not a valid xs:date")
            offset = (hours * 60 + minutes) * (1 if match[5] == '+' else -1)
        return XsDate(days * 1440 - offset)

    @staticmethod
    def castable_as_date(value):
        """ ``value castable as xs:date`` """
        if value is None:
            return False
        try:
            Evaluator.date(value)
        except ValueError:
            return False
        return True

    @staticmethod
    def xpath_round(value, precision=0):
        """ ``round(value * 10^precision) div 10^precision``: halves are rounded towards positive infinity. """
        quantum = Decimal(1).scaleb(-precision)
        return (value / quantum + Decimal('0.5')).to_integral_value(rounding=ROUND_FLOOR) * quantum

    @staticmethod
    def decimal_sum(values):
        """ ``sum(values/xs:decimal(.))`` """
        return sum((Evaluator.to_decimal(value) for value in values), Decimal(0))

    @staticmethod
    def only(items):
        """ The item of a sequence passed where XPath 2.0 expects at most one item (``normalize-space(cbc:ID)``,
        ``xs:decimal(cbc:Amount)``, ...): None for an empty sequence, an error for a sequence of several items.
        """
        if len(items) > 1:
            raise XPathDynamicError(f"A sequence of more than one item is not allowed here: {items!r}")
        return items[0] if items else None

    @staticmethod
    def text_nodes(element):
        """ ``element/text()``: the non-empty texts before the first child and after each child of the element. """
        return [text for text in (element.text, *(child.tail for child in element)) if text]
