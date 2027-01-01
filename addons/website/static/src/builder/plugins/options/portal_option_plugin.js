import { Plugin, shared } from "@html_editor/plugin";
import { closestElement } from "@html_editor/utils/dom_traversal";
import { withSequence } from "@html_editor/utils/resource";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { renderToElement } from "@web/core/utils/render";
import { StyleAction } from "@html_builder/core/core_builder_action_plugin";
import { BuilderAction } from "@html_builder/core/builder_action";

// Ids of the powerbox categories and commands to hide in the portal texts.
const TEXT_EXCLUDED_POWERBOX_IDS = ["basic_block", "media", "website"];

const TEXT_AREA_SELECTOR = ".o_portal_cards, .o_portal_side_texts";

export class PortalOptionPlugin extends Plugin {
    static id = "portalOption";
    static dependencies = ["customizeWebsite", "remove"];
    static shared = shared(["getPortalCards", "loadPortalCards", "updatePortalCards"]);
    /** @type {import("plugins").WebsiteResources} */
    resources = {
        builder_actions: {
            SetStylePortalCardAction,
            SetPortalCardGapAction,
            UpdatePortalCardListAction,
        },
        anchor_excluded_selectors: ".o_portal_index_card",
        properties: { predicate: ".o_portal_index_card > *", immutableLink: true },
        dropzone_selectors: {
            selector: "[data-snippet='s_inline_text'], .o_portal_text",
            dropNear: ".o_portal_index_card, .o_portal_text",
            dropIn: ".o_portal_side_texts",
            areaSelector: TEXT_AREA_SELECTOR,
        },
        is_valid_dropzone_position_predicates: this.isValidDropzonePosition.bind(this),
        is_powerbox_command_available_predicates: ({ categoryId, commandId }, { anchorNode }) => {
            if (
                [categoryId, commandId].some((id) => TEXT_EXCLUDED_POWERBOX_IDS.includes(id)) &&
                closestElement(anchorNode, ".o_portal_text")
            ) {
                return false;
            }
        },
        on_snippet_dropped_handlers: this.wrapDroppedText.bind(this),
        get_overlay_buttons: withSequence(3, {
            getButtons: this.getTextOverlayButtons.bind(this),
            editableOnly: false,
        }),
        dirty_trackers: {
            selector: TEXT_AREA_SELECTOR,
            dirtyClass: "o_dirty_portal_texts",
            match: "self",
        },
        on_will_save_handlers: this.savePortalOptions.bind(this),
        on_ready_to_save_document_handlers: this.savePortalEntries.bind(this),
    };

    setup() {
        this.lastNewTextId = 0;
        this.savedTextIds = [...this.editable.querySelectorAll(".o_portal_text")].map((el) =>
            Number(el.dataset.id)
        );
    }

    /**
     * Prevents dropping a text between two cards of the same row.
     */
    isValidDropzonePosition(previousEl, nextEl) {
        if (nextEl?.matches(".o_portal_index_card") && previousEl?.offsetTop === nextEl.offsetTop) {
            return false;
        }
    }

    wrapDroppedText({ snippetEl }) {
        if (!snippetEl.parentElement.matches(TEXT_AREA_SELECTOR)) {
            return;
        }
        const textEl = renderToElement("website.PortalText", {
            // Negative ids identify the texts that have no record yet.
            id: --this.lastNewTextId,
            name: snippetEl.dataset.name,
        });
        snippetEl.replaceWith(textEl);
        textEl.firstElementChild.append(snippetEl);
    }

    getTextOverlayButtons(el) {
        const removeButton = {
            class: "oe_snippet_remove text-danger oi oi-filled",
            icon: "delete",
            title: _t("Remove"),
            handler: () => this.dependencies.remove.removeElement(el),
        };
        return el.matches(".o_portal_text") ? [removeButton] : [];
    }

    getTextName(textEl) {
        return textEl.innerText.trim() || _t("Text");
    }

    getPortalCards() {
        const entryEls = this.editable.querySelectorAll(".o_portal_cards > [data-id]");
        return [...entryEls].flatMap((el) => {
            const id = Number(el.dataset.id);
            const show_in_portal = el.dataset.showInPortal !== "false";
            const entry = this.portalCards.find((entry) => entry.id === id);
            if (el.matches(".o_portal_text")) {
                const name = this.getTextName(el);
                const _hiddenProperties = ["show_in_portal"];
                return { ...entry, id, name, show_in_portal, _hiddenProperties };
            }
            return entry ? { ...entry, show_in_portal } : [];
        });
    }

    async loadPortalCards() {
        if (!this.portalCards) {
            const entries = await this.services.orm.searchRead(
                "portal.entry",
                [["category", "!=", "alert"]],
                ["name", "id", "sequence", "show_in_portal"]
            );
            this.portalCards = entries.filter((entry) => {
                const cardEl = this.document.querySelector(
                    `.o_portal_index_card[data-id='${entry.id}']`
                );
                // Cards still hidden by business logic, such as unavailable
                // payment methods, are omitted from the option.
                return (
                    cardEl &&
                    (cardEl.dataset.hiddenByBusinessRule !== "1" ||
                        !cardEl.classList.contains("d-none"))
                );
            });
        }
        return this.portalCards;
    }

    updatePortalCards(entries) {
        // Keep the row ids that the list sets on its items.
        this.portalCards = entries;
        this.applyPortalCardsToDOM(entries);
    }

