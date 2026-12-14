# Part of Odoo. See LICENSE file for full copyright and licensing details.
import re
from abc import ABC
from dataclasses import dataclass, field

from lxml import etree

from .evaluator import Evaluator

FATAL = 'fatal'
WARNING = 'warning'
ERROR = 'error'  # The rule could not be evaluated (unexpected value, bug in the rule implementation, ...).


@dataclass(frozen=True)
class ValidationIssue:
    rule_id: str
    flag: str
    message: str
    path: str  # Path of the context node on which the rule failed.
    node: object = field(default=None, compare=False, repr=False)  # The context node itself.


@dataclass(frozen=True)
class _RuleDeclaration:
    context: str
    pattern: str
    flag: str
    message: str


def context(xpath, *, pattern, message, flag=FATAL):
    """ Declare the decorated method as the implementation of a Schematron assertion.

    The method is called once for each node matched by ``xpath``, as ``method(self, ev)``, ``ev`` being the
    ``Evaluator`` of the validated tree and ``ev.node`` the matched node, and returns a truthy value when the node is
    valid. Its name is the id of the assertion with the dashes replaced by underscores: ``BR_CO_10`` implements
    ``BR-CO-10``.

    :param xpath:   The ``context`` of the Schematron ``<rule>``, written in XPath 1.0 so lxml can evaluate it. As in
                    XSLT, a relative pattern (``cac:InvoiceLine``) matches nodes at any depth.
    :param pattern: The Schematron ``<pattern>`` the rule belongs to. Within a pattern, a node is only checked by the
                    first rule matching it, in the order of the methods (see ``AbstractTreeValidator``). Methods
                    sharing the same ``xpath`` and ``pattern`` are the assertions of the same rule.
    :param message: The message reported when the assertion fails.
    :param flag:    ``FATAL`` or ``WARNING``.
    """
    if flag not in (FATAL, WARNING):
        raise ValueError(f"Invalid flag {flag!r}, expected {FATAL!r} or {WARNING!r}.")

    def decorator(method):
        method._tree_validator_rule = _RuleDeclaration(
            context=' '.join(xpath.split()),
            pattern=pattern,
            flag=flag,
            message=message,
        )
        return method
    return decorator


def _split_top_level(expression, separator):
    """ Split the expression on the separator, outside brackets, parentheses and string literals:
    ``a | b[c | d] | (e | f)`` -> ``['a', 'b[c | d]', '(e | f)']``.
    """
    parts = []
    depth = 0
    quote = None
    start = 0
    for index, char in enumerate(expression):
        if quote:
            if char == quote:
                quote = None
        elif char in '\'"':
            quote = char
        elif char in '([':
            depth += 1
        elif char in ')]':
            depth -= 1
        elif char == separator and depth == 0:
            parts.append(expression[start:index])
            start = index + 1
    parts.append(expression[start:])
    return [part.strip() for part in parts]


def _split_top_level_union(expression):
    return _split_top_level(expression, '|')


def _match_pattern_to_xpath(match_pattern):
    """ Turn an XSLT match pattern into an XPath expression selecting all the nodes it matches.

    A node matches the relative pattern ``a/b`` if it is a ``b`` child of an ``a`` element anywhere in the document,
    i.e. if it is selected by ``//a/b``. Absolute and parenthesized branches are kept as they are.
    """
    return ' | '.join(
        branch if branch.startswith(('/', '(')) else f'//{branch}'
        for branch in _split_top_level_union(match_pattern)
    )


_STEP_RE = re.compile(r'(?P<name>[A-Za-z_][\w.-]*:[A-Za-z_][\w.-]*|[A-Za-z_][\w.-]*|\*)(?P<predicates>(\[.*\])?)', re.DOTALL)


