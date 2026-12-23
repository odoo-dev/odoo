import { useSubEnv } from "@web/owl2/utils";
import { HighlightText } from "../highlight_text/highlight_text";

import {
    Component,
    computed,
    onMounted,
    onPatched,
    proxy,
    shallowEqual,
    signal,
    t,
    useOnChange,
    useProps,
    useScope,
} from "@odoo/owl";
import { normalize } from "@web/core/l10n/utils";

export class SettingsBlock extends Component {
    static template = "web.SettingsBlock";
    static components = {
        HighlightText,
    };
    props = useProps({
        title: t.string().optional(),
        tip: t.string().optional(),
        slots: t.object().optional(),
        class: t.string().optional(),
    });
    settingsContainerRef = signal.ref();
    settingsContainerTitleRef = signal.ref();
    settingsContainerTipRef = signal.ref();
    setup() {
        this.state = proxy({
            search: this.env.searchState,
        });
        useSubEnv({
            showAllContainer: this.showAllContainer,
        });
        const scope = useScope();
        useOnChange(
            () => [this.state.search.value, this.settingsContainerRef()],
            () => scope.render(),
            { initialRun: false }
        );
        let prevDeps = null;
        const updateVisibility = () => {
            const deps = [this.state.search.value, this.settingsContainerRef()];
            if (prevDeps && shallowEqual(deps, prevDeps)) {
                return;
            }
            prevDeps = deps;
            const containerEl = this.settingsContainerRef();
            if (!containerEl) {
                return;
            }
            const force =
                this.state.search.value &&
                !this.showAllContainer() &&
                !containerEl.querySelector(".o_setting_box.o_searchable_setting");
            this.toggleContainer(force);
        };
        onMounted(updateVisibility);
        onPatched(updateVisibility);
    }

    showAllContainer = computed(() =>
        normalize([this.props.title, this.props.tip].join()).includes(this.state.search.value)
    );

    toggleContainer(force) {
        const titleEl = this.settingsContainerTitleRef();
        if (titleEl) {
            titleEl.classList.toggle("d-none", force);
        }
        const tipEl = this.settingsContainerTipRef();
        if (tipEl) {
            tipEl.classList.toggle("d-none", force);
        }
        const containerEl = this.settingsContainerRef();
        if (containerEl) {
            containerEl.classList.toggle("d-none", force);
        }
    }
}
