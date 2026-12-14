# Part of Odoo. See LICENSE file for full copyright and licensing details.
import math
import operator

from lxml import etree

from odoo.tests import tagged
from odoo.tests.common import BaseCase

from odoo.addons.file_validator.validators import (
    ERROR,
    FATAL,
    WARNING,
    AbstractTreeValidator,
    Evaluator,
    XPathDynamicError,
    XsDate,
    context,
)


class DummyValidator(AbstractTreeValidator):

    @context('item[@kind = "special"]', pattern='first', message="Special items need a code.")
    def SPECIAL_1(self, ev):
        return ev.attr('code')

    @context('item', pattern='first', message="Items need a name.", flag=WARNING)
    def ITEM_1(self, ev):
        # Not called on the special items: they are matched by the previous rule of the pattern.
        return ev.attr('name')

    @context('/root/item', pattern='second', message="Items must be positive.")
    def ITEM_2(self, ev):
        return int(ev.attr('value')) > 0


@tagged('post_install', '-at_install')
class TestTreeValidator(BaseCase):

    def _validate(self, validator_class, xml):
        return [
            (issue.rule_id, issue.flag, issue.path)
            for issue in validator_class().validate(etree.fromstring(xml))
        ]

    def test_rule_semantics(self):
        issues = self._validate(DummyValidator, """
            <root>
                <item kind="special" value="1"/>
                <item kind="special" code="X" value="-1"/>
                <item value="1"/>
                <item name="ok" value="1"/>
                <item name="ok" value="NaN"/>
            </root>
        """)
        self.assertEqual(issues, [
            # Within a pattern, only the first matching rule applies; the patterns are independent.
            ('SPECIAL-1', FATAL, '/root/item[1]'),
            ('ITEM-2', FATAL, '/root/item[2]'),
            ('ITEM-1', WARNING, '/root/item[3]'),
            # A rule raising an exception is reported without stopping the validation.
            ('ITEM-2', ERROR, '/root/item[5]'),
        ])

    def test_variables(self):
        """ The variables defined by ev.let in _prepare are used by the rule contexts ($name) and the rules. A variable
        raising a dynamic error makes the contexts using it select nothing, and the rules reading it fail.
        """
        class VariableValidator(AbstractTreeValidator):
            def _prepare(self, ev):
                super()._prepare(ev)
                ev.let('minimum', lambda ev: ev.attr('minimum', ev.root))
                ev.let('maximum', lambda ev: ev.only(ev.nodes('max/@value', ev.root)))

            @context('item[@value < $minimum]', pattern='first', message="Items must reach the minimum.")
            def ITEM_MIN(self, ev):
                return False

            @context('item[@value > $maximum]', pattern='second', message="Items must not exceed the maximum.")
            def ITEM_MAX(self, ev):
                return False

            @context('root', pattern='third', message="The maximum must be positive.")
            def ROOT_MAX(self, ev):
                return int(ev.variables['maximum']) > 0

        issues = self._validate(VariableValidator, """
            <root minimum="2"><max value="5"/><item value="1"/><item value="7"/></root>
        """)
        self.assertEqual(issues, [('ITEM-MIN', FATAL, '/root/item[1]'), ('ITEM-MAX', FATAL, '/root/item[2]')])

        # Two max: $maximum raises an error.
        issues = self._validate(VariableValidator, """
            <root minimum="2"><max value="5"/><max value="6"/><item value="1"/><item value="7"/></root>
        """)
        self.assertEqual(issues, [('ROOT-MAX', ERROR, '/root'), ('ITEM-MIN', FATAL, '/root/item[1]')])

    def test_variable_predicates(self):
        """ A predicate made of a number variable selects a position among the siblings, any other is a condition. """
        class PositionValidator(AbstractTreeValidator):
            def _prepare(self, ev):
                super()._prepare(ev)
                ev.let('position', lambda ev: 2)
                ev.let('flag', lambda ev: True)
                ev.let('code', lambda ev: 'X')

            @context('item[$position]', pattern='first', message="Second item.")
            def SECOND(self, ev):
                return False

            @context('item[$flag and @code = $code]', pattern='second', message="Item X.")
            def CODE_X(self, ev):
                return False

        issues = self._validate(PositionValidator, """
            <root><group><item/><item code="X"/></group><group><item code="X"/><item/><item/></group></root>
        """)
        self.assertEqual(issues, [
            ('SECOND', FATAL, '/root/group[1]/item[2]'),
            ('CODE-X', FATAL, '/root/group[1]/item[2]'),
            ('CODE-X', FATAL, '/root/group[2]/item[1]'),
            ('SECOND', FATAL, '/root/group[2]/item[2]'),
        ])

    def test_variables_all(self):
        """ $a and $b, as Saxon evaluates it: false when a variable is false, even if the other one raised an error. """
        ev = Evaluator(etree.fromstring('<root/>'), {})
        ev.let('true', lambda ev: True)
        ev.let('false', lambda ev: False)
        ev.let('error', lambda ev: ev.only(['a', 'b']))
        self.assertTrue(ev.variables.all('true', 'true'))
        self.assertFalse(ev.variables.all('error', 'false'))
        self.assertFalse(ev.variables.all('false', 'error'))
        with self.assertRaises(XPathDynamicError):
            ev.variables.all('true', 'error')

    def test_subclass_rules(self):
        class SubValidator(DummyValidator):
            # Disable a rule.
            SPECIAL_1 = None

            # Override the implementation of a rule, keeping its declaration.
            def ITEM_2(self, ev):
                return int(ev.attr('value')) >= 0

            @context('root', pattern='third', message="The root needs an id.")
            def ROOT_1(self, ev):
                return ev.attr('id')

        issues = self._validate(SubValidator, """
            <root>
                <item kind="special" value="0"/>
                <item name="ok" value="-1"/>
            </root>
        """)
        self.assertEqual(issues, [
            ('ROOT-1', FATAL, '/root'),
            # Without SPECIAL-1, the special items are checked by ITEM-1.
            ('ITEM-1', WARNING, '/root/item[1]'),
            ('ITEM-2', FATAL, '/root/item[2]'),
        ])

    def test_evaluator_context_node(self):
        class NodesValidator(AbstractTreeValidator):

            @context('item', pattern='first', message="The item must have the code of its group.")
            def ITEM_1(self, ev):
                # ev.nodes() starts from the context node of the rule (ev.node).
                return ev.nodes('@code') == ev.nodes('../@code')

        issues = self._validate(NodesValidator, """
            <root>
                <group code="A"><item code="A"/><item code="B"/></group>
                <group code="B"><item code="B"/></group>
            </root>
        """)
        self.assertEqual(issues, [('ITEM-1', FATAL, '/root/group[1]/item[2]')])