    applyPortalCardsToDOM(entries) {
        const portalCardsEl = this.document.querySelector(".o_portal_cards");
        if (!portalCardsEl) {
            return;
        }
        const cardEls = [];
        for (const entry of entries) {
            const cardEl = portalCardsEl.querySelector(`:scope > [data-id='${entry.id}']`);
            if (!cardEl) {
                continue;
            }
            cardEl.dataset.showInPortal = entry.show_in_portal;
            // Use the static template attribute rather than the current d-none class,
            // which is stale on undo/redo replay.
            const hiddenByBusinessRule = cardEl.dataset.hiddenByBusinessRule === "1";
            cardEl.classList.toggle("d-none", !entry.show_in_portal || hiddenByBusinessRule);
            cardEls.push(cardEl);
        }
        // The cards omitted from the option may be visible to other users: they
        // keep their position.
        const listedEls = new Set(cardEls);
        const orderedEls = [...portalCardsEl.children].map((el) =>
            listedEls.has(el) ? cardEls.shift() : el
        );
        portalCardsEl.append(...orderedEls);
    }

    async savePortalEntries() {
        if (!this.editable.querySelector(".o_dirty_portal_texts")) {
            return;
        }
        const existingIds = [];
        const existingValues = [];
        const newTexts = [];
        const entryEls = this.editable.querySelectorAll(".o_dirty_portal_texts > [data-id]");
        entryEls.forEach((el, index) => {
            const id = Number(el.dataset.id);
            const values = {
                sequence: (index + 1) * 10,
                show_in_portal: el.dataset.showInPortal !== "false",
            };
            if (el.matches(".o_portal_text")) {
                values.category = el.parentElement.dataset.category || "text";
            }
            if (id > 0) {
                existingIds.push(id);
                existingValues.push(values);
                return;
            }
            const contentEl = el.querySelector(".o_portal_text_content").cloneNode(true);
            newTexts.push({
                ...values,
                name: this.getTextName(el),
                content: this.processThrough("clean_for_save_processors", contentEl).innerHTML,
            });
        });
        const removedTextIds = this.savedTextIds.filter(
            (id) => !this.editable.querySelector(`.o_portal_text[data-id='${id}']`)
        );
        const { orm, website } = this.services;
        const { lang } = website.currentWebsite.metadata;
        await Promise.all([
            orm.webSaveMulti("portal.entry", existingIds, existingValues, { specification: {} }),
            newTexts.length && orm.create("portal.entry", newTexts, { context: { lang } }),
            removedTextIds.length && orm.unlink("portal.entry", removedTextIds),
        ]);
    }

    async savePortalOptions() {
        const portalCardGap =
            this.document.documentElement.style.getPropertyValue("--portal-card-gap");
        if (portalCardGap) {
            await this.dependencies.customizeWebsite.customizeWebsiteVariables(
                { "portal-card-gap": portalCardGap },
                "null",
                false,
                false
            );
        }
    }
}

export class SetPortalCardGapAction extends BuilderAction {
    static id = "setPortalCardGap";
    static dependencies = ["customizeWebsite", "history"];

    getValue() {
        return (
            this.document.documentElement.style.getPropertyValue("--portal-card-gap") ||
            this.dependencies.customizeWebsite.getWebsiteVariableValue("portal-card-gap")
        );
    }

    apply({ value }) {
        const previousValue = this.getValue();
        this.dependencies.history.stageCustomOperation({
            apply: () => this.setGap(value),
            revert: () => this.setGap(previousValue),
        });
    }

    setGap(value) {
        this.document.documentElement.style.setProperty("--portal-card-gap", value);
    }
}

export class SetStylePortalCardAction extends StyleAction {
    static id = "setStylePortalCard";
    static dependencies = ["customizeWebsite", "color"];

    setup() {
        this.preview = false;
        this.dependencies.customizeWebsite.withCustomHistory(this);
    }
    /**
     * Applies the specified style to portal cards.
     *
     * @param {Object} params - Contains mainParam with the CSS property name
     * @param {string} value - The value to apply for the style property
     *
     */
    async apply({ params, value }) {
        const styleName = params.mainParam;
        const variableMap = {
            "border-style": "portal-card-border-style",
            "border-radius": "portal-card-border-radius",
            "border-width": "portal-card-border-width",
            "border-color": "portal-card-border-color",
        };

        if (styleName in variableMap) {
            if (styleName === "border-color") {
                return this.dependencies.customizeWebsite.customizeWebsiteColors({
                    [variableMap[styleName]]: value,
                });
            }
            return this.dependencies.customizeWebsite.customizeWebsiteVariables({
                [variableMap[styleName]]: value,
            });
        }
    }
}

export class UpdatePortalCardListAction extends BuilderAction {
    static id = "updatePortalCardList";
    static dependencies = ["portalOption"];

    setup() {
        this.preview = false;
    }
    async prepare() {
        await this.dependencies.portalOption.loadPortalCards();
    }
    apply({ editingElement, value }) {
        return this.dependencies.portalOption.updatePortalCards(JSON.parse(value), editingElement);
    }
    getValue() {
        return JSON.stringify(this.dependencies.portalOption.getPortalCards());
    }
}

registry.category("website-plugins").add(PortalOptionPlugin.id, PortalOptionPlugin);
