import { Component, t, useProps } from "@odoo/owl";
import { formatPercentage } from "@web/views/fields/formatters";

/**
 * Explains the deductibility applied on the taxes of a line: its sources (account, ...), the manual
 * override if any and the general deduction prorata, depending on the activity the purchase is used for when the
 * company is partially subject to VAT.
 */
export class TaxDeductibilityPopover extends Component {
    static template = "account.TaxDeductibilityPopover";
    props = useProps({
        details: t.any(),
        close: t.function().optional(),
    });

    get hasProrata() {
        return Math.abs(this.props.details.prorata - 1) >= 0.00005;
    }

    /**
     * The prorata is a factor of the rate of the line, unless that rate is 100% by default: then it is the only rate.
     */
    get prorataIsFactor() {
        return Boolean(this.props.details.sources.length || this.props.details.is_manual);
    }

    get showDefault() {
        return !this.props.details.sources.length && (this.props.details.is_manual || !this.hasProrata);
    }

    /**
     * The effective deductibility is only worth showing when it results from a multiplication: several sources, or
     * the prorata applied on top of the rate (a manual rate replaces the sources).
     */
    get isComputed() {
        const factors = this.props.details.is_manual ? 1 : this.props.details.sources.length;
        return factors + (this.hasProrata ? 1 : 0) > 1;
    }

    formatRate(rate) {
        return formatPercentage(rate, { digits: [16, 2] });
    }
}