# The predicates that may depend on the position of the node: a number, position(), last(). A predicate using a
# variable may also be a number, which is checked when the pattern is evaluated.
_POSITIONAL_PREDICATE_RE = re.compile(r'\[\s*\d|position\(|last\(')
_VARIABLE_RE = re.compile(r'\$([A-Za-z_][\w.-]*)')
_CANDIDATES = '__candidates'


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class _CompiledContext:
    """ Evaluate a match pattern on a tree, returning the matched elements (in no particular order).

    Evaluating a relative pattern as an XPath expression (``//a/b[p]``) costs one traversal of the whole document per
    branch of the union, even when the elements are absent. Instead:
    - the branches that are a plain element name (``cbc:Amount | cbc:BaseAmount | ...``) are evaluated together with
      ``root.iter(*tags)``: a single traversal in C, which is nearly free when the tags are absent from the document;
    - the other relative branches start from the elements named by their first step, found with ``root.iter(tag)``,
      and the rest of the branch is evaluated from them in XPath: ``a[p]/b[q]`` -> ``$__candidates[p]/b[q]``. The first
      step usually names an aggregate (cac:PartyIdentification, cac:Country, ...), much rarer than the leaves. As the
      position of a candidate is not the one of the node among its siblings, a predicate ``p`` that may be a number
      (``[1]``, ``[last()]``, ``[$n]``) is evaluated on the whole document instead;
    - the absolute branches (``/ubl:Invoice/cac:AllowanceCharge``) only walk down from the root: they are evaluated in
      XPath, if the element named by their last step is present in the document.
    """

    def __init__(self, match_pattern, namespaces):
        self.path = _match_pattern_to_xpath(match_pattern)
        self.namespaces = namespaces
        self._variable_names = tuple(dict.fromkeys(_VARIABLE_RE.findall(match_pattern)))  # The variables used ($name).
        self._tags = []  # Tags of the branches that are a plain element name.
        # [(tag of the first step, compiled XPath starting from $__candidates, variables of the predicates of the first
        # step, compiled XPath of the branch, used when one of these variables is a number)]
        self._candidate_branches = []
        self._branches = []  # [(XPath expression, tag of its last step or None if unknown)]
        for branch in _split_top_level_union(match_pattern):
            relative = branch[2:] if branch.startswith('//') else branch
            if not relative.startswith(('/', '(')):
                steps = _split_top_level(relative, '/')
                first = _STEP_RE.fullmatch(steps[0])
                if first and first['name'] != '*':
                    if len(steps) == 1 and not first['predicates']:
                        self._tags.append(self._clark(first['name']))
                        continue
                    if not _POSITIONAL_PREDICATE_RE.search(first['predicates']):
                        expression = '/'.join([f"${_CANDIDATES}{first['predicates']}", *steps[1:]])
                        self._candidate_branches.append((
                            self._clark(first['name']),
                            etree.XPath(expression, namespaces=namespaces),
                            tuple(_VARIABLE_RE.findall(first['predicates'])),
                            etree.XPath(_match_pattern_to_xpath(branch), namespaces=namespaces),
                        ))
                        continue
            # Any other branch: XPath, evaluated if the element named by its last step is present.
            last = None if branch.startswith('(') else _STEP_RE.fullmatch(_split_top_level(branch, '/')[-1])
            tag = self._clark(last['name']) if last and last['name'] != '*' else None
            self._branches.append((_match_pattern_to_xpath(branch), tag))
        self._xpaths = {}  # Cache of the compiled unions of branches.
        # The tags of which at least one must be present for the pattern to match anything, if they are all known.
        tags = [*self._tags, *(branch[0] for branch in self._candidate_branches), *(tag for _xpath, tag in self._branches)]
        self._required_tags = None if None in tags else tuple(dict.fromkeys(tags))

    def _clark(self, name):
        if ':' not in name:
            return name
        prefix, local_name = name.split(':')
        return f'{{{self.namespaces[prefix]}}}{local_name}'

    def __call__(self, ev):
        """ :param ev: The ``Evaluator`` of the validated tree. """
        root = ev.root
        if any(name in ev.variables.errors for name in self._variable_names):
            return []  # A variable used by the pattern raised an error: as in XSLT, the pattern doesn't match.
        variables = {name: ev.variables[name] for name in self._variable_names}
        if self._required_tags is not None and not any(map(ev.present, self._required_tags)):
            return []
        # The elements of the plain element name branches (disjoint lists).
        nodes = [node for tag in self._tags for node in ev.elements(tag)]
        results = []
        for tag, compiled, predicate_variables, whole_branch in self._candidate_branches:
            if any(_is_number(variables[name]) for name in predicate_variables):
                results.append(whole_branch(root, **variables))
                continue
            candidates = ev.elements(tag)
            if candidates:
                results.append(compiled(root, **variables, **{_CANDIDATES: candidates}))
        if self._branches:
            present = tuple(
                xpath
                for xpath, tag in self._branches
                if tag is None or ev.present(tag)
            )
            if present:
                compiled = self._xpaths.get(present)
                if compiled is None:
                    compiled = self._xpaths[present] = etree.XPath(' | '.join(present), namespaces=self.namespaces)
                results.append(compiled(root, **variables))
        results = [other_nodes for other_nodes in results if other_nodes]
        if not results:
            return nodes
        if not nodes and len(results) == 1:
            return results[0]
        # Union of the branches, without duplicates.
        seen = set(nodes)
        for other_nodes in results:
            for node in other_nodes:
                if node not in seen:
                    seen.add(node)
                    nodes.append(node)
        return nodes


