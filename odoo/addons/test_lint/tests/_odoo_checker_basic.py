from astroid import nodes
from pylint import checkers


class OdooBasicChecker(checkers.BaseChecker):
    """Same as pylint's eval-used and unreachable, without inferring every function call."""

    name = 'odoo'
    msgs = {
        'E8511': (
            'Unreachable code',
            'odoo-unreachable',
            'Code after a return, raise, break or continue is never executed.',
        ),
        'E8512': (
            'Use of eval',
            'odoo-eval-used',
            'Use safe_eval or literal_eval instead of eval.',
        ),
    }

    def _check_unreachable(self, node):
        unreachable = node.next_sibling()
        # a lone yield after a return is how empty generators are written
        if (
            isinstance(node, nodes.Return)
            and isinstance(unreachable, nodes.Expr)
            and isinstance(unreachable.value, nodes.Yield)
        ):
            unreachable = unreachable.next_sibling()
        if unreachable:
            self.add_message('odoo-unreachable', node=unreachable)

    visit_return = visit_raise = visit_break = visit_continue = _check_unreachable

    def visit_call(self, node):
        if isinstance(node.func, nodes.Name) and node.func.name == 'eval':
            self.add_message('odoo-eval-used', node=node)


def register(linter):
    linter.register_checker(OdooBasicChecker(linter))
