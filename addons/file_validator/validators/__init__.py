# Part of Odoo. See LICENSE file for full copyright and licensing details.
from .abstract_tree_validator import (
    ERROR,
    FATAL,
    WARNING,
    AbstractTreeValidator,
    ValidationIssue,
    context,
)
from .evaluator import Evaluator, XPathDynamicError, XsDate
from .ubl_cen_en16931 import UBLCenEn16931
from .ubl_peppol_en16931 import UBLPeppolEn16931

UBL_BIS3_VALIDATORS = (UBLCenEn16931, UBLPeppolEn16931)


def validate_ubl_bis3(tree):
    """ Validate a Peppol BIS Billing 3.0 invoice or credit note.

    :param tree: An lxml ``_Element`` or ``_ElementTree``.
    :return: The list of ``ValidationIssue`` raised by all the rule sets.
    """
    return [issue for validator_class in UBL_BIS3_VALIDATORS for issue in validator_class().validate(tree)]