@tagged('post_install', '-at_install')
class TestEvaluator(BaseCase):

    def test_nodes(self):
        """ ev.nodes() gives the same sequences as XPath, whether the path is evaluated in Python or by lxml. """
        namespaces = {'a': 'urn:a', 'b': 'urn:b'}
        root = etree.fromstring("""
            <a:root xmlns:a="urn:a" xmlns:b="urn:b" a:attr="1">
                <a:item code="X">first<!-- comment -->second<b:name>N1</b:name>third</a:item>
                <a:item><b:name>N2</b:name><b:name lang="en">N3</b:name></a:item>
                <plain>no namespace</plain>
            </a:root>
        """)
        item = root[0]
        name = item.find('b:name', namespaces)
        cases = [
            (root, ['.', 'a:item', 'a:item/b:name', 'a:item/b:name/text()', 'a:item/@code', 'a:item/b:name/@lang',
                    '@a:attr', 'plain', 'plain/text()', 'a:missing/b:name', '../a:root', '..',
                    'a:item[b:name]/@code', '//b:name', '//a:root', '//plain', '//a:missing', 'a:item/b:name[2]',
                    '*/b:name']),
            (item, ['.', 'text()', '..', '../a:item', '../a:item/b:name/text()', '../@a:attr', 'b:name/..']),
            (name, ['../..', '../../plain/text()', '../text()', '../../a:item/b:name']),
        ]
        ev = Evaluator(root, namespaces)
        for node, paths in cases:
            for path in paths:
                with self.subTest(node=node.tag, path=path):
                    self.assertEqual(ev.nodes(path, node), node.xpath(path, namespaces=namespaces))
        ev.node = item
        self.assertEqual(ev.nodes('text()'), ['first', 'second', 'third'])
        self.assertEqual(ev.nodes(), [item])

    def test_attr(self):
        root = etree.fromstring('<root><item code="X" empty=""/></root>')
        ev = Evaluator(root, {})
        ev.node = root[0]
        self.assertEqual(ev.attr('code'), 'X')
        self.assertEqual(ev.attr('empty'), '')
        self.assertIsNone(ev.attr('missing'))
        self.assertIsNone(ev.attr('code', root))
        self.assertIsNone(ev.attr('code', None))
        self.assertTrue(ev.present_attribute('code'))
        self.assertTrue(ev.present_attribute('empty'))
        self.assertFalse(ev.present_attribute('missing'))

    def test_numbers(self):
        """ The XPath functions and operators on numbers and strings. """
        self.assertEqual(Evaluator.mod(-7, 3), -1)  # The sign of the dividend, unlike Python's %.
        self.assertEqual(Evaluator.mod(7, -3), 1)
        self.assertTrue(math.isnan(Evaluator.mod(math.nan, 11)))
        self.assertEqual(Evaluator.idiv(-7, 2), -3)  # Truncated towards zero, unlike Python's //.
        self.assertEqual(Evaluator.idiv(18.0, 10), 1)
        with self.assertRaises(XPathDynamicError):
            Evaluator.idiv(math.nan, 10)
        self.assertEqual(Evaluator.number(' 5 '), 5)
        self.assertEqual(Evaluator.number('+INF'), math.inf)
        for value in ('', 'abc', '١', None):
            with self.subTest(value=value):
                self.assertTrue(math.isnan(Evaluator.number(value)))
        self.assertEqual(str(Evaluator.to_double('-0')), '0.0')  # Cast as an integer by Saxon: not the negative zero.
        self.assertEqual(str(Evaluator.to_double('-0.0')), '-0.0')
        self.assertTrue(Evaluator.castable_as_integer(' -12 '))
        self.assertFalse(Evaluator.castable_as_integer('1.0'))
        self.assertEqual(Evaluator.to_integer(' -12 '), -12)
        self.assertEqual(Evaluator.to_integer(12.9), 12)
        for value in ('', ' ', '+', '1.0', math.nan, math.inf):
            with self.subTest(value=value), self.assertRaises(XPathDynamicError):
                Evaluator.to_integer(value)
        self.assertEqual(Evaluator.translate('abcabc', 'abc', 'AB'), 'ABAB')  # c has no replacement: removed.
        self.assertEqual(Evaluator.tokenize('a|b||c', r'\|'), ['a', 'b', '', 'c'])
        self.assertEqual(Evaluator.tokenize('', '-'), [])
        self.assertEqual(Evaluator.concat(None, 'a', etree.fromstring('<x>b</x>')), 'ab')

    def test_date(self):
        date = Evaluator.date
        self.assertTrue(date('2024-01-31') < date('2024-02-01'))
        self.assertTrue(date(' 2024-01-31\n') == date('2024-01-31'))
        # The timezone is taken into account, a date without timezone being in UTC.
        self.assertTrue(date('2024-01-01+02:00') < date('2024-01-01'))
        self.assertTrue(date('2024-01-01Z') == date('2024-01-01'))
        self.assertTrue(date('0000-01-01') < date('0001-01-01'))
        # A comparison with the empty sequence is false, whatever the operator.
        for compare in (operator.eq, operator.ne, operator.lt, operator.le, operator.gt, operator.ge):
            with self.subTest(comparison=compare.__name__):
                self.assertFalse(compare(date(None), date('2024-01-01')))
                self.assertFalse(compare(date('2024-01-01'), date(None)))
                self.assertFalse(compare(date(None), date(None)))
        self.assertIsInstance(date('2024-01-01'), XsDate)
        for invalid in ('', '2024-02-30', '2024-1-01', '2024-01-01+15:00', '01/01/2024'):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    date(invalid)
                self.assertFalse(Evaluator.castable_as_date(invalid))
        self.assertTrue(Evaluator.castable_as_date('2024-02-29'))
        self.assertFalse(Evaluator.castable_as_date(None))
