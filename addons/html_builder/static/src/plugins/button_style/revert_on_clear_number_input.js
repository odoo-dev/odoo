import { BuilderNumberInput } from "@html_builder/core/building_blocks/builder_number_input";

/** BuilderNumberInput that restores the previous value when cleared. */
export class RevertOnClearNumberInput extends BuilderNumberInput {
    setup() {
        super.setup();
        const { commit, preview } = this;
        this.preview = (value) => (value.trim() ? preview(value) : this.revertPreview());
        this.commit = (value) => {
            if (value.trim()) {
                return commit(value);
            }
            this.revertPreview();
            return this.displayValue;
        };
    }

    revertPreview() {
        if (!this.env.editor.isDestroyed) {
            this.env.editor.shared.operation.next(() => this.env.triggerDomUpdated());
        }
    }
}
