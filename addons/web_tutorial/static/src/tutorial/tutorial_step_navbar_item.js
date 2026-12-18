import { queryFirst, waitUntil } from "@odoo/hoot-dom";
import { TutorialStep } from "@web_tutorial/tutorial/tutorial_step";

/** The toggles of the apps menu (community) and of the home menu (enterprise) */
const APPS_TOGGLE = ".o_navbar_apps_menu button, .o_main_navbar .o_menu_toggle";

/**
 * A menu of an app, done once clicked in the navbar, or an app, done once
 * clicked in the apps menu or the home menu (`type: "menu_item"`). Until the
 * menu is shown, the pointer shows the section of the navbar opening it, or,
 * from another app, its app, or the toggle of the apps menu.
 */
export class TutorialStepNavbarItem extends TutorialStep {
    /**
     * @param {TutorialStepDefinition} definition
     * @param {boolean} done
     * @param {TutorialChapter} chapter
     */
    constructor(definition, done, chapter) {
        super(definition, done, chapter);
        const { menu_app, menu_section, name } = definition;
        const appsMenus = ":is(.o-dropdown--menu, .o_home_menu)";
        this.selector = `:is(.o_menu_sections, ${appsMenus}) a[data-menu-xmlid='${name}']`;
        /** The selectors of what opens the menu, from the closest */
        this.openerSelectors = [
            menu_section && `.o_menu_sections button[data-menu-xmlid='${menu_section}']`,
            menu_app && `${appsMenus} a[data-menu-xmlid='${menu_app}']`,
            APPS_TOGGLE,
        ].filter(Boolean);
    }

    /**
     * @param {ParentNode} root
     * @returns {HTMLElement | null} its menu, or the closest shown element
     *   opening it (see `openerSelectors`); none in a dialog, hiding the
     *   navbar
     * @override
     */
    findAnchor(root) {
        if (root !== document) {
            return null;
        }
        const menu = super.findAnchor(root);
        if (menu) {
            return menu;
        }
        for (const selector of this.openerSelectors) {
            const opener = queryFirst(selector, { visible: true });
            if (opener) {
                return opener;
            }
        }
        return null;
    }

    /**
     * @param {ParentNode} root
     * @param {Element} target
     * @returns {boolean} whether the click on the target does the step
     */
    isDoneBy(root, target) {
        return root === document && Boolean(target.closest(this.selector));
    }

    /**
     * Opens what opens the menu for the user (Next): the apps menu, its app,
     * its section, each one in turn, and clicks the menu
     * @param {ParentNode} root
     * @override
     */
    async perform(root) {
        let anchor = this.findAnchor(root);
        while (!this.skippable && anchor && !anchor.matches(this.selector)) {
            const level = this.#getOpenerLevel(anchor);
            anchor.click();
            anchor = await waitUntil(() => {
                if (this.done) {
                    return true;
                }
                const next = this.findAnchor(root);
                return next && this.#getOpenerLevel(next) < level && next;
            });
            if (this.done) {
                return;
            }
        }
        super.perform(root, anchor);
    }

    /**
     * @param {HTMLElement} anchor
     * @returns {number} how far the anchor is from the menu: -1 for the menu,
     *   the index of its selector among `openerSelectors` otherwise
     */
    #getOpenerLevel(anchor) {
        if (anchor.matches(this.selector)) {
            return -1;
        }
        return this.openerSelectors.findIndex((selector) => anchor.matches(selector));
    }
}
