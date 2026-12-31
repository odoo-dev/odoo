import { onWillStart, proxy, signal, t, useEffect, useOnChange, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { HierarchyController } from "@web_hierarchy/hierarchy_controller";
import { HierarchyModel } from "@web_hierarchy/hierarchy_model";
import { HierarchyRenderer } from "@web_hierarchy/hierarchy_renderer";
import { hierarchyView } from "@web_hierarchy/hierarchy_view";

export class WebsiteViewHierarchyModel extends HierarchyModel {
    setup(params, services) {
        super.setup(params, services);
        this.hierarchyWebsiteId = false;
    }

    _getNextConfig(currentConfig, params) {
        const config = super._getNextConfig(currentConfig, params);
        if (this.hierarchyWebsiteId) {
            config.context.hierarchy_website_id = this.hierarchyWebsiteId;
        } else {
            delete config.context.hierarchy_website_id;
        }
        return config;
    }

    setHierarchyWebsiteId(websiteId) {
        this.hierarchyWebsiteId = websiteId || false;
        return this.load();
    }

    exportState() {
        return { ...super.exportState(), hierarchyWebsiteId: this.hierarchyWebsiteId };
    }
}

export class WebsiteViewHierarchyRenderer extends HierarchyRenderer {
    props = useProps({
        list: t.any(),
        openRecord: t.function(),
        archInfo: t.object(),
        searchedView: t.object().optional(),
    });

    setup() {
        super.setup();
        let lastSeq = 0;
        useEffect(() => {
            const canvas = this.canvas();
            if (!canvas) {
                return;
            }
            const { id, seq } = this.props.searchedView || {};
            // Read records so the highlight stays applied after node re-renders.
            this.graphLayout.records();
            canvas.querySelector(".o_search_found")?.classList.remove("o_search_found");
            if (id) {
                canvas
                    .querySelector(`.o_hierarchy_node_container[data-id="${id}"] .o_hierarchy_node`)
                    ?.classList.add("o_search_found");
                if (seq && seq !== lastSeq && this.graphLayout.getNodePosition(id)) {
                    lastSeq = seq;
                    this.panAndZoom.centerOn(this.graphLayout.getNodeBoundaries(id));
                }
            }
        });
    }
}

export class WebsiteViewHierarchyController extends HierarchyController {
    static template = "website.WebsiteViewHierarchyView";
    static components = { ...HierarchyController.components, Dropdown };
    searchInput = signal.ref();

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.searchSeq = 0;
        const saved = this.props.state?.modelState?.hierarchyWebsiteId;
        const initialWebsiteId =
            saved !== undefined ? saved : this.props.context.hierarchy_website_id || false;
        this.model.hierarchyWebsiteId = initialWebsiteId;
        this.state = proxy({
            websites: [],
            selectedWebsiteId: initialWebsiteId,
            searchedView: {},
            searchNotFound: false,
        });
        onWillStart(async () => {
            this.state.websites = await this.orm.searchRead("website", [], ["name"], {
                order: "id",
            });
        });
        useOnChange(
            () => [this.model.root?.records],
            (records) => {
                const { id } = this.state.searchedView;
                if (id && !records?.some((record) => record.resId === id)) {
                    this.state.searchedView = {};
                }
            },
            { initialRun: false }
        );
    }

    get siblingRoots() {
        const roots = (this.model.root?.records || []).filter((r) => !r.data.inherit_id?.id);
        return roots.length > 1 ? roots : [];
    }

    focusRoot(record) {
        this.state.searchNotFound = false;
        this.state.searchedView = {
            id: record.resId,
            keyword: "",
            total: 0,
            index: 0,
            seq: ++this.searchSeq,
        };
    }

    get selectedWebsiteLabel() {
        const id = this.state.selectedWebsiteId;
        if (!id) {
            return _t("All Websites");
        }
        return this.state.websites.find((w) => w.id === id)?.name || _t("Website #%s", id);
    }

    get websiteItems() {
        return [
            { label: _t("All Websites"), onSelected: () => this.selectWebsite(false) },
            ...this.state.websites.map((w) => ({
                label: w.name,
                onSelected: () => this.selectWebsite(w.id),
            })),
        ];
    }

    clearSearch() {
        this.state.searchedView = {};
        this.state.searchNotFound = false;
    }

    async selectWebsite(websiteId) {
        this.state.selectedWebsiteId = websiteId || false;
        this.clearSearch();
        await this.model.setHierarchyWebsiteId(websiteId);
    }

    getSearchResults(keyword) {
        const exact = [];
        const partial = [];
        const kw = keyword.toLowerCase();
        for (const record of this.model.root?.records || []) {
            const name = (record.data.name || "").toLowerCase();
            const key = (record.data.key || "").toLowerCase();
            if (name === kw || key === kw || String(record.resId) === kw) {
                exact.push(record);
            } else if (name.includes(kw) || key.includes(kw)) {
                partial.push(record);
            }
        }
        return exact.concat(partial);
    }

    searchView(keyword, forward = true) {
        const trimmed = keyword.trim();
        if (!trimmed) {
            return this.clearSearch();
        }
        const matches = this.getSearchResults(trimmed);
        if (!matches.length) {
            this.clearSearch();
            this.state.searchNotFound = true;
            return;
        }
        let index = 0;
        if (this.state.searchedView.keyword === trimmed) {
            index = matches.findIndex((r) => r.resId === this.state.searchedView.id);
            index = (index + (forward ? 1 : -1) + matches.length) % matches.length;
        }
        this.state.searchNotFound = false;
        this.state.searchedView = {
            id: matches[index].resId,
            keyword: trimmed,
            total: matches.length,
            index,
            seq: ++this.searchSeq,
        };
    }

    onSearchInput(event) {
        if (!event.target.value) {
            this.clearSearch();
        }
    }

    onSearchKeydown(event) {
        if (event.key === "Enter" || (event.key === "Tab" && event.target.value.trim())) {
            event.preventDefault();
            this.searchView(event.target.value, !event.shiftKey);
        } else if (event.key === "Escape" && event.target.value) {
            event.target.value = "";
            this.clearSearch();
        }
    }

    onSearchClick(event) {
        this.searchView(this.searchInput()?.value || "", !event.shiftKey);
    }
}

export const websiteViewHierarchyView = {
    ...hierarchyView,
    Controller: WebsiteViewHierarchyController,
    Model: WebsiteViewHierarchyModel,
    Renderer: WebsiteViewHierarchyRenderer,
};

registry.category("views").add("website_view_hierarchy", websiteViewHierarchyView);
