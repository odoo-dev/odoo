import { Component, onWillDestroy, signal, t, useOnChange, useProps } from "@odoo/owl";

const APPEAR_DELAY = 1000;
const VISIBLE_DURATION = 5000;
const FADE_DURATION = 1000; // same as the transition in feature_hint.css
const MAX_DISPLAYS = 3;

const displayedHints = new Set(); // at most one display of each hint per page load

/**
 * Discreet, one-shot tip about a feature that nothing on the screen reveals. It fades out by
 * itself, stays while hovered, and never comes back once closed or once the feature was used.
 *
 * POC: the number of displays is kept in the localStorage.
 */
export class FeatureHint extends Component {
    static template = "web.FeatureHint";

    props = useProps({
        name: t.string(),
        isLearned: t.boolean().optional(false),
        slots: t.object(),
    });

    stage = signal("hidden"); // "hidden", "visible" or "fading"

    setup() {
        this.storageKey = `web.feature_hint.${this.props.name}`;
        onWillDestroy(() => clearTimeout(this.timer));
        if (!displayedHints.has(this.props.name) && this.getDisplayCount() < MAX_DISPLAYS) {
            this.schedule(APPEAR_DELAY, () => this.appear());
        }
        useOnChange(
            () => [this.props.isLearned],
            (isLearned) => isLearned && this.dismiss()
        );
    }

    getDisplayCount() {
        return Number(localStorage.getItem(this.storageKey)) || 0;
    }

    schedule(delay, callback) {
        clearTimeout(this.timer);
        this.timer = setTimeout(callback, delay);
    }

    appear() {
        displayedHints.add(this.props.name);
        localStorage.setItem(this.storageKey, this.getDisplayCount() + 1);
        this.startCountdown();
    }

    startCountdown() {
        this.stage.set("visible");
        this.schedule(VISIBLE_DURATION, () => {
            this.stage.set("fading");
            this.schedule(FADE_DURATION, () => this.stage.set("hidden"));
        });
    }

    onEnter() {
        clearTimeout(this.timer);
        this.stage.set("visible");
    }

    onLeave() {
        // Closing the hint removes the focused button, which triggers a last "focusout"
        if (this.stage() !== "hidden") {
            this.startCountdown();
        }
    }

    dismiss() {
        clearTimeout(this.timer);
        localStorage.setItem(this.storageKey, MAX_DISPLAYS);
        this.stage.set("hidden");
    }
}