class AbstractTreeValidator(ABC):
    """ Base class of the Python ports of Schematron files.

    A subclass implements one Schematron: one method per assertion, decorated with ``@context``. ``validate``
    evaluates every rule context on the tree (in C, by libxml2) and calls the assertions of the rule on each matched
    node, following the Schematron semantics:

    - patterns are independent: a node can be checked by one rule of each pattern;
    - within a pattern, a node is only checked by the first rule whose context matches it. The rules are ordered by
      class, following the method resolution order (a class before its bases, the bases from left to right), then
      by definition order in the class. A Schematron split over several mixins must list them in its order.

    The global variables of the Schematron (``<let>``) are defined once per validation in ``_prepare``, with
    ``ev.let(name, method)``: the rule contexts use them as ``$name``, the rules as ``ev.variables['name']``.
    """

    # Prefixes usable in the ``@context`` expressions and in the paths of the evaluator.
    namespaces = {}
    # The class of the evaluator passed to the rules, which a validator can extend with its own utilities.
    evaluator_class = Evaluator

    # Filled when a subclass is created.
    _rule_declarations = {}  # {method name: _RuleDeclaration}
    _patterns = {}  # {pattern: [(compiled context, (method name, ...)), ...]}, in definition order
    _compiled_xpaths = {}  # Cache of ``Evaluator.xpath``.
    _compiled_paths = {}  # Cache of ``Evaluator.nodes``.

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

        # A subclass can override a rule to change its implementation (the declaration of the parent is kept), or
        # disable it by setting it to None.
        mro = cls.__mro__
        declarations = {}
        order = {}  # {method name: (position in the MRO of the class declaring it, position in that class)}
        for klass in reversed(mro):
            for position, (name, attr) in enumerate(vars(klass).items()):
                if attr is None:
                    declarations.pop(name, None)
                elif declaration := getattr(attr, '_tree_validator_rule', None):
                    declarations[name] = declaration
                    order[name] = (mro.index(klass), position)
        cls._rule_declarations = declarations
        cls._compiled_xpaths = {}
        cls._compiled_paths = {}

        contexts_per_pattern = {}
        for name, declaration in sorted(declarations.items(), key=lambda item: order[item[0]]):
            rules = contexts_per_pattern.setdefault(declaration.pattern, {})
            rules.setdefault(declaration.context, []).append(name)
        cls._patterns = {
            pattern: [
                (_CompiledContext(rule_context, cls.namespaces), tuple(method_names))
                for rule_context, method_names in rules.items()
            ]
            for pattern, rules in contexts_per_pattern.items()
        }

    def _prepare(self, ev):
        """ Hook defining the global variables of the Schematron (``<let>``) with ``ev.let``, before the rules.

        :param ev: The ``Evaluator`` of the validated tree. The variables can be used in the rule contexts, e.g.
            ``cac:AccountingSupplierParty/cac:Party[$supplierCountry = 'NO']``.
        """

    def validate(self, tree):
        """ Validate the tree against all the rules of the class.

        :param tree: An lxml ``_Element`` or ``_ElementTree``.
        :return: The ``ValidationIssue`` of the failed assertions, in document order.
        """
        root = tree.getroot() if isinstance(tree, etree._ElementTree) else tree
        ev = self.evaluator_class(root, self.namespaces, self._compiled_xpaths, self._compiled_paths)
        self._prepare(ev)

        issues = []
        for pattern_rules in self._patterns.values():
            # Within a pattern, a node is only checked by the first rule matching it.
            checked_nodes = set() if len(pattern_rules) > 1 else None
            for compiled_context, method_names in pattern_rules:
                nodes = compiled_context(ev)
                if not nodes:
                    continue
                if not all(isinstance(node, etree._Element) for node in nodes):
                    raise TypeError(f"The rule context {compiled_context.path!r} must only select elements.")
                if checked_nodes is not None:
                    nodes = [node for node in nodes if node not in checked_nodes]
                    checked_nodes.update(nodes)
                methods = [(getattr(self, method_name), method_name) for method_name in method_names]
                for node in nodes:
                    ev.node = node
                    for method, method_name in methods:
                        try:
                            if method(ev):
                                continue
                        except Exception as e:  # noqa: BLE001 (report the rule instead of aborting the validation)
                            issues.append(self._issue(method_name, node, e))
                            continue
                        issues.append(self._issue(method_name, node))

        if len(issues) > 1:
            document_order = {node: index for index, node in enumerate(root.iter())}
            issues.sort(key=lambda issue: document_order.get(issue.node, -1))
        return issues

    def _issue(self, method_name, node, exception=None):
        rule_id = method_name.replace('_', '-')
        path = node.getroottree().getpath(node)
        if exception is not None:
            return ValidationIssue(rule_id, ERROR, f"[{rule_id}]-The rule could not be evaluated: {exception!r}", path, node)
        declaration = self._rule_declarations[method_name]
        return ValidationIssue(rule_id, declaration.flag, declaration.message, path, node)
